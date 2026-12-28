# Volatility from the option's own price

Layer: Decisions

**Context.** An option's delta depends on volatility, and files do not contain it.

**Choice.** [Options math](../options-math.md) solves for the volatility that the option's price in the file implies.

**Rejected.** One fixed percentage for every option, which would be wrong for nearly all of them.

**Cost.** It needs a price for the option and for the share. Without the share price the option is left out and named.
