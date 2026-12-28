# Architecture

Someone with stocks and options in several brokerage accounts cannot see in one place what they are really exposed to.
Each broker shows its own total, options appear at their premium rather than as the shares they behave like, and no
screen says how a number was made. Unsum adds the files together and lets every number be taken apart.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="map-dark.svg">
  <img alt="Map of the architecture notes and the links between them" src="map-light.svg">
</picture>

A bigger dot has more links. Start with [flows](flows.md) to follow a request from start to end. To explore the notes as a
live graph, open this folder as a vault in Obsidian.

## Parts

- **What people see:** [website](website.md), [container](container.md)
- **Access:** [guard](guard.md), [API](api.md), [accounts](accounts.md), [MCP server](mcp-server.md), [security](security.md)
- **Data in:** [importing](importing.md), [portfolio](portfolio.md), [sample account](sample.md), [storage](storage.md),
  [live data](live-data.md)
- **Calculation:** [engine](engine.md), [scenarios](scenarios.md), [options math](options-math.md), [working](working.md)

## Rules

1. Every figure can show its working. One that does not add up is a bug.
2. A doubtful row is held back and named, never quietly repaired.
3. An assumption is labelled wherever it is used.
4. Money is `Decimal`. Floats stay inside the options math.
5. Too much use makes Unsum pause. It never costs money.

## Decisions

- [Figures carry their working](decisions/figures-carry-their-working.md)
- [Hold back, do not repair](decisions/hold-rows-back.md)
- [Volatility from the option's own price](decisions/implied-volatility.md)
- [Tools go through the API](decisions/mcp-through-the-api.md)
- [One container](decisions/one-container.md)
- [A recovery code, not email](decisions/no-email.md)
- [No paid services](decisions/no-paid-services.md)

## Not in this version

Placing trades, advice, forecasts, tax lots, currencies other than US dollars, and direct broker logins.

## Changing these notes

After adding or removing a link, run `uv run python scripts/architecture_map.py` in `backend`. GitHub's checks fail when a
link leads nowhere or the map is out of date.
