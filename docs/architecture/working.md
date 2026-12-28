# Working

Layer: Calculation

Every figure is a tree. A node holds a value, the operation that made it, and the nodes it was made from. The leaves are
lines in an imported file, prices, or labelled assumptions.

- [`trace.py`](../../backend/unsum/engine/trace.py) builds the nodes. `check` redoes the arithmetic of a whole tree, and the tests run it on every
  figure of the sample.
- [`working.tsx`](../../frontend/src/working.tsx) draws the tree on the [website](website.md).

**Talks to:** [options math](options-math.md), to redo an option's delta or value from its parts.

**How it fails:** a tree that does not add up is a bug, and a failing test. See
[why figures carry their working](decisions/figures-carry-their-working.md).
