"""Checking each row before it can count towards a total.

A row ends up in one of three states:
  ok       it is used
  held     something is wrong; it stays out of every total until the person fixes or dismisses it
  ignored  it is not a holding or a trade, such as a subtotal, a dividend or a disclaimer

`check` is used on import and again when a held row is edited, so a fix goes through the same rules.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from unsum.engine.types import Instrument
from unsum.importing import symbols
from unsum.importing.table import POSITIONS, TRADES, Table, fields_of
from unsum.importing.text import Unreadable, clock, day, is_blank, number

OK, HELD, IGNORED = "ok", "held", "ignored"
# What a stored row can become later: left out by the person, or found to be a trade another file already has.
DISMISSED, DUPLICATE = "dismissed", "duplicate"

VALUE_TOLERANCE = Decimal("0.01")  # 1% of the stated value, and at least a dollar
_NOT_HOLDINGS = ("total", "pending activity", "account total", "positions total", "subtotal", "grand total")

# What a broker calls an activity. Descriptions can carry the company's name ("YOU BOUGHT PINTEREST"), so
# words are matched whole and the first one in the text decides.
_VERBS = {
    "buy": r"buy|bought|purchased?|cover|b|bot|bto|btc",
    "sell": r"sell|sold|short|s|sld|sto|stc",
    "unclear": r"expired?|expiration|assigned|assignment|exercised?|split|merger|spinoff",
    "moved": r"transfer(?:red)?|journal(?:ed)?|acat|received|delivered",
    "cash": r"dividend|interest|deposit|withdrawal|fee|tax|wire|ach|contribution|adjustment|distribution",
}
_VERB = re.compile("|".join(f"(?P<{name}>\\b(?:{words})\\b)" for name, words in _VERBS.items()))


def verb(action: str) -> str | None:
    text = action.lower()
    if "reinvest" in text:
        return "buy"
    match = _VERB.search(text)
    return match.lastgroup if match else None


@dataclass
class Checked:
    status: str
    account: str
    data: dict[str, Any] = field(default_factory=dict)
    rule: str | None = None
    reason: str | None = None


@dataclass
class Row:
    line: int
    text: str
    fields: dict[str, str]
    checked: Checked
    trade_key: str | None = None


class Problem(ValueError):
    def __init__(self, rule: str, reason: str) -> None:
        super().__init__(reason)
        self.rule = rule
        self.reason = reason


def check_table(table: Table, kind: str, mapping: dict[str, int], account: str, as_of: date) -> list[Row]:
    rows: list[Row] = []
    seen: Counter[str] = Counter()
    for line in table.rows:
        fields = fields_of(table, line, mapping, kind)
        row = Row(line.number, line.text, fields, check(fields, kind, account, as_of))
        if kind == TRADES and row.checked.status != IGNORED:
            identity = _identity(row.checked.account, fields)
            seen[identity] += 1
            row.trade_key = _key(identity, seen[identity])
        rows.append(row)
    return rows


def trade_key(account: str, fields: dict[str, str], nth: int) -> str:
    """The same for the nth copy of a trade in every file that has it."""
    return _key(_identity(account, fields), nth)


def _key(identity: str, nth: int) -> str:
    return hashlib.sha256(f"{identity}|{nth}".encode()).hexdigest()[:32]


def _identity(account: str, fields: dict[str, str]) -> str:
    """What makes a trade the same trade in two overlapping files, however each one writes its dates and numbers.
    Two identical fills are told apart by counting them within the file."""
    if not is_blank(fields.get("trade_id")):
        return f"{account[:80]}|id|{fields['trade_id'].strip()}"
    side = verb(fields.get("action", ""))
    parts = [
        _alike(fields, "date", lambda text: f"{day(text)} {clock(text) or ''}".strip()),
        side if side in ("buy", "sell") else _alike(fields, "action", str.upper),
        _alike(fields, "symbol", lambda text: symbols.parse(text).symbol),
        # The action says which way it went, so a minus sign on a sale adds nothing.
        _alike(fields, "quantity", _plain_number).removeprefix("-" if side in ("buy", "sell") else ""),
        _alike(fields, "price", _plain_number),
    ]
    if not is_blank(fields.get("order_id")):
        parts.append(fields["order_id"].strip().upper())
    return "|".join([account[:80], *parts])


def _alike(fields: dict[str, str], name: str, read: Callable[[str], str]) -> str:
    """A field in one standard form, or as it was written if it cannot be read."""
    text = fields.get(name, "").strip()
    try:
        return text.upper() if is_blank(text) else read(text)
    except (Unreadable, symbols.UnknownSymbol):
        return text.upper()


def _plain_number(text: str) -> str:
    return f"{(number(text) or Decimal(0)).normalize():f}"


def check(fields: dict[str, str], kind: str, account: str, as_of: date, accept_value: bool = False) -> Checked:
    """`accept_value` keeps quantity x price when it disagrees with the value printed in the file."""
    named = fields.get("account", "").strip()
    owner = named if named and not is_blank(named) else account
    symbol = fields.get("symbol", "").strip()
    if _is_furniture(symbol, fields, kind):
        return Checked(IGNORED, owner, reason="Not a holding or a trade")
    try:
        if kind == POSITIONS:
            data = _position(fields, symbol, accept_value)
        else:
            done = verb(fields.get("action", ""))
            if done == "cash" or (done == "moved" and not number(fields.get("quantity"))):
                return Checked(IGNORED, owner, reason=f"“{fields['action'].strip()}” is not a trade")
            data = _trade(fields, symbol, done, as_of)
    except Problem as problem:
        return Checked(HELD, owner, rule=problem.rule, reason=problem.reason)
    except symbols.UnknownSymbol as error:
        return Checked(HELD, owner, rule="unknown_symbol", reason=str(error))
    except Unreadable as error:
        return Checked(HELD, owner, rule="unreadable", reason=str(error))
    return Checked(OK, owner, data)


def _is_furniture(symbol: str, fields: dict[str, str], kind: str) -> bool:
    """Subtotals, headings, disclaimers and spacer lines."""
    if symbol.lower().startswith(_NOT_HOLDINGS) or fields.get("account", "").lower().startswith(_NOT_HOLDINGS):
        return True
    if not all(is_blank(fields.get(name)) for name in ("quantity", "price", "value")):
        return False
    # Without a number it can still be a holding or a trade that lost them, and leaving that out has to be seen.
    if kind == POSITIONS:
        return not _names_something(symbol) or symbol != symbol.upper()
    # Words of a disclaimer can pass for a symbol or an action, so one of the three is not enough.
    clues = (_is_day(fields.get("date")), verb(fields.get("action", "")) is not None, _names_something(symbol))
    return sum(clues) < 2


def _names_something(symbol: str) -> bool:
    try:
        return bool(symbols.parse(symbol))
    except (symbols.UnknownSymbol, Unreadable):
        return False


def _is_day(text: str | None) -> bool:
    try:
        return day(text) is not None
    except Unreadable:
        return False


def _position(fields: dict[str, str], symbol: str, accept_value: bool) -> dict[str, Any]:
    if is_blank(symbol):
        raise Problem("missing", "The symbol is missing")
    quantity, price, stated = (number(fields.get(n)) for n in ("quantity", "price", "value"))
    instrument = symbols.parse(symbol, share=_not_a_dollar_each(quantity, price, stated))
    if instrument.kind == "cash":
        amount = stated if stated is not None else quantity
        if amount is None:
            raise Problem("missing", "The cash amount is missing")
        return _describe(instrument, amount, None, None, fields)
    if quantity is None:
        raise Problem("missing", "The quantity is missing")
    if price is not None and price < 0:
        raise Problem("bad_price", f"The price is {price}, which is below zero")
    if stated is not None:
        if price is None and quantity != 0:
            if stated != 0:
                price = (abs(stated / quantity) / instrument.multiplier).quantize(Decimal("0.0001"))
        elif not accept_value:
            worked_out = quantity * (price or Decimal(0)) * instrument.multiplier
            if abs(abs(worked_out) - abs(stated)) > max(abs(stated) * VALUE_TOLERANCE, Decimal(1)):
                raise Problem(
                    "value_mismatch",
                    f"The file says this is worth {stated:,.2f}, but its quantity and price make {worked_out:,.2f}",
                )
    return _describe(instrument, quantity, price, _average_cost(fields, instrument, quantity), fields)


def _not_a_dollar_each(quantity: Decimal | None, price: Decimal | None, stated: Decimal | None = None) -> bool:
    """Cash is a dollar a unit. Anything else is a price, so the row is about shares."""
    each = price or (stated / quantity if stated and quantity else None)
    return each is not None and abs(each - 1) > Decimal("0.01")


def _average_cost(fields: dict[str, str], instrument: Instrument, quantity: Decimal) -> Decimal | None:
    """Per share. A total cost is preferred, because brokers round the average."""
    whole = number(fields.get("total_cost"))
    if whole is not None and quantity != 0:
        return (abs(whole) / abs(quantity) / instrument.multiplier).quantize(Decimal("0.00000001"))
    average = number(fields.get("average_cost"))
    return abs(average) if average is not None else None


def _trade(fields: dict[str, str], symbol: str, done: str | None, as_of: date) -> dict[str, Any]:
    if done in ("unclear", "moved"):
        text = f"“{fields['action'].strip()}” changes a position, but the row does not say at what price"
        raise Problem("needs_you", text)
    missing = [n for n in ("date", "symbol", "quantity", "price") if is_blank(fields.get(n))]
    if missing:
        raise Problem("missing", f"Missing: {', '.join(missing)}")
    on = day(fields.get("date"))
    quantity, price = number(fields.get("quantity")), number(fields.get("price"))
    assert on is not None and quantity is not None and price is not None
    instrument = symbols.parse(symbol, share=_not_a_dollar_each(quantity, price))
    if instrument.kind == "cash":
        raise Problem("unknown_symbol", "Moves in and out of a cash fund are not trades")
    if quantity == 0:
        raise Problem("missing", "The quantity is zero")
    if price <= 0:
        raise Problem("bad_price", f"The price is {price}, which is not above zero")
    if on > as_of:
        raise Problem("future_date", f"This trade is dated {on}, after the date you chose for the file")
    if instrument.expiry and instrument.expiry < on:
        raise Problem("expired", f"This option expired on {instrument.expiry}, before the trade on {on}")
    if done:
        quantity = abs(quantity) if done == "buy" else -abs(quantity)
    elif not is_blank(fields.get("action")):
        raise Problem("needs_you", f"Unsum cannot tell if “{fields['action'].strip()}” is a buy or a sell")
    when = {"date": on.isoformat()} | ({"time": at} if (at := clock(fields.get("date"))) else {})
    return _describe(instrument, quantity, price, None, fields) | when


def _describe(
    instrument: Instrument,
    quantity: Decimal,
    price: Decimal | None,
    cost: Decimal | None,
    fields: dict[str, str],
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "symbol": instrument.symbol,
        "kind": instrument.kind,
        "quantity": str(quantity),
        "price": None if price is None else str(price),
        "average_cost": None if cost is None else str(cost),
        "sector": None if is_blank(fields.get("sector")) else fields["sector"].strip()[:60],
    }
    if instrument.kind == "stock" and not is_blank(fields.get("description")):
        data["title"] = fields["description"].strip()[:80]
    if instrument.kind == "option":
        data |= {
            "underlying": instrument.underlying,
            "expiry": instrument.expiry.isoformat() if instrument.expiry else None,
            "strike": str(instrument.strike),
            "right": instrument.right,
        }
    return data
