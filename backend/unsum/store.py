"""Where a portfolio comes from: the bundled sample, or a person's saved imports.

Both offer the same reads, so every page and endpoint works the same way on either.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from functools import cached_property
from typing import Any, Protocol

from sqlalchemy import Connection, delete, func, insert, select, update

from unsum import sample
from unsum import tables as t
from unsum.engine import book as books
from unsum.engine.limits import Limit
from unsum.engine.types import Market, Price, Rate
from unsum.importing.rows import DISMISSED, HELD, IGNORED, OK
from unsum.portfolio import StoredRow, holdings, in_effect, sectors_in
from unsum.reference import known_sectors

RATE_NAMES = {
    "1M": "One-month",
    "2M": "Two-month",
    "3M": "Three-month",
    "6M": "Six-month",
    "1Y": "One-year",
    "2Y": "Two-year",
    "3Y": "Three-year",
    "5Y": "Five-year",
}
RATES_LAST = timedelta(days=10)


class Portfolio(Protocol):
    def rows(self) -> list[StoredRow]: ...
    def dates(self) -> list[date]: ...
    def market(self, as_of: date) -> Market: ...
    def limits(self) -> list[Limit]: ...
    def imports(self) -> list[dict[str, Any]]: ...
    def import_rows(self, import_id: int) -> list[dict[str, Any]] | None: ...


def valued(portfolio: Portfolio, as_of: date | None = None) -> books.Book | None:
    """The book on a date, or on the latest one. None when nothing is imported."""
    dates = portfolio.dates()
    if not dates:
        return None
    on = as_of or dates[-1]
    return books.build(holdings(portfolio.rows(), on), portfolio.market(on))


def held(portfolio: Portfolio, as_of: date) -> list[StoredRow]:
    return [r for r in in_effect(portfolio.rows(), as_of) if r.status == HELD]


class Sample:
    def rows(self) -> list[StoredRow]:
        return list(sample.stored())

    def dates(self) -> list[date]:
        return sorted({on for _, on in sample.FILES})

    def market(self, as_of: date) -> Market:
        return Market(as_of, sectors=known_sectors(), rates=sample.RATES)

    def limits(self) -> list[Limit]:
        return sample.LIMITS

    def imports(self) -> list[dict[str, Any]]:
        made = []
        for item in reversed(sample.imports()):
            counts: dict[str, int] = {}
            for row in item.rows:
                counts[row.checked.status] = counts.get(row.checked.status, 0) + 1
            made.append(
                {
                    "id": item.id,
                    "filename": item.filename,
                    "kind": item.kind,
                    "as_of": item.as_of,
                    "accounts": sorted({r.checked.account for r in item.rows if r.checked.status != IGNORED}),
                    "counts": counts,
                }
            )
        return made

    def import_rows(self, import_id: int) -> list[dict[str, Any]] | None:
        item = next((i for i in sample.imports() if i.id == import_id), None)
        if item is None:
            return None
        return [
            {
                "id": item.id * 1000 + r.line,
                "line": r.line,
                "text": r.text,
                "account": r.checked.account,
                "status": r.checked.status,
                "reason": r.checked.reason,
                "edited": False,
            }
            for r in item.rows
        ]


class Saved:
    def __init__(self, conn: Connection, user: Any) -> None:
        self.conn = conn
        self.user = user
        self.user_id: int = user.id

    @cached_property
    def _rows(self) -> list[StoredRow]:
        query = (
            select(t.rows, t.imports.c.filename, t.imports.c.kind, t.imports.c.as_of)
            .join(t.imports, t.imports.c.id == t.rows.c.import_id)
            .where(t.rows.c.user_id == self.user_id, t.rows.c.status.in_((OK, HELD, DISMISSED)))
            .order_by(t.rows.c.id)
        )
        return [
            StoredRow(
                id=r.id,
                import_id=r.import_id,
                file=r.filename,
                kind=r.kind,
                as_of=r.as_of,
                account=r.account,
                line=r.line,
                text=r.text,
                data=r.data,
                status=r.status,
                fields=r.fields,
                rule=r.rule,
                reason=r.reason,
            )
            for r in self.conn.execute(query)
        ]

    def rows(self) -> list[StoredRow]:
        return self._rows

    def dates(self) -> list[date]:
        """Every date something was imported or priced on. A price alone is not a portfolio."""
        found = set(self.conn.scalars(select(t.imports.c.as_of).where(t.imports.c.user_id == self.user_id)))
        if not found:
            return []
        first = min(found)
        priced = self.conn.scalars(select(t.prices.c.as_of).where(t.prices.c.user_id == self.user_id))
        return sorted(found | {d for d in priced if d > first})

    def market(self, as_of: date) -> Market:
        prices: dict[str, Price] = {}
        query = select(t.prices).where(t.prices.c.user_id == self.user_id, t.prices.c.as_of <= as_of)
        for r in self.conn.execute(query.order_by(t.prices.c.as_of)):
            prices[r.symbol] = Price(Decimal(r.value), r.as_of, r.source)
        return Market(
            as_of,
            prices=prices,
            sectors=self.sectors(),
            rates=self._rates(as_of),
            default_rate=Decimal(self.user.default_rate),
            default_volatility=Decimal(self.user.default_volatility),
        )

    def sectors(self) -> dict[str, str]:
        """A person's own choice wins, then the bundled list, then the file, then a lookup."""
        looked_up = {r.symbol: r.sector for r in self.conn.execute(select(t.looked_up_sectors))}
        chosen = self.conn.execute(select(t.sectors).where(t.sectors.c.user_id == self.user_id))
        return looked_up | sectors_in(self._rows) | known_sectors() | {r.symbol: r.sector for r in chosen}

    def _rates(self, as_of: date) -> dict[str, Rate]:
        on = self.conn.scalar(
            select(func.max(t.rates.c.on)).where(t.rates.c.on <= as_of, t.rates.c.on >= as_of - RATES_LAST)
        )
        if on is None:
            return {}
        found = self.conn.execute(select(t.rates).where(t.rates.c.on == on))
        return {
            r.tenor: Rate(Decimal(r.value), f"{RATE_NAMES[r.tenor]} Treasury rate, {on:%b} {on.day}, {on.year}")
            for r in found
            if r.tenor in RATE_NAMES
        }

    def limits(self) -> list[Limit]:
        found = self.conn.execute(select(t.limits).where(t.limits.c.user_id == self.user_id).order_by(t.limits.c.id))
        return [Limit(str(r.id), r.measure, Decimal(r.percent)) for r in found]

    def imports(self) -> list[dict[str, Any]]:
        counts: dict[int, dict[str, int]] = {}
        accounts: dict[int, set[str]] = {}
        query = select(t.rows.c.import_id, t.rows.c.account, t.rows.c.status, func.count().label("n"))
        query = query.where(t.rows.c.user_id == self.user_id)
        for r in self.conn.execute(query.group_by(t.rows.c.import_id, t.rows.c.account, t.rows.c.status)):
            tally = counts.setdefault(r.import_id, {})
            tally[r.status] = tally.get(r.status, 0) + r.n
            if r.status != IGNORED:
                accounts.setdefault(r.import_id, set()).add(r.account)
        listed = select(t.imports).where(t.imports.c.user_id == self.user_id).order_by(t.imports.c.id.desc())
        return [
            {
                "id": r.id,
                "filename": r.filename,
                "kind": r.kind,
                "as_of": r.as_of,
                "accounts": sorted(accounts.get(r.id, ())),
                "counts": counts.get(r.id, {}),
            }
            for r in self.conn.execute(listed)
        ]

    def import_rows(self, import_id: int) -> list[dict[str, Any]] | None:
        mine = (t.imports.c.id == import_id) & (t.imports.c.user_id == self.user_id)
        if self.conn.scalar(select(t.imports.c.id).where(mine)) is None:
            return None
        found = self.conn.execute(select(t.rows).where(t.rows.c.import_id == import_id).order_by(t.rows.c.line))
        keep = ("id", "line", "text", "account", "status", "reason", "edited")
        return [{k: r._mapping[k] for k in keep} for r in found]

    # ---- writes ----

    def set_price(self, symbol: str, as_of: date, value: Decimal, source: str) -> None:
        mine = (t.prices.c.user_id == self.user_id) & (t.prices.c.symbol == symbol) & (t.prices.c.as_of == as_of)
        self.conn.execute(delete(t.prices).where(mine))
        self.conn.execute(
            insert(t.prices).values(user_id=self.user_id, symbol=symbol, as_of=as_of, value=str(value), source=source)
        )

    def set_sector(self, symbol: str, sector: str) -> None:
        mine = (t.sectors.c.user_id == self.user_id) & (t.sectors.c.symbol == symbol)
        if self.conn.execute(update(t.sectors).where(mine).values(sector=sector)).rowcount == 0:
            self.conn.execute(insert(t.sectors).values(user_id=self.user_id, symbol=symbol, sector=sector))
