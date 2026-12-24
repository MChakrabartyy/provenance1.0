"""Why net exposure moved between two dates: what was traded, and what the market did.

The traded part is the change in quantity at the old exposure per share. The market part is the rest, so
the two always add up to the whole change.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from unsum.engine.book import Book, Position
from unsum.engine.trace import usd
from unsum.engine.types import ZERO


@dataclass(frozen=True)
class Change:
    account: str
    symbol: str
    name: str
    sector: str
    quantity_before: Decimal
    quantity_after: Decimal
    before: Decimal
    after: Decimal
    traded: Decimal

    @property
    def total(self) -> Decimal:
        return self.after - self.before

    @property
    def market(self) -> Decimal:
        return self.total - self.traded


def compare(old: Book, new: Book) -> tuple[list[Change], list[str]]:
    """Changes, largest first, and the symbols that could not be compared."""
    before, after = _keyed(old), _keyed(new)
    changes, skipped = [], []
    for key in sorted(before.keys() | after.keys()):
        a, b = before.get(key, []), after.get(key, [])
        if any(p.exposure is None for p in a + b):
            skipped.append(key[1])
            continue
        q0, e0 = _sums(a)
        q1, e1 = _sums(b)
        if q0 == q1 and e0 == e1:
            continue
        traded = usd((q1 - q0) * e0 / q0) if q0 else e1
        known = (b or a)[0]
        changes.append(Change(key[0], key[1], known.name, known.sector, q0, q1, e0, e1, traded))
    return sorted(changes, key=lambda c: (-abs(c.total), c.symbol)), skipped


def _keyed(book: Book) -> dict[tuple[str, str], list[Position]]:
    """A broker can list one symbol twice in an account, as margin and cash, so rows are grouped."""
    groups: dict[tuple[str, str], list[Position]] = defaultdict(list)
    for p in book.positions:
        if p.holding.instrument.kind != "cash":
            groups[(p.holding.account, p.holding.instrument.symbol)].append(p)
    return dict(groups)


def _sums(positions: list[Position]) -> tuple[Decimal, Decimal]:
    quantity = sum((p.holding.quantity for p in positions), ZERO)
    exposure = sum((p.exposure.value for p in positions if p.exposure), ZERO)
    return quantity, exposure
