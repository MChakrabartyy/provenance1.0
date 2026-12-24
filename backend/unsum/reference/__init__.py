"""Sectors for widely held symbols, so most portfolios are classified without a lookup."""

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
def known_sectors() -> dict[str, str]:
    with (Path(__file__).parent / "sectors.csv").open(newline="") as f:
        return {row["symbol"]: row["sector"] for row in csv.DictReader(f)}
