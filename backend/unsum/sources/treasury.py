"""Daily Treasury par yields, from the public XML feed. Free, with no key."""

from __future__ import annotations

import re
import time
from datetime import date, timedelta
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


Curve = dict[str, Decimal]


class Feed:
    """The Treasury's feed, one calendar year at a time. Remembered for an hour, and a failure for a minute, so a
    slow day at the Treasury does not become a slow day here."""

    KEEP = 3600
    RETRY = 60
    TIMEOUT = 5

    def __init__(self, http: httpx.Client) -> None:
        self._http = http
        self._years: dict[int, tuple[float, dict[date, Curve]]] = {}
        self._failed: dict[int, float] = {}

    def on_or_before(self, day: date, within: timedelta = timedelta(days=10)) -> tuple[date, Curve] | None:
        """The newest day published up to `day`. Early in January that is still in last year's feed."""
        earliest = day - within
        for year in dict.fromkeys((day.year, earliest.year)):
            published = self._year(year)
            if found := [on for on in published if earliest <= on <= day]:
                return max(found), published[max(found)]
        return None

    def _year(self, year: int) -> dict[date, Curve]:
        now = time.monotonic()
        if year in self._years and now - self._years[year][0] < self.KEEP:
            return self._years[year][1]
        if year in self._failed and now - self._failed[year] < self.RETRY:
            raise ValueError("the Treasury did not answer a moment ago")
        params = {"data": "daily_treasury_yield_curve", "field_tdr_date_value": str(year)}
        try:
            response = self._http.get(URL, params=params, timeout=self.TIMEOUT)
            response.raise_for_status()
        except httpx.HTTPError:
            self._failed[year] = now
            raise
        days = parse(response.text)
        self._years[year] = (now, days)
        return days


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
