"""Everything that can be read about a portfolio. Mounted twice: at /api/sample and at /api/book."""

import csv
import io
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from unsum import store
from unsum.api import show
from unsum.engine import book as books
from unsum.engine import changes, limits, scenarios, trace
from unsum.engine.types import UNCLASSIFIED

Move = Annotated[Decimal, Field(ge=-1, le=5, max_digits=8, decimal_places=5)]
Name = Annotated[str, Field(min_length=1, max_length=60)]
AsOf = Annotated[date | None, Query(description="Value the portfolio on this date. Defaults to the latest.")]


class Shock(BaseModel):
    """Moves are fractions: -0.10 is a 10% fall. A company's move beats its sector's, which beats the market's."""

    market: Move = Decimal(0)
    sectors: dict[Name, Move] = Field(default_factory=dict, max_length=40)
    names: dict[Name, Move] = Field(default_factory=dict, max_length=40)
    volatility: Annotated[
        Decimal, Field(ge=-1, le=2, max_digits=8, decimal_places=5, description="Points: 0.10 takes 30% to 40%")
    ] = Decimal(0)


def routes(source: Callable[..., store.Portfolio]) -> APIRouter:
    router = APIRouter()
    Source = Annotated[store.Portfolio, Depends(source)]

    def valued(portfolio: store.Portfolio, as_of: date | None) -> books.Book:
        book = store.valued(portfolio, as_of)
        if book is None:
            raise HTTPException(404, "Nothing has been imported yet")
        return book

    @router.get("/overview", summary="Totals, sectors, largest exposures and anything that needs attention")
    def overview(portfolio: Source, as_of: AsOf = None) -> dict[str, Any]:
        book = store.valued(portfolio, as_of)
        if book is None:
            return {"empty": True}
        worth = show.worth(book)

        def rows(by: Callable[[books.Position], str]) -> list[dict[str, Any]]:
            return [
                {
                    "name": s.name,
                    "net": show.amount(s.net),
                    "gross": show.amount(s.gross),
                    "long": show.amount(s.long),
                    "short": show.amount(s.short),
                    "positions": s.count,
                    "share_of_worth": show.percent(s.net, worth),
                }
                for s in books.slices(book, by)
            ]

        shown_value: dict[str, Decimal] = {}
        for p in book.positions:
            if p.value is not None and p.holding.instrument.kind != "cash":
                shown_value[p.name] = shown_value.get(p.name, Decimal(0)) + p.value.value
        names = rows(lambda p: p.name)
        sector_of = {p.name: p.sector for p in book.positions}
        title_of = {p.name: show.title(p) for p in book.positions if show.title(p)}
        for row in names:
            row["title"] = title_of.get(row["name"])
            row["value"] = show.amount(shown_value.get(row["name"]))
            row["sector"] = sector_of[row["name"]]
        return {
            "empty": False,
            "as_of": book.as_of,
            "dates": portfolio.dates(),
            "figures": {m: show.amount(book.figure(m).value) for m in books.MEASURES},
            "cash": show.amount(books.cash(book)),
            "sectors": rows(lambda p: p.sector),
            "names": names,
            "accounts": _accounts(book),
            "problems": [show.problem(p) for p in book.problems],
            "held": len(store.held(portfolio, book.as_of)),
        }

    @router.get("/history", summary="Net worth and net exposure on every date, up to the last 60")
    def history(portfolio: Source) -> list[dict[str, Any]]:
        points = []
        for on in portfolio.dates()[-60:]:
            book = valued(portfolio, on)
            points.append(
                {"on": on, "value": show.amount(show.worth(book)), "net": show.amount(book.figure("net").value)}
            )
        return points

    @router.get("/positions", summary="Every position with its value and exposure")
    def positions(portfolio: Source, as_of: AsOf = None) -> list[dict[str, Any]]:
        book = store.valued(portfolio, as_of)
        if book is None:
            return []
        worth = show.worth(book)
        shown = [show.position(p, worth) for p in book.positions]
        return sorted(shown, key=lambda p: -abs(Decimal(p["exposure"] or 0)))

    @router.get("/positions.csv", summary="The same list as a CSV file")
    def positions_csv(portfolio: Source, as_of: AsOf = None) -> Response:
        columns = ["account", "symbol", "kind", "sector", "quantity", "price", "price_date", "value"]
        columns += ["delta", "exposure", "gain"]
        out = io.StringIO()
        writer = csv.DictWriter(out, columns, extrasaction="ignore")
        writer.writeheader()
        for row in positions(portfolio, as_of):
            writer.writerow({k: _inert(row[k]) for k in columns})
        headers = {"Content-Disposition": 'attachment; filename="unsum-positions.csv"'}
        return Response(out.getvalue(), media_type="text/csv", headers=headers)

    @router.get("/positions/{position_id}", summary="One position with the full working for each of its figures")
    def position(portfolio: Source, position_id: str, as_of: AsOf = None) -> dict[str, Any]:
        book = valued(portfolio, as_of)
        found = book.position(position_id)
        if found is None:
            raise HTTPException(404, "There is no such position on this date")
        return {
            **show.position(found, show.worth(book)),
            "as_of": book.as_of,
            "realized": show.amount(trace.usd(found.holding.realized)) if found.holding.realized is not None else None,
            "working": {
                name: show.node(tree, 9)
                for name, tree in (("value", found.value), ("exposure", found.exposure), ("gain", found.gain))
                if tree is not None
            },
            "lines": [show.line(s) for s in found.holding.lines],
            "problems": [show.problem(p) for p in book.problems if p.holding == position_id],
        }

    @router.get("/working", summary="How a total was made, one or more levels at a time")
    def working(
        portfolio: Source,
        measure: Literal["net", "gross", "long", "short", "value", "leverage"],
        path: Annotated[list[str] | None, Query(description="Keys from the total down to the part you want")] = None,
        depth: Annotated[int, Query(ge=0, le=9)] = 1,
        as_of: AsOf = None,
    ) -> dict[str, Any]:
        book = valued(portfolio, as_of)
        found = trace.find(book.figure(measure), path or [])
        if found is None:
            raise HTTPException(404, "That part is not in this total")
        return show.node(found, depth)

    @router.post("/scenario", summary="Gain or loss if prices and volatility moved")
    def scenario(portfolio: Source, shock: Shock, as_of: AsOf = None) -> dict[str, Any]:
        book = valued(portfolio, as_of)
        spec = scenarios.Scenario(shock.market, shock.sectors, shock.names, shock.volatility)
        result = scenarios.run(book, spec)
        worth = show.worth(book)
        return {
            "as_of": book.as_of,
            "result": show.amount(result.value),
            "share_of_worth": show.percent(result.value, worth),
            "worth_after": show.amount(worth + result.value),
            "sectors": [{"name": s.label, "result": show.amount(s.value)} for s in result.children],
            "names": sorted(
                (
                    {"name": n.label, "sector": s.label, "result": show.amount(n.value)}
                    for s in result.children
                    for n in s.children
                ),
                key=lambda row: Decimal(row["result"]),
            ),
            "working": show.node(result, 9),
            "curve": [
                {"move": show.amount(c.move), "result": show.amount(c.result), "straight": show.amount(c.straight)}
                for c in scenarios.curve(book, spec)
            ],
            "left_out": [p.holding.instrument.symbol for p in book.positions if _left_out(p)],
        }

    @router.get("/sensitivities", summary="Delta, gamma, vega and theta for the whole portfolio, in dollars")
    def sensitivities(portfolio: Source, as_of: AsOf = None) -> dict[str, Any]:
        found = scenarios.sensitivities(valued(portfolio, as_of))
        return {name: show.node(tree, 9) for name, tree in found.items()}

    @router.get("/limits", summary="Your limits and how close the portfolio is to each")
    def read_limits(portfolio: Source, as_of: AsOf = None) -> list[dict[str, Any]]:
        book = store.valued(portfolio, as_of)
        shown = []
        for limit in portfolio.limits():
            readings = limits.read(book, limit) if book else []
            over = sum(1 for r in readings if r.over_by > 0)
            shown.append(
                {
                    "id": limit.id,
                    "measure": limit.measure,
                    "percent": show.amount(limit.percent),
                    # False when net worth is zero or less: nothing was checked, so 0 over is not an all-clear.
                    "measurable": book is not None and limits.measurable(book),
                    "over": over,
                    "readings": [
                        {
                            "subject": r.subject,
                            "percent": show.amount(r.share.value),
                            "over_by": show.amount(r.over_by),
                            "working": show.node(r.share, 1),
                        }
                        for r in readings[: max(over, 12)]  # furthest over first, so every breach is there
                    ],
                }
            )
        return shown

    @router.get("/limits/{measure}/working", summary="How one reading of a limit was made, a few levels at a time")
    def limit_working(
        portfolio: Source,
        measure: str,
        subject: Annotated[str, Query(description="The company, sector or total that was measured")],
        path: Annotated[list[str] | None, Query(description="Keys from the reading down to the part you want")] = None,
        depth: Annotated[int, Query(ge=0, le=9)] = 3,
        as_of: AsOf = None,
    ) -> dict[str, Any]:
        limit = next((x for x in portfolio.limits() if x.measure == measure), None)
        if limit is None:
            raise HTTPException(404, "There is no such limit")
        reading = next((r for r in limits.read(valued(portfolio, as_of), limit) if r.subject == subject), None)
        found = trace.find(reading.share, path or []) if reading else None
        if found is None:
            raise HTTPException(404, "That part is not in this limit")
        return show.node(found, depth)

    @router.get("/changes", summary="Why net exposure moved between two dates")
    def compare(portfolio: Source, start: date, end: date) -> dict[str, Any]:
        if start >= end:
            raise HTTPException(422, "The first date must be before the second")
        old, new = valued(portfolio, start), valued(portfolio, end)
        found, skipped = changes.compare(old, new)
        moved = new.figure("net").value - old.figure("net").value
        return {
            "start": start,
            "end": end,
            "not_compared": show.amount(moved - sum((c.total for c in found), Decimal(0))),
            "net_before": show.amount(old.figure("net").value),
            "net_after": show.amount(new.figure("net").value),
            "traded": show.amount(sum((c.traded for c in found), Decimal(0))),
            "market": show.amount(sum((c.market for c in found), Decimal(0))),
            "changes": [
                {
                    "account": c.account,
                    "symbol": c.symbol,
                    "sector": c.sector,
                    "quantity_before": show.amount(c.quantity_before),
                    "quantity_after": show.amount(c.quantity_after),
                    "before": show.amount(c.before),
                    "after": show.amount(c.after),
                    "traded": show.amount(c.traded),
                    "market": show.amount(c.market),
                    "total": show.amount(c.total),
                }
                for c in found
            ],
            "skipped": skipped,
        }

    @router.get("/imports", summary="Imported files")
    def imports(portfolio: Source) -> list[dict[str, Any]]:
        return portfolio.imports()

    @router.get("/imports/{import_id}/rows", summary="Every line of an imported file and what became of it")
    def import_rows(portfolio: Source, import_id: int) -> list[dict[str, Any]]:
        rows = portfolio.import_rows(import_id)
        if rows is None:
            raise HTTPException(404, "There is no such import")
        return rows

    @router.get("/held", summary="Rows kept out of the totals until someone looks at them")
    def held(portfolio: Source, as_of: AsOf = None) -> list[dict[str, Any]]:
        dates = portfolio.dates()
        return [show.held_row(r) for r in store.held(portfolio, as_of or dates[-1])] if dates else []

    @router.get("/unsorted", summary="Companies with no sector")
    def unsorted(portfolio: Source) -> list[str]:
        book = store.valued(portfolio)
        return sorted({p.name for p in book.exposed if p.sector == UNCLASSIFIED}) if book else []

    return router


def _accounts(book: books.Book) -> list[dict[str, Any]]:
    totals: dict[str, Decimal] = {}
    for p in book.positions:
        totals[p.holding.account] = totals.get(p.holding.account, Decimal(0)) + (p.value.value if p.value else 0)
    return [{"name": name, "value": show.amount(value)} for name, value in sorted(totals.items(), key=lambda a: -a[1])]


def _left_out(p: books.Position) -> bool:
    return p.exposure is None and p.holding.instrument.kind != "cash"


def _inert(value: Any) -> Any:
    """Stops a spreadsheet from running a cell that starts like a formula. Numbers are left alone."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t") and not _is_number(value):
        return "'" + value
    return value


def _is_number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True
