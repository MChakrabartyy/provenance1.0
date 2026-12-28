# Tools go through the API

Layer: Decisions

**Context.** Assistants need the same answers as the website, with the same limits on who sees what.

**Choice.** Each tool of the [MCP server](../mcp-server.md) calls the [API](../api.md) inside the process with the caller's token.

**Rejected.** Letting tools read the database directly. Access rules would then live, and need testing, in two places.

**Cost.** A little time for each call. Assistants that only support OAuth sign-in cannot open a private portfolio yet.
