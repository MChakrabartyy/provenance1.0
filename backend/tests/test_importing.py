from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from unsum import sample
from unsum.importing import rows, symbols, table
from unsum.importing.text import Unreadable, clock, day, number

AS_OF = date(2026, 12, 22)


def load(text: str, as_of: date = AS_OF) -> list[rows.Row]:
    found = table.read(text)
    return rows.check_table(found, found.kind, found.mapping, "Main", found.dated or as_of)


@pytest.mark.parametrize(
    ("text", "value"),
    [("$1,234.50", "1234.50"), ("(1,234.50)", "-1234.50"), ("-$2,356.00", "-2356.00"), ("12", "12")],
)
def test_numbers(text, value):
    assert number(text) == Decimal(value)


@pytest.mark.parametrize("text", ["--", "n/a", "", None])
def test_blank_numbers(text):
    assert number(text) is None


@pytest.mark.parametrize("text", ["12abc", "1.2.3", "NaN5", "Infinity"])
def test_unreadable_numbers_are_refused(text):
    with pytest.raises(Unreadable):
        number(text)


@pytest.mark.parametrize("text", ["2026-12-22", "12/22/2026", "12/22/26"])
def test_dates(text):
    assert day(text) == AS_OF


@pytest.mark.parametrize(
    "text",
    ["NVDA 03/19/2027 180.00 C", "NVDA270319C00180000", "NVDA  270319C00180000", "-NVDA270319C180"],
)
def test_one_option_written_four_ways(text):
    found = symbols.parse(text)
    assert (found.kind, found.underlying, found.expiry) == ("option", "NVDA", date(2027, 3, 19))
    assert (found.strike, found.right, found.multiplier) == (180, "call", 100)


def test_a_bond_number_is_not_mistaken_for_a_share():
    with pytest.raises(symbols.UnknownSymbol):
        symbols.parse("91282CJN2")


def test_title_lines_above_the_header_are_skipped_and_their_date_is_used():
    text = '"Positions as of 04:35 PM ET, 11/30/2026"\n\nSymbol,Quantity,Price\nAAPL,1,100\n'
    found = table.read(text)
    assert (found.header_line, found.dated, found.kind) == (3, date(2026, 11, 30), table.POSITIONS)
    assert load(text)[0].line == 4


def test_something_that_is_not_a_table_is_refused():
    with pytest.raises(table.NotATable):
        table.read("Dear customer,\nyour statement is ready.\n")


def test_a_value_that_disagrees_with_its_own_row_is_held_back():
    row = load("Symbol,Quantity,Price,Market Value\nWMT,60,292.05,5841.00\n")[0]
    assert (row.checked.status, row.checked.rule) == ("held", "value_mismatch")
    kept = rows.check(row.fields, table.POSITIONS, "Main", AS_OF, accept_value=True)
    assert kept.status == "ok"


def test_a_price_is_worked_out_when_only_the_value_is_given():
    row = load("Symbol,Quantity,Market Value\nAAPL,10,2413\n")[0]
    assert Decimal(row.checked.data["price"]) == Decimal("241.3")


def test_a_company_the_list_does_not_know_keeps_the_name_in_the_file():
    row = load("Symbol,Description,Quantity,Price\nZZZZ,ZED INDUSTRIES INC,10,5\n")[0]
    assert row.checked.data["title"] == "ZED INDUSTRIES INC"


def test_a_row_is_never_dropped_without_a_reason():
    for item in sample.imports():
        for row in item.rows:
            assert row.checked.status == "ok" or row.checked.reason


TRADES = "Date,Action,Symbol,Quantity,Price\n"


@pytest.mark.parametrize(
    ("line", "status", "rule"),
    [
        ("2026-12-01,YOU BOUGHT PINTEREST INC,PINS,10,30", "ok", None),
        ("2026-12-01,Dividend,XOM,,", "ignored", None),
        ("2026-12-02,Sell,AAPL,,", "held", "missing"),
        (",Sell,AAPL,,", "held", "missing"),
        ("2026-12-02,Sell,,,", "held", "missing"),
        ("2026-12-02,Fiddle,AAPL,,", "held", "missing"),
        ("2026-12-02,,,,", "ignored", None),
        ("Sales are shown before fees,is for you,only,,", "ignored", None),
        ("Ask before you buy or sell,,,,", "ignored", None),
        ("2027-06-01,Buy,XOM,1,100", "held", "future_date"),
        ("2026-12-01,Buy,XOM,1,-5", "held", "bad_price"),
        ("2026-12-01,Buy,XOM,1,", "held", "missing"),
        ("2026-12-01,Fiddle,XOM,1,100", "held", "needs_you"),
        ("2026-12-01,Assigned,XOM,100,", "held", "needs_you"),
        ("2026-12-20,Buy,NVDA 12/18/2026 180.00 C,1,5", "held", "expired"),
    ],
)
def test_trade_rows(line, status, rule):
    checked = load(TRADES + line + "\n")[0].checked
    assert (checked.status, checked.rule) == (status, rule), checked.reason


def test_a_sale_is_negative_however_the_file_writes_it():
    for quantity in ("5", "-5"):
        assert load(f"{TRADES}2026-12-01,Sell,XOM,{quantity},100\n")[0].checked.data["quantity"] == "-5"


def test_two_identical_trades_in_one_file_are_both_kept():
    line = "2026-12-01,Buy,XOM,1,100\n"
    keys = [r.trade_key for r in load(TRADES + line + line)]
    assert len(set(keys)) == 2
    assert keys == [r.trade_key for r in load(TRADES + line + line)]


