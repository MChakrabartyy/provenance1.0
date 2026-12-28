# Guard

Layer: Access

[`guard.py`](../../backend/unsum/guard.py) runs before anything else. It counts requests per visitor per minute, caps the size of a request, and refuses
requests with no login, or a token that cannot be real, without opening a database connection.

| Kind of request | A minute, per visitor |
| --- | --- |
| Reading | 240 |
| MCP | 60 |
| Changing something | 60 |
| Login and sign-up | 30 |
| History and export | 30 |
| Files and updates | 20 |

Slower limits, such as new accounts and rows a day, are counted in [storage](storage.md).

**Protects:** the [API](api.md), the [MCP server](mcp-server.md) and [accounts](accounts.md).

**How it fails:** the counts are in memory, so they start again when the server restarts, and each copy of the server has its
own. If the host's visitor header is not set, everyone shares one limit: too strict, never too loose.
The whole picture is in [security](security.md).
