"""Optional live data. Each source can fail without affecting the others, and says so when it does."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import httpx
from sqlalchemy import Connection, delete, insert, select
from sqlalchemy.exc import SQLAlchemyError

from unsum import security, store
from unsum import tables as t
from unsum.config import Settings
from unsum.engine.types import UNCLASSIFIED
from unsum.importing.rows import OK
from unsum.sources import sec, tiingo, treasury

MAX_SYMBOLS = 40


class SourceError(Exception):
    """A source could not be used. The message is shown to the person."""


def run(
    conn: Connection, user: Any, settings: Settings, http: httpx.Client, treasury_feed: treasury.Feed
) -> dict[str, Any]:
    steps: dict[str, Callable[[], str]] = {
        "rates": lambda: _rates(conn, treasury_feed),
        "sectors": lambda: _sectors(conn, user, settings, http),
        "prices": lambda: _prices(conn, user, settings, http),
    }
    report = {}
    for name, step in steps.items():
        try:
            report[name] = {"ok": True, "detail": step()}
        except SourceError as error:
            report[name] = {"ok": False, "detail": str(error)}
        except (httpx.HTTPError, ValueError, KeyError):
            report[name] = {"ok": False, "detail": "The source did not answer as expected. Nothing was changed"}
    return report


def rates_for(conn: Connection, feed: treasury.Feed, day: date) -> None:
    """Fetches the Treasury rates a newly imported date needs. An import never fails because this did."""
    try:
        with conn.begin_nested():
            _save_rates(conn, feed, day)
    except (httpx.HTTPError, SQLAlchemyError, ValueError):
        return


def _rates(conn: Connection, feed: treasury.Feed) -> str:
    on = _save_rates(conn, feed, date.today())
    if on is None:
        raise SourceError("The Treasury has not published a rate in the last ten days")
    return f"Treasury rates for {on:%b} {on.day}"


def _save_rates(conn: Connection, feed: treasury.Feed, day: date) -> date | None:
    found = feed.on_or_before(day, store.RATES_LAST)
    if found is None:
        return None
    on, curve = found
    conn.execute(delete(t.rates).where(t.rates.c.on == on))
    conn.execute(insert(t.rates), [{"on": on, "tenor": tenor, "value": str(v)} for tenor, v in curve.items()])
    return on


def _sectors(conn: Connection, user: Any, settings: Settings, http: httpx.Client) -> str:
    book = store.valued(store.Saved(conn, user))
    missing = sorted({p.name for p in book.exposed if p.sector == UNCLASSIFIED}) if book else []
    if not missing:
        return "Every company has a sector"
    if not settings.sec_user_agent:
        raise SourceError("SEC lookups are not set up here. Choose sectors yourself")
    found = sec.sectors(http, settings.sec_user_agent, missing[:MAX_SYMBOLS])
    for symbol, (sector, detail) in found.items():
        conn.execute(delete(t.looked_up_sectors).where(t.looked_up_sectors.c.symbol == symbol))
        conn.execute(insert(t.looked_up_sectors).values(symbol=symbol, sector=sector, detail=detail[:200]))
    return f"Found {len(found)} of {len(missing)} from SEC filings"


def _prices(conn: Connection, user: Any, settings: Settings, http: httpx.Client) -> str:
    key = security.unseal(settings.secret, user.tiingo_key) if settings.secret and user.tiingo_key else None
    if key is None:
        raise SourceError("Add a free Tiingo key in settings to fetch prices")
    saved = store.Saved(conn, user)
    rows = [r for r in saved.rows() if r.status == OK and r.data["kind"] != "cash"]
    wanted = sorted({r.data.get("underlying") or r.data["symbol"] for r in rows})
    recent = date.today() - timedelta(days=1)
    fresh = select(t.prices.c.symbol).where(
        t.prices.c.user_id == user.id, t.prices.c.source == "tiingo", t.prices.c.as_of >= recent
    )
    already = set(conn.scalars(fresh))
    todo = [s for s in wanted if s not in already][:MAX_SYMBOLS]
    count = 0
    for symbol in todo:
        try:
            price = tiingo.latest(http, key, symbol)
        except tiingo.BadKey as error:
            raise SourceError("Tiingo did not accept your key. Check it in settings") from error
        except tiingo.LimitReached as error:
            if count == 0:
                raise SourceError("You have reached Tiingo's free limit. Try again in an hour") from error
            break
        if price is not None:
            saved.set_price(symbol, price[0], price[1], "tiingo")
            count += 1
    left = len(wanted) - len(already & set(wanted)) - count
    return f"Updated {count} prices" + (f". {left} are still to do" if left > 0 else "")
