"""End-of-day prices from Tiingo, using the person's own free key, so prices are theirs to use."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from urllib.parse import quote

import httpx

URL = "https://api.tiingo.com/tiingo/daily/{symbol}/prices"


class BadKey(Exception):
    pass


class LimitReached(Exception):
    pass


def latest(http: httpx.Client, key: str, symbol: str) -> tuple[date, Decimal] | None:
    """The last close, or None when Tiingo does not cover the symbol."""
    address = URL.format(symbol=quote(symbol.replace(".", "-"), safe=""))
    response = http.get(address, headers={"Authorization": f"Token {key}"})
    if response.status_code in (401, 403):
        raise BadKey
    if response.status_code == 429:
        raise LimitReached
    if response.status_code == 404:
        return None
    response.raise_for_status()
    found = response.json(parse_float=Decimal)
    if not found:
        return None
    return date.fromisoformat(found[-1]["date"][:10]), Decimal(found[-1]["close"])
