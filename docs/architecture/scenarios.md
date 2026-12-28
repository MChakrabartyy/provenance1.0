# Scenarios

Layer: Calculation

What the portfolio would gain or lose if prices and volatility moved. [`scenarios.py`](../../backend/unsum/engine/scenarios.py) makes three things:

- one scenario, with the gain or loss of every position;
- the curve across market moves, beside the straight line that delta alone would draw;
- delta, gamma, vega and theta in dollars, by moving one input a little and valuing the book again.

Options are valued again at the new share price through [options math](options-math.md), so large moves show their real
shape. Every result is a tree of [working](working.md), and the starting point is the [engine's](engine.md) book.

**What it leaves out:** time does not pass in a scenario, and one volatility change applies to every option.
