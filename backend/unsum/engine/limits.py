"""Limits a person sets for themselves, as a percentage of net worth."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from unsum.engine import trace
from unsum.engine.book import Book, Position
from unsum.engine.trace import Node
from unsum.engine.types import UNCLASSIFIED

MEASURES = ("company", "sector", "gross", "net")


@dataclass(frozen=True)
class Limit:
    id: str
    measure: str
    percent: Decimal


@dataclass(frozen=True)
class Reading:
    limit: Limit
    subject: str
    share: Node  # percent of net worth, with its working
    over_by: Decimal  # dollars above the limit; negative is room left


def measurable(book: Book) -> bool:
    """A share of net worth means nothing when there is none, however large the exposure is."""
    return book.figure("value").value > 0


def read(book: Book, limit: Limit) -> list[Reading]:
    """Every company or sector measured against the limit, closest to it first. Empty if it is not measurable."""
    if not measurable(book):
        return []
    worth = book.figure("value")
    if limit.measure in ("gross", "net"):
        sizes = [(f"{limit.measure.capitalize()} exposure", book.figure(limit.measure))]
    else:
        sizes = _grouped(book, (lambda p: p.name) if limit.measure == "company" else (lambda p: p.sector))
        if limit.measure == "sector":
            sizes = [(name, node) for name, node in sizes if name != UNCLASSIFIED]
    readings = []
    for subject, node in sizes:
        size = trace.absolute("size", f"{subject}, long and short together", node)
        share = trace.quotient(subject, f"{subject} share of net worth", size, worth, "percent", "0.01")
        allowed = trace.usd(worth.value * limit.percent / 100)
        readings.append(Reading(limit, subject, share, size.value - allowed))
    return sorted(readings, key=lambda r: (-r.over_by, r.subject))


def _grouped(book: Book, by) -> list[tuple[str, Node]]:
    groups: dict[str, list[Position]] = defaultdict(list)
    for p in book.exposed:
        groups[by(p)].append(p)
    return [(name, trace.total("net", name, [p.exposure for p in ps])) for name, ps in groups.items()]
