"""Turns holdings and prices into a valued book, and every figure in it into a traceable tree.

Value is what a position would sell for. Exposure is how much of the underlying share it behaves like, in
dollars: the same as value for a stock, and contracts x 100 x delta x share price for an option.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from unsum.engine import black_scholes, trace
from unsum.engine.trace import Node, leaf
from unsum.engine.types import CASH, UNCLASSIFIED, ZERO, Holding, Market, Price

STALE_AFTER_DAYS = 5
MEASURES = ("net", "gross", "long", "short", "value", "leverage")
PRICE_SOURCES = {
    "file": "from your file",
    "trade": "from your last trade",
    "manual": "you entered it",
    "tiingo": "from Tiingo",
}


@dataclass(frozen=True)
class Problem:
    """Something left out of a total, or included on an assumption. Never silent."""

    code: str
    message: str
    holding: str | None = None
    symbol: str | None = None  # the symbol whose price or sector would settle it
    excluded: bool = False


@dataclass
class Position:
    holding: Holding
    sector: str
    price: Price | None = None
    share_price: Price | None = None
    value: Node | None = None
    exposure: Node | None = None
    gain: Node | None = None
    delta: Decimal | None = None
    volatility: Node | None = None
    rate: Node | None = None
    days: Node | None = None

    @property
    def id(self) -> str:
        return self.holding.id

    @property
    def name(self) -> str:
        return self.holding.instrument.name


@dataclass
class Book:
    market: Market
    positions: list[Position] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)

    @property
    def as_of(self) -> date:
        return self.market.as_of

    @property
    def exposed(self) -> list[Position]:
        return [p for p in self.positions if p.exposure is not None]

    def figure(self, measure: str) -> Node:
        return _FIGURES[measure](self)

    def position(self, holding_id: str) -> Position | None:
        return next((p for p in self.positions if p.id == holding_id), None)


def build(holdings: list[Holding], market: Market) -> Book:
    book = Book(market)
    known = _known_prices(holdings, market)
    for holding in holdings:
        if holding.quantity == 0:
            continue
        position = Position(holding, market.sector(holding.instrument))
        if holding.instrument.kind == "cash":
            position.value = leaf(holding.id, "Cash", trace.usd(holding.quantity), "usd", lines=holding.lines)
        elif holding.instrument.kind == "option":
            _value_option(book, position, known)
        else:
            _value_stock(book, position, known)
        _add_gain(position)
        book.positions.append(position)
    _note_unclassified(book)
    return book


def _newest(*prices: Price | None) -> Price | None:
    """The latest price wins. On the same day, a price given for the symbol beats the file's."""
    found = [p for p in prices if p is not None]
    return max(found, key=lambda p: (p.as_of, p.source in ("manual", "tiingo"))) if found else None


def _known_prices(holdings: list[Holding], market: Market) -> dict[str, Price]:
    """The newest price of each symbol from any account, for holdings whose own file has none."""
    prices = dict(market.prices)
    for h in holdings:
        if h.instrument.kind != "cash" and h.price is not None:
            prices[h.instrument.symbol] = _newest(prices.get(h.instrument.symbol), h.price)  # type: ignore
    return prices


def _quantity(holding: Holding) -> Node:
    label = "Contracts" if holding.instrument.kind == "option" else "Shares"
    return leaf("quantity", label, holding.quantity, "quantity", lines=holding.lines)


def _price(label: str, price: Price, key: str = "price") -> Node:
    note = f"{price.as_of:%b} {price.as_of.day}, {price.as_of.year}, {PRICE_SOURCES[price.source]}"
    return leaf(key, label, price.value, "price", note=note, lines=(price.line,) if price.line else ())


def _check_age(book: Book, holding: Holding, symbol: str, price: Price) -> None:
    age = (book.as_of - price.as_of).days
    if age > STALE_AFTER_DAYS:
        book.problems.append(Problem("old_price", f"The {symbol} price is {age} days old", holding.id, symbol))


