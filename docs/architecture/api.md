# API

Layer: Access

HTTP routes under `/api`, and the only way to the data. The website and the [MCP server](mcp-server.md) both use it.

| File | Routes |
| --- | --- |
| [`reading.py`](../../backend/unsum/api/reading.py) | Everything that can be read. Mounted twice: `/api/sample` and `/api/book` |
| [`writing.py`](../../backend/unsum/api/writing.py) | Imports, corrections, prices, limits, saved scenarios, export |
| [`show.py`](../../backend/unsum/api/show.py) | How figures and their working are written as JSON. Amounts are text, so no digit is lost |
| [`main.py`](../../backend/unsum/main.py) | Puts the parts together, and refuses changes sent from other sites |

**Talks to:** [accounts](accounts.md) to know who is asking, [portfolio](portfolio.md) and the [engine](engine.md) for answers,
[scenarios](scenarios.md) for what-if, [importing](importing.md) for files, and [live data](live-data.md) for updates.

**How it fails:** a refusal is a short sentence that says what to do. Another person's import or row answers "not found",
the same as one that does not exist.
