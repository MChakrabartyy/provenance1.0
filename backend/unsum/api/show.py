"""Turning engine results into JSON. Every amount is sent as a string, so no digit is lost on the way."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from unsum.engine.book import Book, Position, Problem
from unsum.engine.trace import Node
from unsum.engine.types import SourceLine
from unsum.importing.table import REQUIRED
from unsum.portfolio import StoredRow
from unsum.reference import known_titles


def amount(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:f}"


def line(source: SourceLine) -> dict[str, Any]:
    return {"row": source.row_id, "file": source.file, "line": source.line, "text": source.text}


def node(n: Node, depth: int) -> dict[str, Any]:
    """`depth` levels of children. `hidden` says how many more a node has below that."""
    shown = depth > 0
    return {
        "key": n.key,
        "label": n.label,
        "value": amount(n.value),
        "unit": n.unit,
        "op": n.op,
        "note": n.note,
        "assumed": n.assumed,
        "account": n.meta.get("account"),
        "lines": [line(s) for s in n.lines],
        "children": [node(c, depth - 1) for c in n.children] if shown else [],
        "hidden": 0 if shown else len(n.children),
    }


def problem(p: Problem) -> dict[str, Any]:
    return {
        "code": p.code,
        "message": p.message,
        "position": p.holding,
        "symbol": p.symbol,
        "excluded": p.excluded,
    }


def title(p: Position) -> str | None:
    """The company or fund in words. The bundled name reads better than a broker's capitals."""
    return known_titles().get(p.name) or p.holding.title


def position(p: Position, worth: Decimal) -> dict[str, Any]:
    exposure = p.exposure.value if p.exposure else None
    instrument = p.holding.instrument
    gain = p.gain.value if p.gain else None
    cost = abs(p.value.value - gain) if p.value and gain is not None else Decimal(0)
    return {
        "id": p.id,
        "account": p.holding.account,
        "symbol": instrument.symbol,
        "name": p.name,
        "title": title(p),
        "kind": instrument.kind,
        "sector": p.sector,
        "quantity": amount(p.holding.quantity),
        "price": amount(p.price.value) if p.price else None,
        "price_date": p.price.as_of if p.price else None,
        "value": amount(p.value.value) if p.value else None,
        "exposure": amount(exposure),
        "share_of_worth": percent(exposure, worth),
        "gain": amount(gain),
        "gain_percent": percent(gain, cost),
        "delta": amount(p.delta),
    }


def percent(part: Decimal | None, whole: Decimal) -> str | None:
    if part is None or whole <= 0:
        return None
    return amount((part / whole * 100).quantize(Decimal("0.1")))


def held_row(r: StoredRow) -> dict[str, Any]:
    return {
        "id": r.id,
        "import_id": r.import_id,
        "file": r.file,
        "kind": r.kind,
        "line": r.line,
        "text": r.text,
        "account": r.account,
        # A row that was cut short has no text for its last columns. They are offered empty, to be filled in.
        "fields": dict.fromkeys(REQUIRED[r.kind], "") | r.fields,
        "rule": r.rule,
        "reason": r.reason,
    }


def worth(book: Book) -> Decimal:
    return book.figure("value").value
