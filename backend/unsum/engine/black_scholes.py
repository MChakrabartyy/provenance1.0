"""Option value and delta, and the volatility implied by an option's price.

This is the only module that uses floats, because the formulas need logs and exponentials. Results are
rounded to a fixed number of places before they leave, so everything after this point is exact.

European exercise and no dividends are assumed. Listed US stock options can be exercised early, so deltas
for deep in-the-money puts, and for calls near a dividend, are approximate.
"""

from __future__ import annotations

import math
from decimal import Decimal

SIX = Decimal("0.000001")
MAX_VOLATILITY = 5.0
MIN_TIME_VALUE = 0.005


def _cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _d1(spot: float, strike: float, years: float, rate: float, vol: float) -> float:
    return (math.log(spot / strike) + (rate + 0.5 * vol * vol) * years) / (vol * math.sqrt(years))


def _value(right: str, spot: float, strike: float, years: float, rate: float, vol: float) -> float:
    discounted = strike * math.exp(-rate * max(years, 0.0))
    if spot <= 0 or years <= 0 or vol <= 0:
        return max(0.0, spot - discounted) if right == "call" else max(0.0, discounted - spot)
    d1 = _d1(spot, strike, years, rate, vol)
    d2 = d1 - vol * math.sqrt(years)
    if right == "call":
        return spot * _cdf(d1) - discounted * _cdf(d2)
    return discounted * _cdf(-d2) - spot * _cdf(-d1)


def _rounded(x: float) -> Decimal:
    return Decimal(repr(x)).quantize(SIX)


def value(right: str, spot: Decimal, strike: Decimal, days: int, rate: Decimal, vol: Decimal) -> Decimal:
    """Option value per share."""
    return _rounded(_value(right, float(spot), float(strike), days / 365.0, float(rate), float(vol)))


def delta(right: str, spot: Decimal, strike: Decimal, days: int, rate: Decimal, vol: Decimal) -> Decimal:
    """How many shares the option behaves like, per share it covers."""
    s, k = float(spot), float(strike)
    if days <= 0 or vol <= 0 or s <= 0:
        if right == "call":
            return Decimal(1) if s > k else Decimal(0)
        return Decimal(-1) if s < k else Decimal(0)
    call = _cdf(_d1(s, k, days / 365.0, float(rate), float(vol)))
    return _rounded(call if right == "call" else call - 1.0)


def implied_volatility(
    right: str, spot: Decimal, strike: Decimal, days: int, rate: Decimal, price: Decimal
) -> Decimal | None:
    """The volatility that makes the formula agree with the market price.

    None when no volatility can: the price is at or below what exercising is worth, or too little time
    value is left to say anything useful.
    """
    s, k, years, r, target = float(spot), float(strike), days / 365.0, float(rate), float(price)
    if days <= 0 or s <= 0 or target <= 0:
        return None
    low, high = 0.0001, MAX_VOLATILITY
    if target <= _value(right, s, k, years, r, low) + MIN_TIME_VALUE:
        return None
    if target >= _value(right, s, k, years, r, high):
        return None
    for _ in range(80):
        middle = (low + high) / 2
        if _value(right, s, k, years, r, middle) < target:
            low = middle
        else:
            high = middle
    return _rounded((low + high) / 2)
