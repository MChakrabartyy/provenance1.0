"""What the book would gain or lose if prices moved.

Stocks move by the shock. Options are valued again at the new share price and volatility, so a large move
shows their real curve rather than delta times the move. Time does not pass: this is an instant shock.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import ROUND_CEILING, Decimal

from unsum.engine import black_scholes, trace
from unsum.engine.book import Book, Position, by_sector
from unsum.engine.trace import Node, leaf
from unsum.engine.types import ONE, ZERO

LOWEST_VOLATILITY = Decimal("0.01")
CURVE_STEPS = 12
POINT = Decimal("0.01")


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


# ---- the shape of the risk ----


@dataclass(frozen=True)
class CurvePoint:
    move: Decimal  # of the market
    result: Decimal  # with every option valued again
    straight: Decimal  # if everything moved in a straight line from today's exposure


def curve(book: Book, scenario: Scenario) -> list[CurvePoint]:
    """The scenario again at market moves either side of zero, with its other moves and volatility kept."""
    reach = max(Decimal("0.3"), (abs(scenario.market) * 10).to_integral_value(ROUND_CEILING) / 10)
    low = max(-reach, -ONE)
    moves = {(low + (reach - low) * i / CURVE_STEPS).quantize(Decimal("0.00001")) for i in range(CURVE_STEPS + 1)}
    return [_at(book, replace(scenario, market=move)) for move in sorted(moves | {ZERO, scenario.market})]


def _at(book: Book, scenario: Scenario) -> CurvePoint:
    result = straight = ZERO
    for p in book.exposed:
        assert p.exposure is not None
        move, _ = scenario.move_for(p)
        result += _amount(p, move, scenario.volatility)
        straight += p.exposure.value * move
    return CurvePoint(scenario.market, result, trace.usd(straight))


def _amount(p: Position, move: Decimal, volatility: Decimal) -> Decimal:
    """`_change` without the working, which a chart does not show. A test holds the two together."""
    assert p.share_price is not None
    before, instrument = p.share_price.value, p.holding.instrument
    after = before * (ONE + move)
    if instrument.kind != "option":
        return trace.usd(p.holding.quantity * (after - before))
    assert p.volatility and p.rate and p.days and instrument.strike is not None
    right, strike, days, rate, now = (
        instrument.right or "call", instrument.strike, int(p.days.value), p.rate.value, p.volatility.value,
    )  # fmt: skip
    moved = now + max(volatility, LOWEST_VOLATILITY - now)
    old = black_scholes.value(right, before, strike, days, rate, now)
    new = black_scholes.value(right, after, strike, days, rate, moved)
    return trace.usd(p.holding.quantity * instrument.multiplier * (new - old))


def sensitivities(book: Book) -> dict[str, Node]:
    """What traders call delta, gamma, vega and theta, each as dollars for a move anyone can picture.

    They are worked out by valuing the options again, not from the textbook derivatives, so each one is a
    difference between two values and opens like any other figure.
    """
    options = [p for p in book.exposed if p.holding.instrument.kind == "option"]
    return {
        "delta": run(book, Scenario(market=POINT)),
        "gamma": by_sector("gamma", "Change in net exposure", options, _delta_change),
        "vega": by_sector("vega", "Gain or loss", options, lambda p: _change(p, Scenario(volatility=POINT))),
        "theta": by_sector("theta", "Gain or loss", options, _one_day),
    }


def _delta_change(p: Position) -> Node:
    """How much more or less stock an option behaves like once share prices are 1% higher, at today's share price."""
    instrument = p.holding.instrument
    assert p.share_price and p.volatility and p.rate and p.days and instrument.strike is not None
    right = instrument.right or "call"
    before = leaf("before", f"{p.name} price now", p.share_price.value, "price")
    factor = leaf("factor", "+1.0% move", ONE + POINT, "ratio")
    after = trace.product("after", f"{p.name} price after", [before, factor], "price")
    rest = [leaf("strike", "Strike price", instrument.strike, "price"), p.days, p.rate, p.volatility]
    now = trace.option("option_delta", "now", "Delta now", right, [before, *rest], "delta")
    later = trace.option("option_delta", "later", "Delta after", right, [after, *rest], "delta")
    step = trace.difference("change", "Change in delta", later, now, "delta")
    quantity = leaf("quantity", "Contracts", p.holding.quantity, "quantity", lines=p.holding.lines)
    size = leaf("multiplier", "Shares per contract", instrument.multiplier, "quantity")
    return trace.product(p.id, instrument.symbol, [quantity, size, step, before], meta={"account": p.holding.account})


def _one_day(p: Position) -> Node:
    """The option valued again with one day less to run and nothing else changed."""
    instrument = p.holding.instrument
    assert p.share_price and p.volatility and p.rate and p.days and instrument.strike is not None
    right = instrument.right or "call"
    spot = leaf("before", f"{p.name} price", p.share_price.value, "price")
    strike = leaf("strike", "Strike price", instrument.strike, "price")
    passed = leaf("passed", "Days passing", min(ONE, p.days.value), "days")
    left = trace.difference("days", "Days left after", p.days, passed, "days")
    old = trace.option(
        "option_value", "old", "Option value now", right, [spot, strike, p.days, p.rate, p.volatility], "price"
    )
    new = trace.option(
        "option_value", "new", "Option value after", right, [spot, strike, left, p.rate, p.volatility], "price"
    )
    step = trace.difference("move", "Change per share covered", new, old, "price")
    quantity = leaf("quantity", "Contracts", p.holding.quantity, "quantity", lines=p.holding.lines)
    size = leaf("multiplier", "Shares per contract", instrument.multiplier, "quantity")
    return trace.product(p.id, instrument.symbol, [quantity, size, step], meta={"account": p.holding.account})
