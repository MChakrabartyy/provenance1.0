"""What the engine takes in. Plain data: nothing here knows about the database or HTTP."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

ZERO = Decimal(0)
ONE = Decimal(1)
CENT = Decimal("0.01")

UNCLASSIFIED = "Unclassified"
CASH = "Cash"

TENOR_DAYS = {"1M": 30, "2M": 61, "3M": 91, "6M": 182, "1Y": 365, "2Y": 730, "3Y": 1095, "5Y": 1826}


@dataclass(frozen=True)
class SourceLine:
    """One line of an imported file, as it was written."""

    row_id: int
    file: str
    line: int
    text: str


@dataclass(frozen=True)
class Instrument:
    symbol: str
    kind: str  # stock | option | cash
    underlying: str | None = None
    expiry: date | None = None
    strike: Decimal | None = None
    right: str | None = None  # call | put
    multiplier: Decimal = ONE

    @property
    def name(self) -> str:
        """The company or fund behind the instrument. Options belong to their underlying."""
        return self.underlying or self.symbol


@dataclass(frozen=True)
class Price:
    value: Decimal
    as_of: date
    source: str  # file | trade | manual | tiingo
    line: SourceLine | None = None


@dataclass(frozen=True)
class Rate:
    value: Decimal
    label: str
    assumed: bool = False


@dataclass(frozen=True)
class Trade:
    """Quantity is signed: buys are positive and sells are negative."""

    symbol: str
    quantity: Decimal
    price: Decimal
    on: date
    line: SourceLine
    turn: int = 0  # its place among trades on the same day


@dataclass(frozen=True)
class Holding:
    id: str
    account: str
    instrument: Instrument
    quantity: Decimal
    price: Price | None
    average_cost: Decimal | None = None
    realized: Decimal | None = None
    title: str | None = None  # the company or fund, as the file names it
    lines: tuple[SourceLine, ...] = ()


@dataclass
class Market:
    """Everything the engine needs that is not in a holding."""

    as_of: date
    prices: dict[str, Price] = field(default_factory=dict)
    sectors: dict[str, str] = field(default_factory=dict)
    rates: dict[str, Rate] = field(default_factory=dict)  # tenor -> rate
    default_rate: Decimal = Decimal("0.04")
    default_volatility: Decimal = Decimal("0.30")

    def sector(self, instrument: Instrument) -> str:
        if instrument.kind == "cash":
            return CASH
        return self.sectors.get(instrument.name, UNCLASSIFIED)

    def rate_for(self, days: int) -> Rate:
        """The Treasury rate whose maturity is closest to the time left."""
        if not self.rates:
            return Rate(self.default_rate, "Interest rate, assumed", assumed=True)
        return self.rates[min(self.rates, key=lambda t: (abs(TENOR_DAYS[t] - days), TENOR_DAYS[t]))]
