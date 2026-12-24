"""Daily Treasury par yields, from the public XML feed. Free, with no key."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

import httpx

URL = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
TENORS = {
    "BC_1MONTH": "1M",
    "BC_2MONTH": "2M",
    "BC_3MONTH": "3M",
    "BC_6MONTH": "6M",
    "BC_1YEAR": "1Y",
    "BC_2YEAR": "2Y",
    "BC_3YEAR": "3Y",
    "BC_5YEAR": "5Y",
}
_ENTRY = re.compile(r"<m:properties>(.*?)</m:properties>", re.DOTALL)
_FIELD = re.compile(r"<d:(\w+)[^>]*>([^<]+)</d:\1>")


def latest(http: httpx.Client, today: date) -> tuple[date, dict[str, Decimal]]:
    """The most recent day published. Early in January that is still in last year's feed."""
    for year in (today.year, today.year - 1):
        params = {"data": "daily_treasury_yield_curve", "field_tdr_date_value": str(year)}
        response = http.get(URL, params=params)
        response.raise_for_status()
        days = parse(response.text)
        if days:
            on = max(days)
            return on, days[on]
    raise ValueError("no rates published")


def parse(xml: str) -> dict[date, dict[str, Decimal]]:
    """The fields are flat and simple, so this reads them directly rather than trust an XML parser with
    entities from the network."""
    days = {}
    for entry in _ENTRY.findall(xml):
        fields = dict(_FIELD.findall(entry))
        found = {tenor: Decimal(fields[name]) / 100 for name, tenor in TENORS.items() if name in fields}
        if "NEW_DATE" in fields and found:
            days[date.fromisoformat(fields["NEW_DATE"][:10])] = found
    return days
