"""Reading numbers and dates the way brokers write them."""

from __future__ import annotations

import re
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

BLANK = {"", "--", "-", "n/a", "na", "null", "none"}
_NUMBER = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)$")
_DATE_FORMATS = (
    "%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%Y%m%d", "%b-%d-%Y", "%d-%b-%Y", "%b %d, %Y", "%b %d %Y",
)  # fmt: skip
_TIME = re.compile(r"[T ,;]+(\d{1,2}):(\d{2})(?::(\d{2})(?:\.(\d{1,6}))?)?\s*([AP]M)?", re.IGNORECASE)
_DATE_INSIDE = re.compile(
    r"(?:as of|downloaded|date).{0,30}?(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}|[A-Z][a-z]{2}-\d{1,2}-\d{4})",
    re.IGNORECASE,
)


class Unreadable(ValueError):
    """The text is there but is not a number or a date."""


def is_blank(text: str | None) -> bool:
    return text is None or text.strip().lower() in BLANK


def number(text: str | None) -> Decimal | None:
    """'$1,234.50', '(1,200)' and '+3.5%' all read as numbers. Blank and '--' read as None."""
    if text is None or is_blank(text):
        return None
    cleaned = text.strip().replace(",", "").replace("$", "").replace("%", "").replace(" ", "")
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]
    if not _NUMBER.match(cleaned):
        raise Unreadable(f"“{text.strip()}” is not a number")
    try:
        value = Decimal(cleaned)
    except InvalidOperation as error:
        raise Unreadable(f"“{text.strip()}” is not a number") from error
    if abs(value) >= Decimal("1e13") or value.as_tuple().exponent < -10:  # type: ignore[operator]
        raise Unreadable(f"“{text.strip()}” is out of range")
    return value


def day(text: str | None) -> date | None:
    """A date, ignoring any time after it and Schwab's '12/01/2026 as of 11/30/2026'."""
    if text is None or is_blank(text):
        return None
    cleaned = re.split(r"\s+as of\s+", text.strip(), flags=re.IGNORECASE)[0]
    cleaned = re.sub(r"[T ,;]+\d{1,2}:\d{2}.*$", "", cleaned)
    for pattern in _DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, pattern).date()
        except ValueError:
            continue
    raise Unreadable(f"“{text.strip()}” is not a date")


def clock(text: str | None) -> str | None:
    """The time written after a date, as HH:MM:SS so that times sort as text. None if there is none."""
    match = _TIME.search(text or "")
    if not match:
        return None
    hour, minute, second = int(match[1]), int(match[2]), int(match[3] or 0)
    if half := (match[5] or "").upper():
        hour = hour % 12 + (12 if half == "PM" else 0)
    try:
        return time(hour, minute, second, int((match[4] or "0").ljust(6, "0"))).isoformat()
    except ValueError:
        return None


def find_date(lines: list[str]) -> date | None:
    """The date a file says it was made on, from the lines around its table."""
    for line in lines:
        if match := _DATE_INSIDE.search(line):
            try:
                return day(match.group(1))
            except Unreadable:
                continue
    return None
