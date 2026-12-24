"""The sample portfolio: made-up files read by the same importer as everyone else's.

It lives in memory, so it works without a database and nobody can change it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import cache
from pathlib import Path

from unsum.engine.limits import Limit
from unsum.engine.types import Rate
from unsum.importing import rows, table
from unsum.portfolio import StoredRow

FILES = (
    ("fidelity-2026-11-30.csv", date(2026, 11, 30)),
    ("schwab-2026-11-30.csv", date(2026, 11, 30)),
    ("fidelity-2026-12-22.csv", date(2026, 12, 22)),
    ("schwab-2026-12-22.csv", date(2026, 12, 22)),
    ("trades-2026.csv", date(2026, 12, 22)),
)
ACCOUNTS = {"fidelity": "Brokerage", "schwab": "Options", "trades": "Trading"}
RATES = {
    "1M": Rate(Decimal("0.0368"), "One-month Treasury rate, made up"),
    "3M": Rate(Decimal("0.0375"), "Three-month Treasury rate, made up"),
}
LIMITS = [
    Limit("s1", "company", Decimal(20)),
    Limit("s2", "sector", Decimal(35)),
    Limit("s3", "gross", Decimal(150)),
]


@dataclass(frozen=True)
class SampleImport:
    id: int
    filename: str
    kind: str
    as_of: date
    rows: list[rows.Row]


@cache
def imports() -> tuple[SampleImport, ...]:
    made = []
    for number, (name, on) in enumerate(FILES, start=1):
        text = (Path(__file__).parent / name).read_text()
        read = table.read(text)
        account = ACCOUNTS[name.split("-")[0]]
        checked = rows.check_table(read, read.kind, read.mapping, account, on)
        made.append(SampleImport(number, name, read.kind, on, checked))
    return tuple(made)


@cache
def stored() -> tuple[StoredRow, ...]:
    return tuple(
        StoredRow(
            id=item.id * 1000 + row.line,
            import_id=item.id,
            file=item.filename,
            kind=item.kind,
            as_of=item.as_of,
            account=row.checked.account,
            line=row.line,
            text=row.text,
            data=row.checked.data,
            status=row.checked.status,
            fields=row.fields,
            rule=row.checked.rule,
            reason=row.checked.reason,
        )
        for item in imports()
        for row in item.rows
        if row.checked.status != rows.IGNORED
    )
