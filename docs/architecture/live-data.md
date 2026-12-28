# Live data

Layer: Data in

Optional facts from outside, all free.

| File | Source | Key |
| --- | --- | --- |
| [`treasury.py`](../../backend/unsum/sources/treasury.py) | Interest rates, US Treasury | none |
| [`sec.py`](../../backend/unsum/sources/sec.py) | A company's industry, SEC filings | none, but the SEC asks who is calling |
| [`tiingo.py`](../../backend/unsum/sources/tiingo.py) | End-of-day prices, Tiingo | each person's own |

[`refresh.py`](../../backend/unsum/sources/refresh.py) runs them and saves what they return in [storage](storage.md). A person's Tiingo key is encrypted
with `UNSUM_SECRET`, and is never sent back to the browser. See [no paid services](decisions/no-paid-services.md).

**How it fails:** each source can fail alone and says so. An import never fails because the Treasury is down: the rate is
marked as assumed.
