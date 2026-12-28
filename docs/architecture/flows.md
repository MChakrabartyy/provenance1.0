# Flows

Layer: What people see

The three requests that matter most.

## A file is imported

[Guard](guard.md), [API](api.md), [importing](importing.md), [storage](storage.md) and [live data](live-data.md) take part.

```mermaid
sequenceDiagram
    actor Person
    participant Guard
    participant API
    participant Importing
    participant Storage
    participant Treasury
    Person->>Guard: POST /api/book/imports
    Guard->>API: within the limits
    API->>Importing: read the file, check every row
    Importing-->>API: ok, held or ignored, each with a reason
    API->>Storage: is there room? is this file new?
    API->>Storage: save every line, mark trades already known
    API->>Treasury: rates for that date, if not saved yet
    Note over API,Treasury: if this fails, the import still succeeds
    API-->>Person: how many rows count, and how many need a look
```

## A number is opened

[Website](website.md), [API](api.md), [portfolio](portfolio.md), [engine](engine.md) and [working](working.md) take part.

```mermaid
sequenceDiagram
    actor Person
    participant Website
    participant API
    participant Portfolio
    participant Engine
    Person->>Website: click a total
    Website->>API: GET /working
    API->>Portfolio: rows in effect on that date
    Portfolio->>Engine: holdings, prices, rates
    Engine-->>API: the figure as a tree
    API-->>Website: the next levels of the tree
    Person->>Website: keep opening
    Website-->>Person: the line in the broker's file
```

## An assistant asks

[MCP server](mcp-server.md), [guard](guard.md), [API](api.md) and [accounts](accounts.md) take part.

```mermaid
sequenceDiagram
    participant Assistant
    participant Guard
    participant MCP as MCP server
    participant API
    Assistant->>Guard: tool call to /mcp, with or without a token
    Guard->>MCP: within the limits
    MCP->>API: the same question, inside the process, with the token
    alt no token
        API-->>MCP: the sample account
    else a good token
        API-->>MCP: that person's portfolio, read only
    else a bad token
        API-->>MCP: refused
    end
    MCP-->>Assistant: the answer, and whose account it is
```
