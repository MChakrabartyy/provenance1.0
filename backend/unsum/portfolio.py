"""From stored rows to holdings.

Each account is described either by position files or by trade files. For positions, the latest file on or
before the chosen date is the whole truth about that account. For trades, every row up to the date counts.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from unsum.engine import positions
from unsum.engine.types import CASH, Holding, Instrument, Price, SourceLine, Trade
from unsum.importing.symbols import CONTRACT
from unsum.importing.table import TRADES


@dataclass(frozen=True)
class StoredRow:
    id: int
    import_id: int
    file: str
    kind: str
    as_of: date
    account: str
    line: int
    text: str
    data: dict[str, Any]
    status: str = "ok"  # ok | held | dismissed
    fields: dict[str, str] = field(default_factory=dict)
    rule: str | None = None
    reason: str | None = None


def instrument_of(data: dict[str, Any]) -> Instrument:
    if data["kind"] != "option":
        return Instrument(data["symbol"], data["kind"])
    return Instrument(
        data["symbol"],
        "option",
        data["underlying"],
        date.fromisoformat(data["expiry"]),
        Decimal(data["strike"]),
        data["right"],
        CONTRACT,
    )


def in_effect(rows: list[StoredRow], as_of: date) -> list[StoredRow]:
    """The rows that describe the portfolio on a date, including the ones held back or left out.

    Those still mark which file is the latest. Without them, leaving out every row of a new file would bring an
    older file back into the totals.
    """
    accounts: dict[str, list[StoredRow]] = defaultdict(list)
    for row in rows:
        if row.as_of <= as_of or row.kind == TRADES:
            accounts[row.account].append(row)
    kept: list[StoredRow] = []
    for account in sorted(accounts):
        theirs = accounts[account]
        if theirs[0].kind != TRADES:
            latest = max((r.as_of, r.import_id) for r in theirs)[1]
            theirs = [r for r in theirs if r.import_id == latest]
        kept += theirs
    return kept


def holdings(rows: list[StoredRow], as_of: date) -> list[Holding]:
    accounts: dict[str, list[StoredRow]] = defaultdict(list)
    for row in in_effect(rows, as_of):
        if row.status == "ok":
            accounts[row.account].append(row)
    made: list[Holding] = []
    for account, theirs in accounts.items():
        make = _from_trades if theirs[0].kind == TRADES else _from_snapshot
        made += make(account, theirs, as_of)
    return made


def _source(row: StoredRow) -> SourceLine:
    return SourceLine(row.id, row.file, row.line, row.text)


def _decimal(value: str | None) -> Decimal | None:
    return None if value is None else Decimal(value)


def _from_snapshot(account: str, rows: list[StoredRow], as_of: date) -> list[Holding]:
    made = []
    for row in rows:
        price = _decimal(row.data["price"])
        made.append(
            Holding(
                id=f"r{row.id}",
                account=account,
                instrument=instrument_of(row.data),
                quantity=Decimal(row.data["quantity"]),
                price=None if price is None else Price(price, row.as_of, "file", _source(row)),
                average_cost=_decimal(row.data["average_cost"]),
                title=row.data.get("title"),
                lines=(_source(row),),
            )
        )
    return made


def _as_they_happened(rows: list[StoredRow]) -> list[StoredRow]:
    """By time where the file gives one. Otherwise by line, read upwards in files that list the newest trade first."""
    files: dict[int, list[StoredRow]] = defaultdict(list)
    for r in sorted(rows, key=lambda r: r.line):
        files[r.import_id].append(r)
    step = {i: -1 if f[0].data["date"] > f[-1].data["date"] else 1 for i, f in files.items()}
    return sorted(rows, key=lambda r: (r.data["date"], r.data.get("time", ""), r.import_id, r.line * step[r.import_id]))


def _from_trades(account: str, rows: list[StoredRow], as_of: date) -> list[Holding]:
    instruments = {r.data["symbol"]: instrument_of(r.data) for r in rows}
    trades = [
        Trade(
            r.data["symbol"],
            Decimal(r.data["quantity"]),
            Decimal(r.data["price"]),
            date.fromisoformat(r.data["date"]),
            _source(r),
            turn,
        )
        for turn, r in enumerate(_as_they_happened(rows))
    ]
    built = positions.build(trades, as_of, {s: i.multiplier for s, i in instruments.items()})
    first_row = {}
    for r in rows:
        first_row.setdefault(r.data["symbol"], r.id)
    made = []
    for symbol, position in built.items():
        last = position.trades[-1]
        made.append(
            Holding(
                id=f"t{first_row[symbol]}",
                account=account,
                instrument=instruments[symbol],
                quantity=position.quantity,
                price=Price(last.price, last.on, "trade", last.line),
                average_cost=position.average_cost,
                realized=position.realized,
                lines=tuple(t.line for t in position.trades),
            )
        )
    return made


def sectors_in(rows: list[StoredRow]) -> dict[str, str]:
    """Sectors named in the files themselves."""
    return {
        (r.data.get("underlying") or r.data["symbol"]): r.data["sector"]
        for r in rows
        if r.data.get("sector") and r.data["sector"] != CASH
    }
