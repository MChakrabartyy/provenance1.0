"""Sectors and names for widely held symbols, so most portfolios need no lookup."""

import csv
from functools import cache
from pathlib import Path

SECTORS = (
    "Technology",
    "Semiconductors",
    "Communication",
    "Consumer",
    "Healthcare",
    "Financials",
    "Energy",
    "Industrials",
    "Materials",
    "Utilities",
    "Real estate",
    "Broad funds",
    "Bond funds",
    "Other",
)


@cache
def _known() -> tuple[dict[str, str], ...]:
    with (Path(__file__).parent / "sectors.csv").open(newline="") as f:
        return tuple(csv.DictReader(f))


@cache
def known_sectors() -> dict[str, str]:
    return {row["symbol"]: row["sector"] for row in _known()}


@cache
def known_titles() -> dict[str, str]:
    return {row["symbol"]: row["title"] for row in _known()}
