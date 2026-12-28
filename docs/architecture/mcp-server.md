# MCP server

Layer: Access

Lets an AI assistant read a portfolio, at `/mcp`. [`assistant.py`](../../backend/unsum/assistant.py) has eight tools: overview, positions, explain a
number, what if, sensitivities, what changed, limits, and rows held back. All of them only read.

Each tool asks the [API](api.md) from inside the same process and passes on the caller's token. Without a token it answers
about the [sample](sample.md), and says so.

**How it fails:** a bad token is refused. It never falls back to the sample, because an assistant could mistake invented
holdings for someone's own. See [tools go through the API](decisions/mcp-through-the-api.md).
