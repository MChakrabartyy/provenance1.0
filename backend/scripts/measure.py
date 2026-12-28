"""Measures a running Unsum, for the figures in docs/case-study.md.

    uv run python scripts/measure.py http://localhost:8000

It signs up a throwaway account on that server, so point it at a local one. It waits when it meets the limit on
requests, so it takes a few minutes.
"""

from __future__ import annotations

import secrets
import statistics
import sys
import time
from collections.abc import Callable
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parents[1]))

from unsum import store
from unsum.engine import book as books
from unsum.engine import trace

ROUNDS = 200
BIG_FILE = 5_000


def timed(name: str, call: Callable[[], httpx.Response], rounds: int = ROUNDS) -> None:
    took = []
    for _ in range(rounds):
        began = time.perf_counter()
        while (answer := call()).status_code == 429:
            time.sleep(int(answer.headers["retry-after"]))
            began = time.perf_counter()
        answer.raise_for_status()
        took.append((time.perf_counter() - began) * 1000)
    slow = f", 95th percentile {statistics.quantiles(took, n=20)[-1]:.0f} ms" if rounds >= 100 else ""
    print(f"{name}: median {statistics.median(took):.0f} ms{slow}")


def sums_checked() -> tuple[int, int]:
    """Redoes every sum behind every total of the sample, on every date. Returns how many, and how many were wrong."""
    sample, checked, wrong = store.Sample(), 0, 0
    for on in sample.dates():
        book = store.valued(sample, on)
        assert book is not None
        for node in (n for measure in books.MEASURES for n in trace.walk(book.figure(measure))):
            if node.children:
                checked += 1
                wrong += trace.compute(node) != node.value
    return checked, wrong


def main(address: str) -> None:
    checked, wrong = sums_checked()
    print(f"sums redone: {checked}, wrong: {wrong}")
    with httpx.Client(base_url=address, timeout=120) as web:
        timed("overview", lambda: web.get("/api/sample/overview"))
        timed("what if", lambda: web.post("/api/sample/scenario", json={"market": "-0.2"}))
        ask = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "what_if", "arguments": {"market": -20}},
        }
        accept = {"Accept": "application/json, text/event-stream"}
        timed("what if, through the MCP server", lambda: web.post("/mcp", json=ask, headers=accept))

        account = {"email": f"measure-{secrets.token_hex(4)}@example.com", "password": secrets.token_urlsafe(16)}
        web.post("/api/auth/signup", json=account).raise_for_status()
        lines = [
            f"S{chr(65 + n // 676 % 26)}{chr(65 + n // 26 % 26)}{chr(65 + n % 26)},{n + 1},10" for n in range(BIG_FILE)
        ]
        file = {"filename": "big.csv", "text": "Symbol,Quantity,Price\n" + "\n".join(lines), "as_of": "2026-12-22"}
        timed(f"importing {BIG_FILE} rows", lambda: web.post("/api/book/imports", json=file), rounds=1)
        timed(f"overview of {BIG_FILE} positions", lambda: web.get("/api/book/overview"), rounds=5)


if __name__ == "__main__":
    main(sys.argv[1])
