"""Hand-calculated results, and the promise that every figure adds up from its parts."""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.conftest import option, stock
from unsum import store
from unsum.engine import black_scholes, book, changes, limits, positions, scenarios, trace
from unsum.engine.types import Market, SourceLine, Trade

D = Decimal
TODAY = date(2026, 12, 22)
LINE = SourceLine(1, "trades.csv", 2, "")


def trade(symbol, quantity, price, day):
    return Trade(symbol, D(quantity), D(price), date(2026, 10, day), LINE)


# ---- positions from trades ----


def test_average_cost_and_realized_profit():
    made = positions.build(
        [
            trade("AAA", 100, "10", 1),
            trade("BBB", -50, "20", 1),
            trade("AAA", 50, "12", 2),
            trade("AAA", -60, "11", 3),
            trade("BBB", 50, "18", 3),
        ],
        date(2026, 10, 3),
    )
    assert made["AAA"].quantity == 90
    assert made["AAA"].average_cost.quantize(D("0.0001")) == D("10.6667")
    assert made["AAA"].realized.quantize(D("0.01")) == D("20.00")
    assert made["BBB"].quantity == 0
    assert made["BBB"].realized == 100


def test_selling_through_zero_opens_a_short_at_the_new_price():
    made = positions.build([trade("AAA", 10, "10", 1), trade("AAA", -15, "12", 2)], date(2026, 10, 3))["AAA"]
    assert (made.quantity, made.average_cost, made.realized) == (-5, 12, 20)


def test_later_trades_are_left_out():
    made = positions.build([trade("AAA", 10, "10", 1), trade("AAA", 10, "10", 5)], date(2026, 10, 3))
    assert made["AAA"].quantity == 10


def test_realized_profit_on_options_counts_the_shares_in_a_contract():
    """The first version of Unsum left the multiplier out, so this came to 4 and not 400."""
    made = positions.build([trade("OPT", 2, "5", 1), trade("OPT", -2, "7", 2)], date(2026, 10, 3), {"OPT": D(100)})
    assert made["OPT"].realized == 400


# ---- option maths ----


def test_black_scholes_matches_hull():
    """Hull: S=42, K=40, r=10%, volatility 20%, half a year. Call 4.76, put 0.81."""
    inputs = (D(42), D(40), 182, D("0.10"), D("0.20"))
    assert abs(black_scholes.value("call", *inputs) - D("4.76")) < D("0.02")
    assert abs(black_scholes.value("put", *inputs) - D("0.81")) < D("0.02")
    call, put = black_scholes.delta("call", *inputs), black_scholes.delta("put", *inputs)
    assert abs(call - D("0.7791")) < D("0.002")
    assert abs(call - put - 1) < D("0.00001")


@given(
    right=st.sampled_from(["call", "put"]),
    moneyness=st.decimals("0.85", "1.15", places=2),
    days=st.integers(20, 700),
    vol=st.decimals("0.10", "1.50", places=2),
)
def test_implied_volatility_recovers_the_volatility_a_price_was_made_with(right, moneyness, days, vol):
    spot, strike, rate = D(100), 100 * moneyness, D("0.04")
    price = black_scholes.value(right, spot, strike, days, rate, vol)
    found = black_scholes.implied_volatility(right, spot, strike, days, rate, price)
    if found is None:  # worth so little above its floor that no volatility can be read from it
        return
    assert abs(black_scholes.value(right, spot, strike, days, rate, found) - price) < D("0.001")


# ---- the book ----


def test_totals_by_hand():
    made = book.build([stock("r1", "AAA", 100, 10), stock("r2", "BBB", -20, 30)], Market(TODAY))
    figures = {m: made.figure(m).value for m in book.MEASURES}
    assert figures["long"] == 1000
    assert figures["short"] == -600
    assert figures["net"] == 400
    assert figures["gross"] == 1600
    assert figures["value"] == 400
    assert figures["leverage"] == 4


def test_an_option_counts_as_the_shares_it_behaves_like():
    expiry = TODAY + timedelta(days=90)
    made = book.build([stock("r1", "AAA", 1, 100), option("r2", "AAA", "put", 100, expiry, 2, 5)], Market(TODAY))
    put = made.position("r2")
    assert put.value.value == 1000  # 2 contracts x 100 shares x 5
    assert -1 < put.delta < 0
    assert put.exposure.value == trace.usd(2 * 100 * put.delta * 100)


