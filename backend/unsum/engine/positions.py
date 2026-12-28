"""Positions from a list of trades, using average cost.

Profit is realized when a position is reduced or flipped, and includes the contract multiplier, so an
option bought at 2.00 and sold at 3.00 realizes 100.00 per contract.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from unsum.engine.types import ONE, ZERO, Trade

PLACES = Decimal("0.00000001")


@dataclass
class Position:
    quantity: Decimal = ZERO
    average_cost: Decimal = ZERO
    realized: Decimal = ZERO
    trades: list[Trade] = field(default_factory=list)


def build(trades: Iterable[Trade], as_of: date, multipliers: dict[str, Decimal] | None = None) -> dict[str, Position]:
    book: dict[str, Position] = {}
    for trade in sorted(trades, key=lambda t: (t.on, t.turn, t.line.row_id)):
        if trade.on > as_of:
            continue
        position = book.setdefault(trade.symbol, Position())
        _apply(position, trade, (multipliers or {}).get(trade.symbol, ONE))
        position.trades.append(trade)
    return book


def _apply(position: Position, trade: Trade, multiplier: Decimal) -> None:
    held, traded = position.quantity, trade.quantity
    if held == 0 or (held > 0) == (traded > 0):
        total = held + traded
        cost = held * position.average_cost + traded * trade.price
        position.average_cost = (cost / total).quantize(PLACES) if total else ZERO
        position.quantity = total
        return
    closed = min(abs(held), abs(traded))
    direction = ONE if held > 0 else -ONE
    position.realized += closed * (trade.price - position.average_cost) * direction * multiplier
    position.quantity = held + traded
    if position.quantity == 0:
        position.average_cost = ZERO
    elif (position.quantity > 0) != (held > 0):
        position.average_cost = trade.price
