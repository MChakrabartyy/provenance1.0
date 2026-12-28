# Container

Layer: What people see

One image holds the whole product. The [`Dockerfile`](../../Dockerfile) builds the [website](website.md), then starts a Python
server that serves it with the [API](api.md) and the [MCP server](mcp-server.md) from one address.

- [`site.py`](../../backend/unsum/site.py) serves the built files. [`config.py`](../../backend/unsum/config.py) reads the settings, which `.env.example` lists.
- Nothing that must last is inside it. That is all in [storage](storage.md).
- [`check.yml`](../../.github/workflows/check.yml) builds and starts it on every push, runs the tests and scans for secrets.

**How it fails:** unsafe settings, such as trusting a header that visitors can write, stop it from starting.
See [one container](decisions/one-container.md).