def test_an_option_without_a_share_price_is_left_out_and_reported():
    expiry = TODAY + timedelta(days=90)
    made = book.build([option("r1", "AAA", "call", 100, expiry, 1, 5)], Market(TODAY))
    assert made.position("r1").exposure is None
    assert "no_share_price" in {p.code for p in made.problems}
    assert made.figure("net").value == 0


def test_missing_and_old_prices_are_reported():
    old = stock("r2", "BBB", 1, 10, on=TODAY - timedelta(days=60))
    made = book.build([stock("r1", "AAA", 1), old], Market(TODAY))
    codes = {(p.symbol, p.code) for p in made.problems}
    assert ("AAA", "no_price") in codes
    assert ("BBB", "old_price") in codes


_amounts = st.decimals("-5000", "5000", places=3, allow_nan=False)
_prices = st.decimals("0.01", "3000", places=4, allow_nan=False)
_names = st.sampled_from(["AAA", "BBB", "CCC", "DDD"])


@st.composite
def books(draw):
    held = [
        stock(f"r{i}", draw(_names), draw(_amounts), draw(_prices), cost=draw(st.none() | _prices))
        for i in range(1, draw(st.integers(1, 6)))
    ]
    for i in range(10, 10 + draw(st.integers(0, 3))):
        expiry = TODAY + timedelta(days=draw(st.integers(-5, 600)))
        right, strike, price = draw(st.sampled_from(["call", "put"])), draw(_prices), draw(st.none() | _prices)
        held.append(option(f"r{i}", draw(_names), right, strike, expiry, 3, price))
    return book.build(held, Market(TODAY, sectors={"AAA": "Technology", "BBB": "Energy"}))


@settings(max_examples=150, deadline=None)
@given(made=books(), move=st.decimals("-0.5", "0.5", places=2), vol=st.decimals("-0.2", "0.5", places=2))
def test_every_figure_adds_up_from_its_parts(made, move, vol):
    trees = [made.figure(m) for m in book.MEASURES]
    trees += [n for p in made.positions for n in (p.value, p.exposure, p.gain) if n is not None]
    trees.append(scenarios.run(made, scenarios.Scenario(market=move, volatility=vol)))
    for measure in ("company", "sector", "gross", "net"):
        trees += [r.share for r in limits.read(made, limits.Limit("1", measure, D(20)))]
    for tree in trees:
        assert trace.check(tree) == []
    assert made.figure("net").value == made.figure("long").value + made.figure("short").value
    assert made.figure("gross").value == made.figure("long").value - made.figure("short").value


# ---- scenarios, limits and changes ----


def test_a_company_move_beats_a_sector_move_which_beats_the_market():
    held = [stock("r1", "AAA", 1, 100), stock("r2", "BBB", 1, 100), stock("r3", "CCC", 1, 100)]
    made = book.build(held, Market(TODAY, sectors={"AAA": "Technology", "BBB": "Technology"}))
    spec = scenarios.Scenario(D("-0.10"), {"Technology": D("-0.20")}, {"AAA": D("-0.50")})
    assert scenarios.run(made, spec).value == -80


def test_scenario_reprices_options_in_full():
    """A long put gains more in a big fall than its starting delta suggests."""
    expiry = TODAY + timedelta(days=90)
    made = book.build([stock("r1", "AAA", 1, 100), option("r2", "AAA", "put", 100, expiry, 1, 5)], Market(TODAY))
    result = scenarios.run(made, scenarios.Scenario(D("-0.30"))).value
    share_loss = D(-30)
    straight_line = made.position("r2").exposure.value * D("-0.30")
    assert result - share_loss > straight_line


def test_limits_say_how_far_over():
    held = [stock("r1", "AAA", 30, 10), stock("r2", "BBB", 70, 10)]
    reading = limits.read(book.build(held, Market(TODAY)), limits.Limit("1", "company", D(50)))[0]
    assert (reading.subject, reading.share.value, reading.over_by) == ("BBB", 70, 200)


def test_changes_split_trading_from_the_market():
    old = book.build([stock("r1", "AAA", 10, 100)], Market(TODAY - timedelta(days=1)))
    new = book.build([stock("r2", "AAA", 15, 110), stock("r3", "BBB", 1, 50)], Market(TODAY))
    found = {c.symbol: c for c in changes.compare(old, new)[0]}
    assert (found["AAA"].traded, found["AAA"].market) == (500, 150)
    assert (found["BBB"].traded, found["BBB"].market) == (50, 0)


