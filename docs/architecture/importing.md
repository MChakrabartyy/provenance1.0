# Importing

Layer: Data in

Reads the CSV files brokers export and decides, line by line, what can be counted.

| File | What it does |
| --- | --- |
| [`table.py`](../../backend/unsum/importing/table.py) | Finds the header, tells positions from trades, matches columns to fields |
| [`text.py`](../../backend/unsum/importing/text.py) | Reads numbers and dates as brokers write them |
| [`symbols.py`](../../backend/unsum/importing/symbols.py) | Reads stock, cash and option symbols |
| [`rows.py`](../../backend/unsum/importing/rows.py) | Checks each row: `ok`, `held` or `ignored`. Gives each trade a key, so overlapping files count it once |

The same check runs when a file arrives and when a held row is corrected, so a correction cannot skip a rule.

**Talks to:** the [engine's](engine.md) types. [API](api.md) and [sample](sample.md) call it.

**How it fails:** a file that is not a table is refused with a reason. One with an unfamiliar heading is shown first, so the
person can say which column is which. A row that does not make sense is
[held back](decisions/hold-rows-back.md) for the person to settle.
