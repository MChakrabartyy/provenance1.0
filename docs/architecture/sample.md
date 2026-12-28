# Sample account

Layer: Data in

Twelve month ends of invented holdings in four accounts, plus one trading history. [`__init__.py`](../../backend/unsum/sample/__init__.py) reads them
through the same [importing](importing.md) code as anyone's files and hands them to [portfolio](portfolio.md), in memory.

It needs no login and no database, so visitors and assistants always have something real to work on, and nobody can change
it. [`make_sample.py`](../../backend/scripts/make_sample.py) writes the files. The website says that it is invented.
