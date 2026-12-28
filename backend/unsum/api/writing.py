"""Everything a person can change: imports, held rows, prices, sectors, limits and scenarios."""

from __future__ import annotations

import hashlib
from collections import Counter
from datetime import UTC, date, timedelta
from decimal import Decimal
from itertools import count
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import Connection, Table, delete, func, insert, select, update

from unsum import db, guard, security, store
from unsum import tables as t
from unsum.api import show
from unsum.api.accounts import signed_in
from unsum.api.reading import Shock
from unsum.importing import rows, symbols, table
from unsum.reference import SECTORS, known_sectors
from unsum.sources import refresh

MAX_ROWS_KEPT = 50_000
MAX_SCENARIOS = 30
MAX_PRICES = 5_000
MAX_SECTORS = 5_000
# For everyone together, so that Unsum stops taking files before a free database is full.
MAX_ROWS_IN_ALL = 400_000
# The last part of that is kept for accounts older than a week, so a crowd of new ones cannot lock the others out.
ROWS_FOR_NEW_ACCOUNTS = 300_000
NEW_FOR = timedelta(days=7)
# Making more accounts does not get one place more room: rows are counted by address too, in blocks.
BLOCK = 250
BLOCKS_A_DAY_FROM_ONE_PLACE = 120
IMPORTS_AN_HOUR = 40
REFRESHES_AN_HOUR = 10
REFRESHES_A_DAY_IN_ALL = 300

router = APIRouter()
Conn = db.Conn
User = Annotated[Any, Depends(signed_in)]
Percent = Annotated[Decimal, Field(gt=0, le=1000, max_digits=8, decimal_places=2)]
Kind = Literal["positions", "trades"]


class File(BaseModel):
    filename: Annotated[str, Field(min_length=1, max_length=200)]
    text: Annotated[str, Field(min_length=1, max_length=table.MAX_BYTES)]
    kind: Kind | None = None
    mapping: dict[str, Annotated[int, Field(ge=0, le=500)]] | None = None
    as_of: date | None = None
    account: Annotated[str, Field(max_length=80)] = ""


class Fix(BaseModel):
    fields: dict[str, Annotated[str, Field(max_length=200)]] = Field(default_factory=dict, max_length=12)
    accept_value: bool = False


class NewPrice(BaseModel):
    symbol: Annotated[str, Field(min_length=1, max_length=60)]
    price: Annotated[Decimal, Field(gt=0, lt=10_000_000, max_digits=16, decimal_places=6)]
    as_of: date | None = None


class NewSector(BaseModel):
    sector: Annotated[str, Field(min_length=1, max_length=60)]


class NewLimit(BaseModel):
    measure: Literal["company", "sector", "gross", "net"]
    percent: Percent


class NewScenario(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=80)]
    shock: Shock


class Preferences(BaseModel):
    default_volatility: Annotated[Decimal, Field(gt=0, le=5, max_digits=6, decimal_places=4)] | None = None
    default_rate: Annotated[Decimal, Field(ge=0, le=1, max_digits=6, decimal_places=4)] | None = None
    tiingo_key: Annotated[str, Field(max_length=100)] | None = None


# ---- importing a file ----


def _read(body: File) -> tuple[table.Table, str, dict[str, int], date, list[rows.Row]]:
    """The file as Unsum understands it. Preview and import share this, so they cannot disagree."""
    try:
        found = table.read(body.text)
    except table.NotATable as error:
        raise HTTPException(422, str(error)) from error
    kind = body.kind or found.kind
    mapping = body.mapping if body.mapping is not None else found.mapping
    mapping = {f: c for f, c in mapping.items() if f in table.FIELDS[kind] and c < len(found.headers)}
    as_of = body.as_of or found.dated or date.today()
    if not date(1990, 1, 1) <= as_of <= date.today() + timedelta(days=1):
        raise HTTPException(422, "The file's date must be between 1990 and today")
    account = " ".join(body.account.split()) or "Main account"
    checked = [] if _missing(kind, mapping) else rows.check_table(found, kind, mapping, account, as_of)
    return found, kind, mapping, as_of, checked


def _missing(kind: str, mapping: dict[str, int]) -> list[str]:
    return [f for f in table.REQUIRED[kind] if f not in mapping]


