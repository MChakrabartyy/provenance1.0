"""Writes what the start page shows of the sample account into the site, so it never waits for the server.

    uv run python scripts/bake_sample.py

Every figure is the API's own answer. A test compares the file with the API, so it cannot fall behind.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from unsum.config import Settings  # noqa: E402
from unsum.main import create_app  # noqa: E402

BAKED = ROOT / "frontend/src/sample.json"
QUESTIONS = ROOT / "frontend/src/questions.json"
EXAMPLE = "NVDA Mar 19 2027 180 call"
ASSISTANT = {"Accept": "application/json, text/event-stream"}


def made() -> dict[str, Any]:
    with TestClient(create_app(Settings(None, None, False, None)), base_url="http://localhost") as api:

        def read(path: str) -> Any:
            return api.get(f"/api/sample{path}").raise_for_status().json()

        def move(market: str) -> dict[str, Any]:
            return api.post("/api/sample/scenario", json={"market": market}).raise_for_status().json()

        def ask(question: dict[str, Any]) -> Any:
            call = {"name": question["tool"], "arguments": question["with"]}
            sent = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": call}
            answer = api.post("/mcp", json=sent, headers=ASSISTANT).raise_for_status().json()
            found = json.loads(answer["result"]["content"][0]["text"])["answer"]
            # The first child is all the page reads of a working.
            return {**found, "children": found["children"][:1]} if question["tool"] == "explain_number" else found

        example = next(p["id"] for p in read("/positions") if p["symbol"] == EXAMPLE)
        curve = move("0")["curve"]
        return {
            "overview": read("/overview"),
            "history": read("/history"),
            "example": read(f"/positions/{example}"),
            "held": next(row for row in read("/held") if row["rule"] == "value_mismatch"),
            "curve": curve,
            "moves": {point["move"]: {n["name"]: n["result"] for n in move(point["move"])["names"]} for point in curve},
            "answers": [ask(question) for question in json.loads(QUESTIONS.read_text())],
        }


if __name__ == "__main__":
    BAKED.write_text(json.dumps(made(), indent=1, ensure_ascii=False) + "\n")
    print(f"{BAKED.relative_to(ROOT)}: {BAKED.stat().st_size // 1024} KB")
