"""The MCP server, spoken to over HTTP by the official client, the way an assistant would."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from decimal import Decimal

import httpx2
import pytest
import uvicorn
from fastapi.testclient import TestClient
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from tests.conftest import PASSWORD


@pytest.fixture
def address(settings, web):
    import httpx

    from unsum.main import create_app

    app = create_app(settings, httpx.Client(transport=httpx.MockTransport(lambda request: web.answer(request))))
    with socket.socket() as found:
        found.bind(("127.0.0.1", 0))
        port = found.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()


def use(address: str, *calls, token: str | None = None) -> list:
    """The result of each (tool, arguments), or the list of tools when there are no calls."""

    async def go():
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        async with httpx2.AsyncClient(headers=headers) as http:
            async with Client(streamable_http_client(f"{address}/mcp", http_client=http)) as client:
                if not calls:
                    return (await client.list_tools()).tools
                return [await client.call_tool(name, arguments) for name, arguments in calls]

    return asyncio.run(go())


def said(result) -> dict:
    assert not result.is_error, result.content
    return json.loads(result.content[0].text)


def test_every_tool_says_it_only_reads(address):
    tools = use(address)
    assert {t.name for t in tools} == {
        "portfolio_overview",
        "list_positions",
        "explain_number",
        "what_if",
        "sensitivities",
        "what_changed",
        "check_limits",
        "rows_held_back",
    }
    assert all(t.annotations.read_only_hint and t.description for t in tools)


def test_without_a_token_it_answers_about_the_sample_and_says_so(address):
    found = said(use(address, ("portfolio_overview", {}))[0])
    assert found["account_type"] == "sample, invented"
    assert found["answer"]["figures"]["value"] == "250051.42"


def test_a_number_can_be_followed_to_a_line_in_a_file(address):
    path: list[str] = []
    while True:
        part = said(use(address, ("explain_number", {"measure": "net", "path": path}))[0])["answer"]
        if not part["children"]:
            break
        path.append(part["children"][0]["key"])
    assert part["lines"][0]["file"].endswith(".csv")


def test_what_if_agrees_with_the_api(address):
    tool = said(use(address, ("what_if", {"market": -10, "companies": {"NVDA": -30}}))[0])["answer"]
    with httpx2.Client() as http:
        body = {"market": "-0.10", "names": {"NVDA": "-0.30"}}
        api = http.post(f"{address}/api/sample/scenario", json=body).json()
    assert Decimal(tool["result"]) == Decimal(api["result"]) < 0


def test_sensitivities_are_split_by_sector(address):
    answer = said(use(address, ("sensitivities", {}))[0])["answer"]
    assert set(answer) == {"delta", "gamma", "vega", "theta"}
    for figure in answer.values():
        assert Decimal(figure["total"]) == sum(Decimal(v) for v in figure["sectors"].values())


def test_mistakes_are_explained(address):
    unknown, account, day = use(
        address,
        ("what_if", {"companies": {"NVIDIA": -30}}),
        ("list_positions", {"account": "Savings"}),
        ("portfolio_overview", {"as_of": "yesterday"}),
    )
    assert unknown.is_error and "no company called NVIDIA" in unknown.content[0].text
    assert account.is_error and "Roth IRA" in account.content[0].text
    assert day.is_error and "valid date" in day.content[0].text


def test_a_token_opens_only_its_own_portfolio(address):
    tokens = {}
    for email, symbol in (("ada@example.com", "AAPL"), ("bob@example.com", "XOM")):
        with httpx2.Client(base_url=address) as person:
            person.post("/api/auth/signup", json={"email": email, "password": PASSWORD}).raise_for_status()
            text = f"Symbol,Quantity,Price\n{symbol},10,200\n"
            person.post(
                "/api/book/imports", json={"filename": "a.csv", "text": text, "as_of": "2026-12-22"}
            ).raise_for_status()
            tokens[symbol] = person.post("/api/auth/tokens", json={"name": "assistant"}).json()["token"]
    for symbol, token in tokens.items():
        found = said(use(address, ("list_positions", {}), token=token)[0])
        assert found["account_type"] == "the person's own"
        assert [p["symbol"] for p in found["answer"]] == [symbol]


def test_a_bad_token_is_refused_and_never_falls_back_to_the_sample(address):
    result = use(address, ("portfolio_overview", {}), token="wrong")[0]
    assert result.is_error and "not valid" in result.content[0].text


def test_other_websites_cannot_use_it(app):
    sent = TestClient(app).post("/mcp", json={}, headers={"Origin": "https://elsewhere.example"})
    assert sent.status_code == 403
