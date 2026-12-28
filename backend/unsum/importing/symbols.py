"""Working out what a symbol is: a share, an option contract, or cash."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal

from unsum.engine.types import Instrument

CONTRACT = Decimal(100)

# Money market funds that brokers use to hold uninvested cash.
CASH_SYMBOLS = {
    "CASH", "USD", "FCASH", "CORE", "SPAXX", "FDRXX", "FZFXX", "FDLXX", "SPRXX", "FZDXX",
    "SWVXX", "SNVXX", "SNSXX", "SWGXX", "VMFXX", "VMRXX", "VUSXX", "CASH & CASH INVESTMENTS",
}  # fmt: skip
# Also the tickers of a bank and of a fund, so the row they stand in has to settle it.
SHARED_WITH_SHARES = {"CASH", "USD"}

_SHARE = re.compile(r"^[A-Z]{1,5}([./ -][A-Z]{1,2})?$")
_COMPACT = re.compile(r"^-?([A-Z.]{1,6})\s*(\d{6})([CP])(\d+(?:\.\d+)?)$")
_SPELLED = re.compile(r"^([A-Z.]{1,6})\s+(\d{1,2}/\d{1,2}/\d{2,4})\s+\$?([\d.]+)\s*(C|P|CALL|PUT)$")
_SPELLED_FLIPPED = re.compile(r"^([A-Z.]{1,6})\s+(\d{1,2}/\d{1,2}/\d{2,4})\s+(C|P|CALL|PUT)\s*\$?([\d.]+)$")
_MONTH = re.compile(r"^([A-Z.]{1,6})\s+([A-Z]{3})\s+(\d{1,2}),?\s+'?(\d{2,4})\s+\$?([\d.]+)\s*(C|P|CALL|PUT)$")


class UnknownSymbol(ValueError):
    pass


def option_label(underlying: str, expiry: date, strike: Decimal, right: str) -> str:
    return f"{underlying} {expiry:%b} {expiry.day} {expiry.year} {strike.normalize():f} {right}"


def _option(underlying: str, expiry: date, strike: str | Decimal, right: str) -> Instrument:
    side = "call" if right.startswith("C") else "put"
    price = Decimal(strike)
    if price <= 0:
        raise UnknownSymbol("The strike price must be above zero")
    label = option_label(underlying, expiry, price, side)
    return Instrument(label, "option", underlying, expiry, price, side, CONTRACT)


def _slashed(text: str) -> date:
    return datetime.strptime(text, "%m/%d/%Y" if len(text.rsplit("/", 1)[1]) == 4 else "%m/%d/%y").date()


def parse(text: str, share: bool = False) -> Instrument:
    """Accepts share symbols and the option styles used by Fidelity, Schwab, E*TRADE and the OCC.
    `share` reads a symbol that can mean either cash or a share as the share."""
    raw = " ".join(text.strip().upper().split())
    bare = raw.rstrip("*")
    if bare in CASH_SYMBOLS and not (share and bare in SHARED_WITH_SHARES):
        return Instrument("Cash", "cash")
    try:
        if m := _COMPACT.match(raw):
            strike = Decimal(m[4]) / 1000 if len(m[4]) == 8 and "." not in m[4] else Decimal(m[4])
            return _option(m[1], datetime.strptime(m[2], "%y%m%d").date(), strike, m[3])
        if m := _SPELLED.match(raw):
            return _option(m[1], _slashed(m[2]), m[3], m[4])
        if m := _SPELLED_FLIPPED.match(raw):
            return _option(m[1], _slashed(m[2]), m[4], m[3])
        if m := _MONTH.match(raw):
            year = m[4] if len(m[4]) == 4 else f"20{m[4]}"
            return _option(m[1], datetime.strptime(f"{m[2]} {m[3]} {year}", "%b %d %Y").date(), m[5], m[6])
    except (ValueError, ArithmeticError) as error:
        raise UnknownSymbol(f"“{text.strip()}” looks like an option, but its date or strike is wrong") from error
    if _SHARE.match(bare):
        return Instrument(re.sub(r"[/ -]", ".", bare), "stock")
    raise UnknownSymbol(f"“{text.strip()}” is not a stock, fund or option symbol Unsum knows how to read")