def _value_stock(book: Book, position: Position, known: dict[str, Price]) -> None:
    holding = position.holding
    symbol = holding.instrument.symbol
    price = _newest(holding.price, book.market.prices.get(symbol)) or known.get(symbol)
    if price is None:
        book.problems.append(
            Problem("no_price", f"{symbol} has no price, so it is not in any total", holding.id, symbol, True)
        )
        return
    _check_age(book, holding, symbol, price)
    position.price = position.share_price = price
    position.delta = Decimal(1)
    parts = [_quantity(holding), _price("Price per share", price)]
    position.value = trace.product(holding.id, symbol, parts, meta={"account": holding.account})
    position.exposure = position.value


def _value_option(book: Book, position: Position, known: dict[str, Price]) -> None:
    holding, instrument = position.holding, position.holding.instrument
    assert instrument.expiry and instrument.strike is not None and instrument.right and instrument.underlying
    symbol, underlying = instrument.symbol, instrument.underlying
    days_left = (instrument.expiry - book.as_of).days
    if days_left < 0:
        text = f"{symbol} expired on {instrument.expiry}, so it is not in any total"
        book.problems.append(Problem("expired", text, holding.id, None, True))
        return

    size = leaf("multiplier", "Shares per contract", instrument.multiplier, "quantity")
    price = _newest(holding.price, book.market.prices.get(symbol)) or known.get(symbol)
    meta = {"account": holding.account}
    if price is not None:
        _check_age(book, holding, symbol, price)
        position.price = price
        position.value = trace.product(
            holding.id, symbol, [_quantity(holding), size, _price("Option price", price)], meta=meta
        )
    else:
        text = f"{symbol} has no price, so its value is not in net worth"
        book.problems.append(Problem("no_price", text, holding.id, symbol, True))

    share = known.get(underlying)
    if share is None:
        text = f"{symbol} needs a price for {underlying} shares before its exposure can be counted"
        book.problems.append(Problem("no_share_price", text, holding.id, underlying, True))
        return
    _check_age(book, holding, underlying, share)
    position.share_price = share

    rate = book.market.rate_for(days_left)
    spot = _price(f"{underlying} share price", share, "share_price")
    strike = leaf("strike", "Strike price", instrument.strike, "price")
    position.days = days = leaf(
        "days", "Days until it expires", Decimal(days_left), "days", note=f"Expires {instrument.expiry}"
    )
    position.rate = rate_node = leaf("rate", rate.label, rate.value, "rate", assumed=rate.assumed)
    position.volatility = _volatility(book, position, [spot, strike, days, rate_node])
    delta = trace.option(
        "option_delta",
        "delta",
        "Delta",
        instrument.right,
        [spot, strike, days, rate_node, position.volatility],
        "delta",
        note="How many shares the option behaves like, for each share it covers",
    )
    position.delta = delta.value
    position.exposure = trace.product(holding.id, symbol, [_quantity(holding), size, delta, spot], meta=meta)


def _volatility(book: Book, position: Position, inputs: list[Node]) -> Node:
    instrument, price = position.holding.instrument, position.price
    right = instrument.right or "call"
    if price is not None:
        spot, strike, days, rate = (n.value for n in inputs)
        if black_scholes.implied_volatility(right, spot, strike, int(days), rate, price.value) is not None:
            return trace.option(
                "option_volatility",
                "volatility",
                "Volatility",
                right,
                [*inputs, _price("Option price", price)],
                "volatility",
                note="Solved from the option's own price",
            )
    default = book.market.default_volatility
    text = f"{instrument.symbol} uses an assumed volatility of {default * 100:.0f}%"
    book.problems.append(Problem("assumed_volatility", text, position.id))
    note = "Its price does not contain enough time value to solve for this" if price else "It has no price"
    return leaf("volatility", "Volatility, assumed", default, "volatility", assumed=True, note=note)


