"""Finding the table inside a broker's CSV file and working out what its columns mean.

Exports often start with a title, end with a disclaimer, and name the same column differently. The table
starts at the first line that names a symbol and a quantity. Every row keeps its line number and text.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date
from itertools import islice

from unsum.importing.text import find_date

MAX_ROWS = 5000
MAX_BYTES = 2_000_000
_SEARCH = 40

POSITIONS = "positions"
TRADES = "trades"

ALIASES: dict[str, tuple[str, ...]] = {
    "symbol": ("symbol", "ticker", "tickersymbol", "symbolcusip", "symboldescription", "instrument", "security"),
    "quantity": ("quantity", "qty", "qtyquantity", "shares", "units", "position", "amountofshares"),
    "price": (
        "price", "lastprice", "currentprice", "closeprice", "closingprice", "shareprice", "marketprice", "last",
        "close", "px", "executionprice", "fillprice", "tradeprice", "avgprice", "pricepershare",
    ),
    "value": ("currentvalue", "marketvalue", "mktval", "mktvalmarketvalue", "value", "totalvalue", "positionvalue"),
    "average_cost": (
        "averagecostbasis", "averagecost", "avgcost", "costshare", "costpershare", "unitcost", "averageprice",
        "costbasisshare",
    ),
    "total_cost": ("costbasistotal", "costbasis", "totalcost", "totalcostbasis", "bookvalue"),
    "description": ("description", "securitydescription", "securityname", "companyname", "name"),
    "account": ("accountname", "account", "accountnumber", "portfolio"),
    "sector": ("sector", "gicssector"),
    "date": ("date", "tradedate", "rundate", "transactiondate", "activitydate", "time", "datetime", "executed"),
    "action": ("action", "side", "transaction", "transactiontype", "transcode", "buysell", "type", "activity"),
    # A trade number belongs to one fill. An order number can be shared by several.
    "trade_id": ("tradeid", "executionid", "transactionid", "id"),
    "order_id": ("orderid", "ordernumber", "reference", "confirmation"),
}  # fmt: skip

FIELDS = {
    POSITIONS: (
        "symbol", "quantity", "price", "value", "average_cost", "total_cost", "account", "sector", "description",
    ),
    TRADES: ("date", "action", "symbol", "quantity", "price", "account", "trade_id", "order_id"),
}  # fmt: skip
REQUIRED = {POSITIONS: ("symbol", "quantity"), TRADES: ("date", "symbol", "quantity", "price")}


class NotATable(ValueError):
    """The file cannot be read as positions or trades. The message is shown to the person."""


@dataclass(frozen=True)
class Line:
    number: int
    text: str
    cells: tuple[str, ...]


@dataclass(frozen=True)
class Table:
    headers: tuple[str, ...]
    header_line: int
    rows: tuple[Line, ...]
    mapping: dict[str, int]  # field -> column
    kind: str
    dated: date | None


def _plain(header: str) -> str:
    return re.sub(r"[^a-z]", "", header.lower())


def match_columns(headers: tuple[str, ...] | list[str]) -> dict[str, int]:
    """Best column for each field. Earlier aliases win, and no column is used twice."""
    plain = [_plain(h) for h in headers]
    found: dict[str, int] = {}
    for name, aliases in ALIASES.items():
        for alias in aliases:
            column = next((i for i, p in enumerate(plain) if p == alias and i not in found.values()), None)
            if column is not None:
                found[name] = column
                break
    return found


def _columns_known(source: list[str], delimiter: str) -> int:
    """How many columns the best header row has when the file is split this way. Counting the characters
    instead would go wrong on numbers such as 10,000."""
    try:
        return max(
            (len(match_columns(cells)) for cells in islice(csv.reader(source, delimiter=delimiter), _SEARCH)), default=0
        )
    except csv.Error:
        return 0


def _lines(text: str) -> list[Line]:
    source = text.lstrip("\ufeff").splitlines()
    reader = csv.reader(source, delimiter=max(",\t;", key=lambda mark: _columns_known(source, mark)))
    lines, previous = [], 0
    try:
        for cells in reader:
            raw = "\n".join(source[previous : reader.line_num])
            lines.append(Line(previous + 1, raw, tuple(c.strip() for c in cells)))
            previous = reader.line_num
    except csv.Error as error:
        raise NotATable(f"Line {reader.line_num} is not valid CSV") from error
    return lines


def read(text: str) -> Table:
    if len(text.encode()) > MAX_BYTES:
        raise NotATable("This file is over 2 MB. Export a shorter date range and try again")
    if "\x00" in text or text.startswith("PK"):
        raise NotATable("This looks like a spreadsheet. Save it as CSV and try again")
    lines = _lines(text)
    found = [match_columns(line.cells) for line in lines[:_SEARCH]]
    index = next((i for i, columns in enumerate(found) if "symbol" in columns and "quantity" in columns), None)
    if index is None:
        # Perhaps a header with a name nobody has met yet. The person can say which column is which.
        index = max(range(len(found)), key=lambda i: len(found[i]), default=None)
        if index is None or len(found[index]) < 2:
            raise NotATable("No row in this file names its columns, such as symbol, quantity and price")
    line, mapping = lines[index], found[index]
    kind = TRADES if "date" in mapping and "price" in mapping and "value" not in mapping else POSITIONS
    rows = tuple(r for r in lines[index + 1 :] if any(r.cells))
    if not rows:
        raise NotATable("The file has column names but no rows under them")
    if len(rows) > MAX_ROWS:
        raise NotATable(f"This file has {len(rows):,} rows. The most Unsum can read at once is {MAX_ROWS:,}")
    around = [r.text for r in lines[:index]] + [r.text for r in rows[-8:]]
    return Table(line.cells, line.number, rows, mapping, kind, find_date(around))


def fields_of(table: Table, line: Line, mapping: dict[str, int], kind: str) -> dict[str, str]:
    """The text in each mapped column of a row."""
    return {
        name: line.cells[column]
        for name, column in mapping.items()
        if name in FIELDS[kind] and 0 <= column < len(line.cells)
    }
