"""A figure together with how it was made.

A Node holds a value, the operation that produced it, and the nodes it was made from. `check` redoes the
arithmetic of a whole tree, which is how the tests know that a working shown on screen is true.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from unsum.engine import black_scholes
from unsum.engine.types import CENT, ONE, ZERO, SourceLine


@dataclass(frozen=True)
class Node:
    key: str
    label: str
    value: Decimal
    unit: str  # usd | quantity | price | ratio | percent | days | delta | volatility | rate
    op: str = "input"  # input | sum | product | difference | quotient | absolute | option_*
    children: tuple[Node, ...] = ()
    places: Decimal | None = None  # rounding applied to the result, if any
    note: str | None = None
    assumed: bool = False
    lines: tuple[SourceLine, ...] = ()
    meta: dict[str, Any] = field(default_factory=dict)


def usd(value: Decimal) -> Decimal:
    """Dollars, rounded to the cent."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP) + ZERO  # adding zero turns -0.00 into 0.00


def leaf(key: str, label: str, value: Decimal, unit: str, **extra: Any) -> Node:
    return Node(key, label, value, unit, **extra)


def _made(node: Node) -> Node:
    return replace(node, value=compute(node))


def total(key: str, label: str, children: list[Node], unit: str = "usd", **extra: Any) -> Node:
    return _made(Node(key, label, ZERO, unit, "sum", tuple(children), **extra))


def product(key: str, label: str, children: list[Node], unit: str = "usd", **extra: Any) -> Node:
    extra.setdefault("places", CENT if unit == "usd" else None)
    return _made(Node(key, label, ZERO, unit, "product", tuple(children), **extra))


def difference(key: str, label: str, left: Node, right: Node, unit: str = "usd", **extra: Any) -> Node:
    return _made(Node(key, label, ZERO, unit, "difference", (left, right), **extra))


def quotient(key: str, label: str, top: Node, bottom: Node, unit: str, places: str, **extra: Any) -> Node:
    return _made(Node(key, label, ZERO, unit, "quotient", (top, bottom), Decimal(places), **extra))


def absolute(key: str, label: str, child: Node, **extra: Any) -> Node:
    return _made(Node(key, label, ZERO, child.unit, "absolute", (child,), **extra))


def option(op: str, key: str, label: str, right: str, inputs: list[Node], unit: str, **extra: Any) -> Node:
    """inputs are: share price, strike, days left, rate, then volatility (or the option's price)."""
    return _made(Node(key, label, ZERO, unit, op, tuple(inputs), meta={"right": right}, **extra))


def compute(node: Node) -> Decimal:
    """Work a node's value out again from its children."""
    values = [c.value for c in node.children]
    if node.op == "input":
        return node.value
    if node.op == "sum":
        result = sum(values, ZERO)
    elif node.op == "product":
        result = ONE
        for v in values:
            result *= v
    elif node.op == "difference":
        result = values[0] - values[1]
    elif node.op == "quotient":
        result = values[0] / values[1] if values[1] else ZERO
        if node.unit == "percent":
            result *= 100
    elif node.op == "absolute":
        result = abs(values[0])
    elif node.op in ("option_delta", "option_value", "option_volatility"):
        spot, strike, days, rate, last = values
        right = node.meta["right"]
        if node.op == "option_delta":
            return black_scholes.delta(right, spot, strike, int(days), rate, last)
        if node.op == "option_value":
            return black_scholes.value(right, spot, strike, int(days), rate, last)
        solved = black_scholes.implied_volatility(right, spot, strike, int(days), rate, last)
        if solved is None:
            raise ValueError(f"{node.label}: no volatility fits these inputs")
        return solved
    else:
        raise ValueError(f"unknown operation {node.op}")
    if node.places is not None:
        result = result.quantize(node.places, rounding=ROUND_HALF_UP)
    return result + ZERO


def walk(node: Node) -> Iterator[Node]:
    yield node
    for child in node.children:
        yield from walk(child)


def check(node: Node) -> list[str]:
    """Every place where a tree does not add up. An empty list means the working is right."""
    return [
        f"{n.key}: shown as {n.value}, works out to {again}" for n in walk(node) if (again := compute(n)) != n.value
    ]


def find(node: Node, path: list[str]) -> Node | None:
    current: Node | None = node
    for key in path:
        current = next((c for c in current.children if c.key == key), None) if current else None
    return current
