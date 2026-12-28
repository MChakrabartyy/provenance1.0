# Unsum

**A portfolio calculator for people with stocks and options in several accounts. Every number opens into the sums
behind it, down to the line in the broker's file.**

## The problem

Each broker shows its own total, and shows an option at what it costs. That hides how much is really at stake. In
Unsum's sample account, six NVIDIA calls worth $7,560 move like $49,326 of NVIDIA stock. Spread a few positions like that
across four accounts and nobody's screen says so.

## What I built

- **A calculation engine** that adds up shares, funds and options across accounts. Each option counts as the shares it
  behaves like, using the volatility its own price implies.
- **Working for every figure.** The engine does not return a number. It returns the whole calculation, so any total can
  be opened, step by step, until it reaches a line in an imported file.
- **The shape of the risk.** A curve of gain or loss across market moves, beside the straight line that delta alone
  predicts, and delta, gamma, vega and theta in dollars.
- **An importer that does not guess.** It matches a broker's columns, shows how it read each line, and holds back rows
  whose numbers do not agree.
- **A website and app** for computer and phone: overview, positions, what-if scenarios, limits, what changed between two
  dates, files and settings, with a sample account that needs no sign-up.
- **An API and an MCP server.** Scripts and AI assistants can read a portfolio with a token that cannot change anything.
- **Live public data.** Interest rates come from the US Treasury and company sectors from SEC filings. Both are free.

## Decisions worth explaining

| Decision | Why |
| --- | --- |
| The assistant asks and the engine calculates | A language model can get a sum wrong and sound sure. Here it can only quote figures the engine made, and the person can open each one |
| Decimal arithmetic, with amounts sent as text | Rounding errors in money are bugs. Only the option formulas use floating point |
| Hold a doubtful row back instead of repairing it | A silent fix is a wrong total that nobody knows about |
| A bad token is refused, never answered with the sample | An assistant must not mistake invented holdings for someone's own |
| An import never fails because the Treasury is down | The rate is marked as assumed instead, and the working says so |
| Too much use makes it pause, never bill | Limits per visitor and daily totals come before any work is done, and no paid service is called |
| One container for the site, the API and the MCP server | It runs on any host that takes a container, and moving is not a rewrite |

## Outcomes

Measured on 27 December 2026 with `backend/scripts/measure.py`, on one development machine using SQLite. Memory was
measured the day before, in the container limited to 512 MB. A hosted copy will differ.

| What | Result |
| --- | --- |
| Calculations behind the sample's totals redone across 12 dates | 3,343, all correct |
| Backend tests | 171, and those that use a database also run on Postgres |
| Portfolio overview | 6 ms typical, 8 ms at the 95th percentile |
| A market crash, with every option valued again | 7 ms typical |
| The same question through the MCP server | 15 ms typical |
| Importing a 5,000-row file | about 0.2 seconds |
| Overview of 5,000 positions | about 0.5 seconds |
| Memory in use after the same run | 124 MB |
| Cost of data and software | $0 |

The rebuild also found and fixed a mistake in the first version, which showed realised profit on options 100 times too
small.

## What is not proven yet

- Files from real Fidelity and Schwab accounts. The sample follows their layouts, but its contents are invented.
- Closing prices from Tiingo with a real key. The tests use a stand-in.
- Use by other people. There are no users or results to report yet.

## Built with

Python, FastAPI, SQLAlchemy, Postgres or SQLite, the official MCP library, React, TypeScript, Vite, Docker.