def _add_gain(position: Position) -> None:
    holding = position.holding
    if position.value is None or holding.average_cost is None or holding.instrument.kind == "cash":
        return
    parts = [_quantity(holding)]
    if holding.instrument.kind == "option":
        parts.append(leaf("multiplier", "Shares per contract", holding.instrument.multiplier, "quantity"))
    parts.append(leaf("average_cost", "Average cost", holding.average_cost, "price", lines=holding.lines))
    cost = trace.product("cost", "What it cost", parts)
    now = Node("value", "Worth now", *_same(position.value))
    position.gain = trace.difference("gain", "Gain or loss not yet taken", now, cost)


def _same(node: Node) -> tuple:
    return (node.value, node.unit, node.op, node.children, node.places, node.note, node.assumed, node.lines)


def _note_unclassified(book: Book) -> None:
    names = {p.name for p in book.exposed if p.sector == UNCLASSIFIED}
    for name in sorted(names):
        book.problems.append(Problem("no_sector", f"{name} has no sector yet", None, name))


# ---- figures ----


def group(key: str, label: str, positions: list[Position], by: Callable[[Position], str], leaf_of: Callable) -> Node:
    """Sum positions under a grouping, largest first."""
    groups: dict[str, list[Position]] = defaultdict(list)
    for p in positions:
        groups[by(p)].append(p)
    nodes = [trace.total(name, name, _sorted([leaf_of(p) for p in ps])) for name, ps in groups.items()]
    return trace.total(key, label, _sorted(nodes))


def by_sector(key: str, label: str, positions: list[Position], leaf_of: Callable[[Position], Node]) -> Node:
    """Sector, then company, then position."""
    sectors: dict[str, list[Position]] = defaultdict(list)
    for p in positions:
        sectors[p.sector].append(p)
    nodes = [group(sector, sector, ps, lambda p: p.name, leaf_of) for sector, ps in sectors.items()]
    return trace.total(key, label, _sorted(nodes))


def _sorted(nodes: list[Node]) -> list[Node]:
    return sorted(nodes, key=lambda n: (-abs(n.value), n.key))


def _exposure(p: Position) -> Node:
    assert p.exposure is not None
    return p.exposure


def _size(p: Position) -> Node:
    return trace.absolute(p.id, p.holding.instrument.symbol, _exposure(p), meta={"account": p.holding.account})


def _net(book: Book) -> Node:
    return by_sector("net", "Net exposure", book.exposed, _exposure)


def _gross(book: Book) -> Node:
    return by_sector("gross", "Gross exposure", book.exposed, _size)


def _long(book: Book) -> Node:
    return by_sector("long", "Long exposure", [p for p in book.exposed if _exposure(p).value > 0], _exposure)


def _short(book: Book) -> Node:
    return by_sector("short", "Short exposure", [p for p in book.exposed if _exposure(p).value < 0], _exposure)


def _value(book: Book) -> Node:
    priced = [p for p in book.positions if p.value is not None]
    return group("value", "Net worth", priced, lambda p: p.holding.account, lambda p: p.value)


def _leverage(book: Book) -> Node:
    return trace.quotient(
        "leverage",
        "Gross exposure per dollar of net worth",
        _gross(book),
        _value(book),
        "ratio",
        "0.01",
    )


_FIGURES: dict[str, Callable[[Book], Node]] = {
    "net": _net,
    "gross": _gross,
    "long": _long,
    "short": _short,
    "value": _value,
    "leverage": _leverage,
}


@dataclass(frozen=True)
class Slice:
    name: str
    long: Decimal
    short: Decimal
    count: int

    @property
    def net(self) -> Decimal:
        return self.long + self.short

    @property
    def gross(self) -> Decimal:
        return self.long - self.short


def slices(book: Book, by: Callable[[Position], str]) -> list[Slice]:
    groups: dict[str, list[Decimal]] = defaultdict(list)
    for p in book.exposed:
        groups[by(p)].append(_exposure(p).value)
    made = [
        Slice(name, sum((v for v in vs if v > 0), ZERO), sum((v for v in vs if v < 0), ZERO), len(vs))
        for name, vs in groups.items()
    ]
    return sorted(made, key=lambda s: (-s.gross, s.name))


def cash(book: Book) -> Decimal:
    return sum((p.value.value for p in book.positions if p.sector == CASH and p.value), ZERO)
