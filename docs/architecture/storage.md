# Storage

Layer: Data in

Accounts, imported files with every line kept as it was, prices, sectors, limits, saved scenarios, and the counts behind
the slower [limits](guard.md).

- [`tables.py`](../../backend/unsum/tables.py) describes the tables, and [`versions`](../../backend/unsum/migrations/versions) records how they got here.
- [`db.py`](../../backend/unsum/db.py) connects, runs migrations when the server starts, and gives each request one transaction.

Postgres when live, SQLite on a laptop. The tests that use a database run on both in GitHub's checks.

**How it fails:** with no `DATABASE_URL` the [sample](sample.md) still works and accounts are off. An error during a request
undoes everything that request wrote. The transaction is committed before the answer is sent, because FastAPI's default
is the other way round and would let a person be told "saved" too early.
