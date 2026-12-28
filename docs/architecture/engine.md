# Engine

Layer: Calculation

Turns holdings and prices into value, exposure, limits and changes. It is plain functions over plain data: nothing in it
knows about HTTP or the database, so it can be tested with nothing running.

| File | What it does |
| --- | --- |
| [`types.py`](../../backend/unsum/engine/types.py) | What goes in: holdings, trades, prices, rates |
| [`book.py`](../../backend/unsum/engine/book.py) | Values every position and works out its exposure, in dollars |
| [`positions.py`](../../backend/unsum/engine/positions.py) | Builds positions and realized profit from trades, at average cost |
| [`limits.py`](../../backend/unsum/engine/limits.py) | Compares companies, sectors and totals with limits the person set |
| [`changes.py`](../../backend/unsum/engine/changes.py) | Splits a change in exposure into what was traded and what the market did |

**Talks to:** [options math](options-math.md) for option prices and deltas, and [working](working.md) for every figure it
returns. [Scenarios](scenarios.md) are built on its book. [Portfolio](portfolio.md) feeds it.

**How it fails:** a position it cannot price stays out of the totals and is reported as a problem, never valued at zero
or guessed. The rule behind that is [hold back, do not repair](decisions/hold-rows-back.md).
