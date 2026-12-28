# Portfolio

Layer: Data in

Stands between stored rows and the [engine](engine.md). Two sources offer the same reads, so every page works the same way
on either: `Sample`, held in memory, and `Saved`, a person's own rows.

- [`portfolio.py`](../../backend/unsum/portfolio.py) decides which rows describe a date. For an account made of position files, the newest file up to
  that date is the whole truth. For trades, every row up to the date counts.
- [`store.py`](../../backend/unsum/store.py) holds the two sources and gathers prices, sectors and rates.
- [`__init__.py`](../../backend/unsum/reference/__init__.py) has sectors and names for widely held companies, so most portfolios need no lookup.

**Talks to:** [storage](storage.md), the [sample](sample.md), and [importing](importing.md) for the kinds of row.

**How it fails:** rows a person left out still mark which file is the newest. Without that, leaving out every row of a new
file would quietly bring the older file back.
