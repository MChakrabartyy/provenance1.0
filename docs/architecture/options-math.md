# Options math

Layer: Calculation

Black-Scholes value and delta, and the volatility implied by an option's own price. It lives in one file,
[`black_scholes.py`](../../backend/unsum/engine/black_scholes.py), because it is the only place that uses floating point. Results are rounded to a fixed number
of places before they leave, and everything after that is `Decimal`.

**What it assumes:** European exercise and no dividends. US stock options can be exercised early, so deltas of deep
in-the-money puts, and of calls near a dividend, are approximate.

**How it fails:** when a price implies no volatility, the default is used and labelled as an assumption in the
[working](working.md). See [volatility from the option's own price](decisions/implied-volatility.md).