# ---- the curve and the sensitivities ----


SHOCKS = [
    scenarios.Scenario(),
    scenarios.Scenario(market=Decimal("-0.2"), volatility=Decimal("0.1")),
    scenarios.Scenario(market=Decimal("0.07"), sectors={"Technology": Decimal("-0.3")}, names={"NVDA": Decimal("0.5")}),
    scenarios.Scenario(market=Decimal("-1"), volatility=Decimal("-0.9")),
    scenarios.Scenario(market=Decimal("4.2")),
]


@pytest.mark.parametrize("shock", SHOCKS)
def test_every_point_on_the_curve_is_the_scenario_it_stands_for(shock):
    sample = store.valued(store.Sample())
    points = scenarios.curve(sample, shock)
    assert [p.move for p in points] == sorted({p.move for p in points})
    assert {Decimal(0), shock.market} <= {p.move for p in points} and points[0].move >= -1
    for p in points:
        assert p.result == scenarios.run(sample, replace(shock, market=p.move)).value


def test_the_sensitivities_are_true_and_agree_with_the_textbook():
    sample = store.valued(store.Sample())
    found = scenarios.sensitivities(sample)
    assert all(trace.check(tree) == [] for tree in found.values())
    delta = gamma = vega = theta = 0.0
    for p in sample.exposed:
        size = float(p.holding.quantity * (p.holding.instrument.multiplier or 1))
        spot = float(p.share_price.value)
        delta += float(p.exposure.value) * 0.01
        if p.holding.instrument.kind != "option":
            continue
        strike, years = float(p.holding.instrument.strike), float(p.days.value) / 365
        rate, vol = float(p.rate.value), float(p.volatility.value)
        d1 = (math.log(spot / strike) + (rate + vol * vol / 2) * years) / (vol * math.sqrt(years))
        d2 = d1 - vol * math.sqrt(years)
        bell = math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi)
        sign = 1 if p.holding.instrument.right == "call" else -1
        # Gamma itself moves over that 1%, most of all close to expiry, so this takes the average of both ends.
        higher = d1 + math.log(1.01) / (vol * math.sqrt(years))
        ends = [math.exp(-d * d / 2) / (math.sqrt(2 * math.pi) * vol * math.sqrt(years)) for d in (d1, higher)]
        gamma += size * spot * 0.01 * (ends[0] + ends[1] / 1.01) / 2
        vega += size * spot * bell * math.sqrt(years) * 0.01
        carry = sign * rate * strike * math.exp(-rate * years) * 0.5 * (1 + math.erf(sign * d2 / math.sqrt(2)))
        theta += size * (-spot * bell * vol / (2 * math.sqrt(years)) - carry) / 365
    for name, textbook in (("delta", delta), ("gamma", gamma), ("vega", vega), ("theta", theta)):
        assert float(found[name].value) == pytest.approx(textbook, rel=0.02), name


def test_shares_alone_have_no_curve():
    made = book.build([stock("r1", "AAPL", 10, 200)], Market(date(2026, 12, 22)))
    assert all(p.result == p.straight for p in scenarios.curve(made, scenarios.Scenario()))
    found = scenarios.sensitivities(made)
    assert (found["delta"].value, found["gamma"].value, found["vega"].value, found["theta"].value) == (20, 0, 0, 0)


def test_a_price_in_one_account_values_the_same_thing_in_another():
    expiry = date(2027, 3, 19)
    holdings = [
        stock("r1", "AAPL", 10, 200, account="Broker A"),
        stock("r2", "AAPL", 10, account="Broker B"),
        option("r3", "AAPL", "call", 210, expiry, 1, 8, account="Broker A"),
        option("r4", "AAPL", "call", 210, expiry, 1, account="Broker B"),
    ]
    made = book.build(holdings, Market(TODAY))
    assert [p.value.value for p in made.positions] == [2000, 2000, 800, 800]
    assert made.positions[2].delta == made.positions[3].delta
    assert not [p for p in made.problems if p.code == "no_price"]


def test_an_account_keeps_the_price_in_its_own_file():
    holdings = [
        stock("r1", "AAPL", 10, 200, account="Broker A"),
        stock("r2", "AAPL", 10, 190, account="Broker B", on=TODAY - timedelta(days=1)),
    ]
    made = book.build(holdings, Market(TODAY))
    assert [p.value.value for p in made.positions] == [2000, 1900]
