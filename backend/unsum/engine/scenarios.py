"""What the book would gain or lose if prices moved.

Stocks move by the shock. Options are valued again at the new share price and volatility, so a large move
shows their real curve rather than delta times the move. Time does not pass: this is an instant shock.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from unsum.engine import trace
from unsum.engine.book import Book, Position, by_sector
from unsum.engine.trace import Node, leaf
from unsum.engine.types import ONE, ZERO

LOWEST_VOLATILITY = Decimal("0.01")


@dataclass(frozen=True)
class Scenario:
    """Moves are fractions: -0.10 is a 10% fall. Volatility is in points: 0.10 takes 30% to 40%."""

    market: Decimal = ZERO
    sectors: dict[str, Decimal] = field(default_factory=dict)
    names: dict[str, Decimal] = field(default_factory=dict)
    volatility: Decimal = ZERO

    def move_for(self, position: Position) -> tuple[Decimal, str]:
        """The most specific shock applies: company, then sector, then the whole market."""
        if position.name in self.names:
            return self.names[position.name], position.name
        if position.sector in self.sectors:
            return self.sectors[position.sector], position.sector
        return self.market, "market"


def run(book: Book, scenario: Scenario) -> Node:
    """The gain or loss, as a tree by sector, company and position."""
    return by_sector("scenario", "Gain or loss", book.exposed, lambda p: _change(p, scenario))


def _change(position: Position, scenario: Scenario) -> Node:
    holding, instrument = position.holding, position.holding.instrument
    assert position.share_price is not None
    move, scope = scenario.move_for(position)
    before = leaf("before", f"{position.name} price now", position.share_price.value, "price")
    factor = leaf("factor", f"{move * 100:+.1f}% move, {scope}", ONE + move, "ratio")
    after = trace.product("after", f"{position.name} price after", [before, factor], "price")
    meta = {"account": holding.account}
    if instrument.kind != "option":
        quantity = leaf("quantity", "Shares", holding.quantity, "quantity", lines=holding.lines)
        step = trace.difference("move", "Change per share", after, before, "price")
        return trace.product(position.id, instrument.symbol, [quantity, step], meta=meta)

    assert position.volatility and position.rate and position.days and instrument.strike is not None
    right = instrument.right or "call"
    strike = leaf("strike", "Strike price", instrument.strike, "price")
    now = position.volatility
    shift = max(scenario.volatility, LOWEST_VOLATILITY - now.value)
    moved = trace.total(
        "volatility",
        "Volatility after",
        [now, leaf("shift", "Change in volatility", shift, "volatility")],
        "volatility",
    )
    fixed = [position.days, position.rate]
    old = trace.option("option_value", "old", "Option value now", right, [before, strike, *fixed, now], "price")
    new = trace.option("option_value", "new", "Option value after", right, [after, strike, *fixed, moved], "price")
    step = trace.difference("move", "Change per share covered", new, old, "price")
    quantity = leaf("quantity", "Contracts", holding.quantity, "quantity", lines=holding.lines)
    size = leaf("multiplier", "Shares per contract", instrument.multiplier, "quantity")
    return trace.product(position.id, instrument.symbol, [quantity, size, step], meta=meta)