def _keys(text):
    return [r.trade_key for r in load(text)]


def test_two_fills_of_one_order_are_two_trades():
    """Each file can hold a different fill of the same order, so only a trade's own number is unique."""
    head = "Date,Action,Symbol,Quantity,Price,Order ID\n"
    first, second = "2026-10-01,Buy,AAPL,10,200,77\n", "2026-10-01,Buy,AAPL,20,200,77\n"
    assert _keys(head + first) != _keys(head + second)
    assert _keys(head + first) == _keys(head + first + second)[:1]
    assert _keys(head + first) != _keys(head + first.replace(",77", ",78"))


def test_a_trade_number_is_enough_to_know_a_trade():
    a = _keys("Date,Action,Symbol,Quantity,Price,Trade ID,Order ID\n2026-10-01,Buy,AAPL,10,200,5,77\n")
    b = _keys("Date,Action,Symbol,Quantity,Price,Trade ID,Order ID\n10/01/2026,Bought,AAPL,10.0,200.00,5,77\n")
    assert a == b


def test_the_same_trade_written_differently_is_the_same_trade():
    head = "Date,Action,Symbol,Quantity,Price\n"
    plain = _keys(head + "2026-12-22,Sell,AAPL,10,100\n")
    assert _keys(head + "12/22/2026,YOU SOLD APPLE INC,aapl,-10.0,$100.00\n") == plain
    assert _keys(head + "12/22/2026,Buy,AAPL,10.0,100.00\n") != plain
    morning = _keys(head + "2026-12-22 09:30,Sell,AAPL,10,100\n")
    assert morning == _keys(head + "12/22/2026 9:30:00 AM,Sell,AAPL,10,100\n")
    assert morning != _keys(head + "2026-12-22 15:30,Sell,AAPL,10,100\n")


@pytest.mark.parametrize(
    ("text", "time"),
    [
        ("2026-12-22T15:04:05Z", "15:04:05"),
        ("12/22/2026, 3:04 PM", "15:04:00"),
        ("12/22/2026 12:01 am", "00:01:00"),
        ("2026-12-22 09:30:00.250", "09:30:00.250000"),
        ("2026-12-22", None),
        ("2026-12-22 25:00", None),
    ],
)
def test_times(text, time):
    assert clock(text) == time


@pytest.mark.parametrize("line", ["AAPL,10,100,0", "AAPL,0,100,1000", "AAPL,0,,1000"])
def test_a_zero_does_not_hide_a_value_that_disagrees(line):
    [row] = load("Symbol,Quantity,Price,Market Value\n" + line + "\n")
    assert (row.checked.status, row.checked.rule) == ("held", "value_mismatch")


@pytest.mark.parametrize("line", ["AAPL,0,100,0", "AAPL,10,0,0", "AAPL,10,0.05,0"])
def test_a_zero_that_agrees_is_fine(line):
    [row] = load("Symbol,Quantity,Price,Market Value\n" + line + "\n")
    assert row.checked.status == "ok"


@pytest.mark.parametrize(
    ("line", "status"),
    [
        ("AAPL,APPLE INC,,", "held"),
        ("MSFT 03/19/2027 470.00 C,,--,--", "held"),
        ("Equities,,,", "ignored"),
        ("only,for your information,,", "ignored"),
        ("Account Total,,,", "ignored"),
    ],
)
def test_a_holding_without_its_numbers_is_held_and_a_heading_is_not(line, status):
    [row] = load("Symbol,Description,Quantity,Price\n" + line + "\n")
    assert row.checked.status == status


@pytest.mark.parametrize("mark", ["\t", ";"])
def test_commas_inside_numbers_do_not_decide_how_a_file_is_split(mark):
    line = mark.join(["AAPL", "10,000", "2,000.00", "20,000,000"])
    text = mark.join(["Symbol", "Quantity", "Price", "Market Value"]) + "\n" + f"{line}\n" * 4
    found = load("Positions, all accounts, in dollars\n" + text)
    assert [r.checked.status for r in found] == ["ok"] * 4
    assert Decimal(found[0].checked.data["quantity"]) == 10000


@pytest.mark.parametrize("symbol", ["CASH", "USD"])
@pytest.mark.parametrize("rest", ["100,80,8000", "100,80,", "100,,8000"])
def test_a_ticker_that_spells_cash_is_a_share_when_it_has_a_share_price(symbol, rest):
    [row] = load(f"Symbol,Quantity,Price,Market Value\n{symbol},{rest}\n")
    data = row.checked.data
    assert (data["symbol"], data["kind"], data["quantity"]) == (symbol, "stock", "100")
    assert Decimal(data["price"]) == 80


@pytest.mark.parametrize("rest", ["100,1.00,100", "100,,100", ",,100", "100,,", "0,0,100"])
def test_cash_at_a_dollar_each_is_still_cash(rest):
    [row] = load(f"Symbol,Quantity,Price,Market Value\nCASH,{rest}\n")
    assert (row.checked.data["kind"], Decimal(row.checked.data["quantity"])) == ("cash", 100)


def test_buying_the_bank_called_cash_is_a_trade():
    [row] = load("Date,Action,Symbol,Quantity,Price\n12/01/2026,Buy,CASH,10,80\n")
    assert (row.checked.status, row.checked.data["symbol"], row.checked.data["kind"]) == ("ok", "CASH", "stock")
