"""The MCP server, at /mcp: lets an AI assistant read a portfolio and show where each number came from.

Every tool asks Unsum's own API, passing on the caller's token. So an assistant can see exactly what that token can
see, and tokens can only read. Without a token the tools answer about the sample account.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any, Literal

import httpx
from fastapi import FastAPI
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field
from starlette.applications import Starlette
from starlette.types import Receive, Scope, Send

from unsum import guard

INSTRUCTIONS = """
Unsum adds up a person's stocks and options across their brokerage accounts. "Exposure" is how much stock a position
moves like: an option counts as the shares it behaves like, not as what it cost.

Without a token, every tool answers about a sample account whose holdings and prices are invented. Say so when you
use it. The `account_type` in each answer says which one you are reading.

Amounts are US dollars, written as text so that no digit is lost. Quote them as given. When someone asks where a
number comes from, use explain_number and follow its path down until it reaches lines in a file.

Unsum is a calculator. It has no view on what anyone should buy or sell, and these tools cannot change anything.
"""

AsOf = Annotated[str | None, Field(description="A date like 2026-12-22. Leave out for the latest")]
Percent = Annotated[float, Field(ge=-100, le=500, description="Percent. -20 is a fall of 20%")]


def create(app: FastAPI) -> tuple[MCPServer, Starlette]:
    server = MCPServer(
        "unsum",
        title="Unsum",
        description="Read a portfolio's real exposure, and the working behind every number.",
        instructions=INSTRUCTIONS,
        version="1.0",
    )
    reads = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

    async def from_here(scope: Scope, receive: Receive, send: Send) -> None:
        """Marks these requests in a way nobody outside can, so that they are not counted a second time."""
        await app({**scope, guard.INSIDE: True}, receive, send)

    inside = httpx.ASGITransport(app=from_here)

    async def ask(ctx: Context, route: str, /, *, body: Any = None, **query: Any) -> dict[str, Any]:
        sent = ctx.headers or {}
        token = sent.get("authorization")
        passed_on = {guard.VISITOR: sent.get(guard.VISITOR, "unknown")}
        whose = "book" if token else "sample"
        params = {k: v for k, v in query.items() if v is not None}
        async with httpx.AsyncClient(transport=inside, base_url="http://unsum") as http:
            response = await http.request(
                "GET" if body is None else "POST",
                f"/api/{whose}/{route}",
                params=params,
                json=body,
                headers=passed_on | ({"Authorization": token} if token else {}),
            )
        answer = response.json()
        if response.status_code >= 400:
            raise ToolError(answer.get("detail", "Unsum could not answer that"))
        return {"account_type": "the person's own" if token else "sample, invented", "answer": answer}

    @server.tool(title="Overview", annotations=reads)
    async def portfolio_overview(ctx: Context, as_of: AsOf = None) -> dict[str, Any]:
        """Net worth, exposure, cash, accounts, sectors, companies, and anything that needs attention. Start here."""
        return await ask(ctx, "overview", as_of=as_of)

    @server.tool(title="Positions", annotations=reads)
    async def list_positions(
        ctx: Context,
        account: Annotated[str | None, Field(description="Only this account, by its exact name")] = None,
        as_of: AsOf = None,
    ) -> dict[str, Any]:
        """Every holding with its price, value, exposure, gain and delta, largest exposure first."""
        found = await ask(ctx, "positions", as_of=as_of)
        if account is not None:
            names = sorted({p["account"] for p in found["answer"]})
            if account not in names:
                raise ToolError(f"There is no account called {account}. There are: {', '.join(names) or 'none'}")
            found["answer"] = [p for p in found["answer"] if p["account"] == account]
        return found

    @server.tool(title="Explain a number", annotations=reads)
    async def explain_number(
        ctx: Context,
        measure: Annotated[
            Literal["net", "gross", "long", "short", "value", "leverage"],
            Field(description="Which total. value is net worth. leverage is gross exposure for each dollar of it"),
        ],
        path: Annotated[
            list[str] | None, Field(description="The `key` of each part to go into, from the total down")
        ] = None,
        depth: Annotated[int, Field(ge=1, le=4, description="How many levels to show")] = 1,
        as_of: AsOf = None,
    ) -> dict[str, Any]:
        """How a total was made. Each part has a key, a value, and how it combines with the others. Call again with
        the keys as `path` to go deeper. The last level has the lines of the broker's file it came from."""
        return await ask(ctx, "working", measure=measure, path=path, depth=depth, as_of=as_of)

    @server.tool(title="What if", annotations=reads)
    async def what_if(
        ctx: Context,
        market: Percent = 0,
        sectors: Annotated[
            dict[str, Percent] | None, Field(description="Sectors that move differently, by name, in percent")
        ] = None,
        companies: Annotated[
            dict[str, Percent] | None, Field(description="Companies that move differently, by symbol, in percent")
        ] = None,
        volatility_points: Annotated[float, Field(ge=-100, le=200, description="10 takes 30% to 40%")] = 0,
        as_of: AsOf = None,
    ) -> dict[str, Any]:
        """The gain or loss if prices moved. Options are valued again at the new prices, not scaled in a straight
        line. This is arithmetic on a move the person chose, not a forecast."""
        overview = (await ask(ctx, "overview", as_of=as_of))["answer"]
        _known("sector", sectors, [s["name"] for s in overview.get("sectors", [])])
        _known("company", companies, [n["name"] for n in overview.get("names", [])])
        body = {
            "market": _fraction(market),
            "sectors": {name: _fraction(v) for name, v in (sectors or {}).items()},
            "names": {name: _fraction(v) for name, v in (companies or {}).items()},
            "volatility": _fraction(volatility_points),
        }
        found = await ask(ctx, "scenario", body=body, as_of=as_of)
        found["answer"].pop("working", None)
        return found

    @server.tool(title="Sensitivities", annotations=reads)
    async def sensitivities(ctx: Context, as_of: AsOf = None) -> dict[str, Any]:
        """Delta, gamma, vega and theta for the whole portfolio, in dollars and split by sector. In order: the gain or
        loss from a 1% rise in every share price, the exposure the options gain from that rise, the gain or loss from
        one more point of volatility, and from one day passing."""
        found = await ask(ctx, "sensitivities", as_of=as_of)
        found["answer"] = {
            name: {"total": tree["value"], "sectors": {s["label"]: s["value"] for s in tree["children"]}}
            for name, tree in found["answer"].items()
        }
        return found

    @server.tool(title="What changed", annotations=reads)
    async def what_changed(
        ctx: Context,
        start: Annotated[str, Field(description="The earlier date, like 2026-11-30")],
        end: Annotated[str, Field(description="The later date")],
    ) -> dict[str, Any]:
        """Why net exposure moved between two dates, split into what was traded and what the market did."""
        return await ask(ctx, "changes", start=start, end=end)

    @server.tool(title="Limits", annotations=reads)
    async def check_limits(ctx: Context, as_of: AsOf = None) -> dict[str, Any]:
        """The limits this person set for themselves, and how close each company or sector is to them.
        If measurable is false, net worth is zero or less, so the limit could not be checked. That is not a pass."""
        found = await ask(ctx, "limits", as_of=as_of)
        for limit in found["answer"]:
            for reading in limit["readings"]:
                reading.pop("working", None)
        return found

    @server.tool(title="Rows held back", annotations=reads)
    async def rows_held_back(ctx: Context, as_of: AsOf = None) -> dict[str, Any]:
        """Lines of the imported files that did not make sense, with the reason. They are in none of the totals."""
        return await ask(ctx, "held", as_of=as_of)

    served = server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        # The check on Host protects servers on someone's own machine. This one is public, reads only, and `protect` in
        # main.py already refuses requests sent by other sites.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    return server, served


def _fraction(percent: float) -> str:
    return f"{(Decimal(str(percent)) / 100).quantize(Decimal('0.00001')):f}"


def _known(kind: str, asked: dict[str, float] | None, names: list[str]) -> None:
    """A misspelt name would quietly move nothing, and the answer would look right."""
    unknown = [name for name in asked or {} if name not in names]
    if unknown:
        raise ToolError(f"There is no {kind} called {', '.join(unknown)}. There are: {', '.join(names) or 'none'}")
