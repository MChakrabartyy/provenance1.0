# Hold back, do not repair

Layer: Decisions

**Context.** Broker files have odd rows: a price of zero, a value that disagrees with quantity times price, a symbol nobody knows.

**Choice.** [Importing](../importing.md) keeps a doubtful row out of every total, says why, and waits for the person.

**Rejected.** Fixing it silently, or trusting one of the two numbers. Either gives a wrong total that nobody knows about.

**Cost.** Someone has to look at those rows before the totals are complete.