@router.post("/imports/preview", summary="What Unsum would make of a file, without saving it")
def preview(body: File, user: User) -> dict[str, Any]:
    found, kind, mapping, as_of, checked = _read(body)
    return {
        "kind": kind,
        "headers": found.headers,
        "header_line": found.header_line,
        "mapping": mapping,
        "guessed": found.mapping,
        "missing": _missing(kind, mapping),
        "fields": table.FIELDS,
        "required": table.REQUIRED,
        "as_of": as_of,
        "as_of_found": found.dated is not None,
        "counts": Counter(r.checked.status for r in checked),
        "accounts": sorted({r.checked.account for r in checked if r.checked.status != rows.IGNORED}),
        "rows": [
            {
                "line": r.line,
                "text": r.text,
                "status": r.checked.status,
                "reason": r.checked.reason,
                "account": r.checked.account,
                "read_as": r.checked.data,
            }
            for r in checked[:200]
        ],
    }


@router.post("/imports", status_code=201, summary="Import a file")
def add_import(body: File, request: Request, user: User, conn: Conn) -> dict[str, Any]:
    _, kind, mapping, as_of, checked = _read(body)
    if missing := _missing(kind, mapping):
        raise HTTPException(422, f"Choose a column for: {', '.join(missing)}")
    useful = [r for r in checked if r.checked.status != rows.IGNORED]
    if not useful:
        raise HTTPException(422, "There are no holdings or trades in this file")
    mine = t.rows.c.user_id == user.id
    if (conn.scalar(select(func.count()).select_from(t.rows).where(mine)) or 0) + len(checked) > MAX_ROWS_KEPT:
        raise HTTPException(409, "Your account is full. Undo some older imports first")
    if (conn.scalar(select(func.count()).select_from(t.rows)) or 0) + len(checked) > _room_for(user):
        raise HTTPException(503, "Unsum has no room for new files right now. What you already imported is safe")
    if not security.within(conn, (f"import:{user.id}", IMPORTS_AN_HOUR, security.HOUR)):
        raise HTTPException(429, f"You can import {IMPORTS_AN_HOUR} files an hour. Try again later")
    place = f"rows:{guard.visitor(request.scope, request.app.state.settings.visitor_header)}"
    blocks = -(-len(checked) // BLOCK)
    if not security.within(conn, (place, BLOCKS_A_DAY_FROM_ONE_PLACE, security.DAY), uses=blocks):
        raise HTTPException(429, "That is as many rows as one place can import in a day. Try again tomorrow")

    owner = "" if all(r.fields.get("account") for r in useful) else useful[0].checked.account
    content = hashlib.sha256(f"{kind}|{owner}|{as_of}|{body.text}".encode()).hexdigest()
    same = (t.imports.c.user_id == user.id) & (t.imports.c.content_hash == content)
    if conn.scalar(select(t.imports.c.id).where(same)) is not None:
        raise HTTPException(409, "You have already imported this file")
    _check_kinds(conn, user.id, kind, {r.checked.account for r in useful})

    import_id = conn.execute(
        insert(t.imports).values(
            user_id=user.id,
            filename=body.filename,
            kind=kind,
            as_of=as_of,
            content_hash=content,
            created_at=security.now(),
        )
    ).inserted_primary_key[0]
    known = _known_trades(conn, user.id) if kind == table.TRADES else {}
    stored = []
    for r in checked:
        status, reason = r.checked.status, r.checked.reason
        if r.trade_key in known:
            status, reason = rows.DUPLICATE, f"Already imported from {known[r.trade_key]}"
        stored.append(
            {
                "import_id": import_id,
                "user_id": user.id,
                "account": r.checked.account[:80],
                "line": r.line,
                "text": r.text[:2000],
                "fields": r.fields,
                "data": r.checked.data,
                "status": status,
                "rule": r.checked.rule,
                "reason": reason,
                "trade_key": r.trade_key,
                "edited": False,
            }
        )
    conn.execute(insert(t.rows), stored)
    refresh.rates_for(conn, request.app.state.treasury, as_of)
    return {"id": import_id, "as_of": as_of, "counts": Counter(r["status"] for r in stored)}


def _room_for(user: Any) -> int:
    joined = user.created_at if user.created_at.tzinfo else user.created_at.replace(tzinfo=UTC)
    return MAX_ROWS_IN_ALL if security.now() - joined > NEW_FOR else ROWS_FOR_NEW_ACCOUNTS


def _check_kinds(conn: Connection, user_id: int, kind: str, accounts: set[str]) -> None:
    """An account is described by positions or by trades. Mixing them would count holdings twice."""
    query = (
        select(t.rows.c.account)
        .join(t.imports, t.imports.c.id == t.rows.c.import_id)
        .where(t.rows.c.user_id == user_id, t.rows.c.account.in_(accounts), t.imports.c.kind != kind)
        .where(t.rows.c.status.in_((rows.OK, rows.HELD, rows.DISMISSED)))
        .limit(1)
    )
    clash = conn.scalar(query)
    if clash is not None:
        other = table.POSITIONS if kind == table.TRADES else table.TRADES
        text = f"“{clash}” is already built from {other} files. Adding {kind} would count it twice"
        raise HTTPException(409, f"{text}. Choose another account name")


def _known_trades(conn: Connection, user_id: int) -> dict[str, str]:
    query = (
        select(t.rows.c.trade_key, t.imports.c.filename)
        .join(t.imports, t.imports.c.id == t.rows.c.import_id)
        .where(t.rows.c.user_id == user_id, t.rows.c.trade_key.is_not(None), t.rows.c.status != rows.DUPLICATE)
    )
    return {r.trade_key: r.filename for r in conn.execute(query)}


@router.delete("/imports/{import_id}", status_code=204, summary="Undo an import")
def undo_import(import_id: int, user: User, conn: Conn) -> Response:
    mine = (t.imports.c.id == import_id) & (t.imports.c.user_id == user.id)
    if conn.scalar(select(t.imports.c.id).where(mine)) is None:
        raise HTTPException(404, "There is no such import")
    keys = select(t.rows.c.trade_key).where(t.rows.c.import_id == import_id, t.rows.c.trade_key.is_not(None))
    lost = set(conn.scalars(keys.where(t.rows.c.status != rows.DUPLICATE)))
    conn.execute(delete(t.imports).where(mine))
    _revive(conn, user.id, lost)
    return Response(status_code=204)


def _revive(conn: Connection, user_id: int, keys: set[str]) -> None:
    """If a later file held copies of the trades just removed, those copies now count."""
    query = (
        select(t.rows, t.imports.c.kind, t.imports.c.as_of)
        .join(t.imports, t.imports.c.id == t.rows.c.import_id)
        .where(t.rows.c.user_id == user_id, t.rows.c.status == rows.DUPLICATE)
        .order_by(t.rows.c.id)
    )
    for r in conn.execute(query).all():
        if r.trade_key in keys:
            keys.discard(r.trade_key)
            _save(conn, r.id, rows.check(r.fields, r.kind, r.account, r.as_of))


# ---- rows that were held back ----


def _row(conn: Connection, user_id: int, row_id: int) -> Any:
    query = select(t.rows, t.imports.c.kind, t.imports.c.as_of).join(t.imports, t.imports.c.id == t.rows.c.import_id)
    found = conn.execute(query.where(t.rows.c.id == row_id, t.rows.c.user_id == user_id)).first()
    if found is None:
        raise HTTPException(404, "There is no such row")
    return found


def _save(conn: Connection, row_id: int, checked: rows.Checked, **extra: Any) -> None:
    conn.execute(
        update(t.rows)
        .where(t.rows.c.id == row_id)
        .values(status=checked.status, data=checked.data, rule=checked.rule, reason=checked.reason, **extra)
    )


@router.patch("/rows/{row_id}", summary="Correct a held row. It goes through the same checks again")
def fix_row(row_id: int, body: Fix, user: User, conn: Conn) -> dict[str, str | None]:
    row = _row(conn, user.id, row_id)
    if row.status not in (rows.HELD, rows.DISMISSED):
        raise HTTPException(409, "Only a row that was held back can be corrected")
    allowed = set(table.FIELDS[row.kind]) - {"account"}
    if unknown := set(body.fields) - allowed:
        raise HTTPException(422, f"These cannot be changed: {', '.join(sorted(unknown))}")
    fields = row.fields | body.fields
    checked = rows.check(fields, row.kind, row.account, row.as_of, body.accept_value)
    if checked.status != rows.OK:
        raise HTTPException(422, checked.reason or "This row still cannot be read")
    checked.account = row.account
    key = _follow_the_correction(conn, user.id, row, fields, checked) if row.kind == table.TRADES else None
    _save(conn, row_id, checked, fields=fields, edited=True, trade_key=key)
    return {"status": checked.status, "reason": checked.reason}


def _follow_the_correction(
    conn: Connection, user_id: int, row: Any, fields: dict[str, str], checked: rows.Checked
) -> str:
    """A corrected trade may now be one that another file has. Returns its new key, and marks it if so."""
    mine = t.rows.c.user_id == user_id
    # Copies of the uncorrected row in other files stay tied to this one, so undoing this file brings one back.
    copies = mine & (t.rows.c.trade_key == row.trade_key) & (t.rows.c.status == rows.DUPLICATE)
    files = {row.import_id, *conn.scalars(select(t.rows.c.import_id).where(copies))}
    others = select(t.rows.c.trade_key).where(mine, t.rows.c.import_id.in_(files), t.rows.c.id != row.id)
    taken = set(conn.scalars(others.where(t.rows.c.trade_key != row.trade_key)))
    key = next(k for n in count(1) if (k := rows.trade_key(row.account, fields, n)) not in taken)
    if key != row.trade_key:
        conn.execute(update(t.rows).where(copies).values(trade_key=key))
    counted = (
        select(t.imports.c.filename)
        .join(t.rows, t.rows.c.import_id == t.imports.c.id)
        .where(mine, t.rows.c.trade_key == key, t.rows.c.status == rows.OK, t.rows.c.id != row.id)
    )
    if other := conn.scalar(counted.limit(1)):
        checked.status, checked.reason = rows.DUPLICATE, f"Already imported from {other}"
    return key


@router.post("/rows/{row_id}/dismiss", status_code=204, summary="Leave a held row out for good")
def dismiss_row(row_id: int, user: User, conn: Conn) -> Response:
    if _row(conn, user.id, row_id).status != rows.HELD:
        raise HTTPException(409, "Only a row that was held back can be dismissed")
    conn.execute(update(t.rows).where(t.rows.c.id == row_id).values(status=rows.DISMISSED))
    return Response(status_code=204)


@router.post("/rows/{row_id}/restore", status_code=204, summary="Bring a dismissed row back for review")
def restore_row(row_id: int, user: User, conn: Conn) -> Response:
    row = _row(conn, user.id, row_id)
    if row.status != rows.DISMISSED:
        raise HTTPException(409, "This row was not dismissed")
    _save(conn, row_id, rows.check(row.fields, row.kind, row.account, row.as_of))
    return Response(status_code=204)


# ---- prices and sectors ----


@router.put("/prices", status_code=204, summary="Enter a price yourself")
def set_price(body: NewPrice, user: User, conn: Conn) -> Response:
    saved = store.Saved(conn, user)
    dates = saved.dates()
    if not dates:
        raise HTTPException(409, "Import a file first")
    try:
        instrument = symbols.parse(body.symbol, share=True)  # cash has no price to enter
    except symbols.UnknownSymbol as error:
        raise HTTPException(422, str(error)) from error
    on = body.as_of or dates[-1]
    if on > date.today() + timedelta(days=1):
        raise HTTPException(422, "A price cannot be dated in the future")
    _room(conn, t.prices, user.id, MAX_PRICES)
    saved.set_price(instrument.symbol, on, body.price, "manual")
    return Response(status_code=204)


def _room(conn: Connection, kept: Table, user_id: int, most: int) -> None:
    if (conn.scalar(select(func.count()).select_from(kept).where(kept.c.user_id == user_id)) or 0) >= most:
        raise HTTPException(409, f"You can keep {most:,} of these, and you have reached that")


@router.get("/sectors", summary="Sectors to choose from, and the ones you chose")
def sectors(user: User, conn: Conn) -> dict[str, Any]:
    mine = conn.execute(select(t.sectors).where(t.sectors.c.user_id == user.id))
    return {"choices": SECTORS, "chosen": {r.symbol: r.sector for r in mine}, "known": len(known_sectors())}


@router.put("/sectors/{symbol}", status_code=204, summary="Put a company in a sector")
def set_sector(symbol: str, body: NewSector, user: User, conn: Conn) -> Response:
    if len(symbol) > 20:
        raise HTTPException(422, "That symbol is too long")
    _room(conn, t.sectors, user.id, MAX_SECTORS)
    store.Saved(conn, user).set_sector(symbol.upper(), body.sector.strip())
    return Response(status_code=204)


@router.post("/refresh", summary="Fetch Treasury rates, missing sectors and, with a Tiingo key, latest prices")
def refresh_data(request: Request, user: User, conn: Conn) -> dict[str, Any]:
    mine = (f"refresh:{user.id}", REFRESHES_AN_HOUR, security.HOUR)
    if not security.within(conn, mine, ("refresh", REFRESHES_A_DAY_IN_ALL, security.DAY)):
        raise HTTPException(429, "Prices and sectors were updated many times already. Try again in an hour")
    state = request.app.state
    return refresh.run(conn, user, state.settings, state.http, state.treasury)


# ---- limits, scenarios, preferences ----


@router.put("/limits", status_code=204, summary="Set a limit")
def set_limit(body: NewLimit, user: User, conn: Conn) -> Response:
    mine = (t.limits.c.user_id == user.id) & (t.limits.c.measure == body.measure)
    conn.execute(delete(t.limits).where(mine))
    conn.execute(insert(t.limits).values(user_id=user.id, measure=body.measure, percent=show.amount(body.percent)))
    return Response(status_code=204)


@router.delete("/limits/{measure}", status_code=204, summary="Remove a limit")
def remove_limit(measure: str, user: User, conn: Conn) -> Response:
    conn.execute(delete(t.limits).where(t.limits.c.user_id == user.id, t.limits.c.measure == measure))
    return Response(status_code=204)


@router.get("/scenarios", summary="Scenarios you saved")
def saved_scenarios(user: User, conn: Conn) -> list[dict[str, Any]]:
    found = conn.execute(select(t.scenarios).where(t.scenarios.c.user_id == user.id).order_by(t.scenarios.c.id))
    return [{"id": r.id, "name": r.name, "shock": r.spec} for r in found]


@router.post("/scenarios", status_code=201, summary="Save a scenario")
def save_scenario(body: NewScenario, user: User, conn: Conn) -> dict[str, Any]:
    mine = t.scenarios.c.user_id == user.id
    if (conn.scalar(select(func.count()).select_from(t.scenarios).where(mine)) or 0) >= MAX_SCENARIOS:
        raise HTTPException(409, f"You can save {MAX_SCENARIOS} scenarios. Delete one first")
    spec = body.shock.model_dump(mode="json")
    made = conn.execute(insert(t.scenarios).values(user_id=user.id, name=body.name.strip(), spec=spec))
    return {"id": made.inserted_primary_key[0], "name": body.name.strip(), "shock": spec}


@router.delete("/scenarios/{scenario_id}", status_code=204, summary="Delete a saved scenario")
def delete_scenario(scenario_id: int, user: User, conn: Conn) -> Response:
    conn.execute(delete(t.scenarios).where(t.scenarios.c.id == scenario_id, t.scenarios.c.user_id == user.id))
    return Response(status_code=204)


@router.patch("/preferences", status_code=204, summary="Change assumptions or your Tiingo key")
def set_preferences(body: Preferences, request: Request, user: User, conn: Conn) -> Response:
    values: dict[str, Any] = {}
    if body.default_volatility is not None:
        values["default_volatility"] = show.amount(body.default_volatility)
    if body.default_rate is not None:
        values["default_rate"] = show.amount(body.default_rate)
    if body.tiingo_key is not None:
        key = body.tiingo_key.strip()
        secret = request.app.state.settings.secret
        if key and not secret:
            raise HTTPException(503, "Keys cannot be stored safely here yet, so this was not saved")
        values["tiingo_key"] = security.seal(secret, key) if key else None
    if values:
        conn.execute(update(t.users).where(t.users.c.id == user.id).values(**values))
    return Response(status_code=204)


@router.get("/export", summary="Everything Unsum holds about you, as JSON")
def export(user: User, conn: Conn) -> dict[str, Any]:
    def every(name: str, *leave_out: str) -> list[dict[str, Any]]:
        source = t.metadata.tables[name]
        columns = [c for c in source.c if c.name not in ("user_id", *leave_out)]
        return [dict(r._mapping) for r in conn.execute(select(*columns).where(source.c.user_id == user.id))]

    return {
        "email": user.email,
        "created_at": user.created_at,
        "imports": every("imports", "content_hash"),
        "rows": every("rows", "trade_key"),
        "prices": every("prices"),
        "sectors": every("sectors"),
        "limits": every("limits"),
        "scenarios": every("scenarios"),
    }
