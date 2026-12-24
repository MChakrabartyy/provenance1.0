"""A company's sector, from the industry code (SIC) on its SEC filings. Free, with no key.

The SEC asks automated clients to identify themselves, so this needs UNSUM_SEC_USER_AGENT to be set.
"""

from __future__ import annotations

import time

import httpx

TICKERS = "https://www.sec.gov/files/company_tickers.json"
COMPANY = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
PAUSE = 0.12  # the SEC allows ten requests a second

# Ranges are checked in order, so the narrow ones come before the broad ones around them.
_RANGES = (
    (3674, 3674, "Semiconductors"),
    (2833, 2836, "Healthcare"),
    (3841, 3851, "Healthcare"),
    (5122, 5122, "Healthcare"),
    (5912, 5912, "Healthcare"),
    (6324, 6324, "Healthcare"),
    (8000, 8099, "Healthcare"),
    (8731, 8731, "Healthcare"),
    (7370, 7374, "Technology"),
    (3570, 3579, "Technology"),
    (3660, 3672, "Technology"),
    (3677, 3679, "Technology"),
    (3711, 3716, "Consumer"),
    (4800, 4899, "Communication"),
    (2710, 2741, "Communication"),
    (7810, 7841, "Communication"),
    (4900, 4991, "Utilities"),
    (1200, 1389, "Energy"),
    (2900, 2999, "Energy"),
    (4610, 4619, "Energy"),
    (1000, 1099, "Materials"),
    (1400, 1499, "Materials"),
    (2600, 2699, "Materials"),
    (2800, 2829, "Materials"),
    (2851, 2899, "Materials"),
    (3300, 3399, "Materials"),
    (6500, 6553, "Real estate"),
    (6798, 6798, "Real estate"),
    (6000, 6799, "Financials"),
    (2000, 2399, "Consumer"),
    (2840, 2844, "Consumer"),
    (3100, 3199, "Consumer"),
    (5000, 5999, "Consumer"),
    (7000, 7299, "Consumer"),
    (7900, 7999, "Consumer"),
    (1500, 1799, "Industrials"),
    (3400, 3999, "Industrials"),
    (4000, 4799, "Industrials"),
    (7300, 7399, "Industrials"),
    (8700, 8799, "Industrials"),
)


def sector_for(code: int) -> str:
    return next((name for low, high, name in _RANGES if low <= code <= high), "Other")


def sectors(http: httpx.Client, user_agent: str, symbols: list[str]) -> dict[str, tuple[str, str]]:
    """symbol -> (sector, the SEC's own description). Symbols the SEC does not list are left out."""
    headers = {"User-Agent": user_agent}
    listing = http.get(TICKERS, headers=headers)
    listing.raise_for_status()
    numbers = {row["ticker"].upper(): int(row["cik_str"]) for row in listing.json().values()}
    found = {}
    for symbol in symbols:
        number = numbers.get(symbol.replace(".", "-"))
        if number is None:
            continue
        time.sleep(PAUSE)
        response = http.get(COMPANY.format(cik=number), headers=headers)
        response.raise_for_status()
        company = response.json()
        if code := company.get("sic"):
            found[symbol] = (sector_for(int(code)), company.get("sicDescription", ""))
    return found
