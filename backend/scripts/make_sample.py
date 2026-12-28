"""Writes the files behind the sample portfolio. Run from backend/:  python -m scripts.make_sample

The person, the holdings and every price are invented. The files copy the layouts brokers export: one Fidelity
and one Schwab file for each month of 2026, and a list of trades. December carries two things that go wrong in
real files: a quantity that reflects a stock split when the price does not, and an option on shares that no
file has a price for.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from unsum.engine import black_scholes

OUT = Path(__file__).resolve().parent.parent / "unsum" / "sample"
RATE = Decimal("0.0375")
DATES = [
    date(2026, 1, 30), date(2026, 2, 27), date(2026, 3, 31), date(2026, 4, 30), date(2026, 5, 29), date(2026, 6, 30),
    date(2026, 7, 31), date(2026, 8, 31), date(2026, 9, 30), date(2026, 10, 30), date(2026, 11, 30), date(2026, 12, 22),
]  # fmt: skip
LAST = len(DATES) - 1

# How the whole market moved each month, so the shares rise and fall together.
MARKET = [0.0, -0.021, -0.034, 0.028, 0.041, 0.019, 0.022, -0.015, -0.027, 0.036, 0.024, 0.012]


@dataclass(frozen=True)
class Share:
    title: str
    now: float  # price on the last date
    beta: float
    noise: float  # its own monthly movement


SHARES = {
    "AAPL": Share("APPLE INC", 241.30, 1.1, 0.030),
    "MSFT": Share("MICROSOFT CORP", 452.10, 1.0, 0.028),
    "AMZN": Share("AMAZON COM INC", 218.40, 1.2, 0.035),
    "NVDA": Share("NVIDIA CORPORATION COM", 171.85, 1.8, 0.050),
    "TSLA": Share("TESLA INC", 287.20, 1.9, 0.075),
    "JPM": Share("JPMORGAN CHASE & CO", 262.40, 0.9, 0.025),
    "COST": Share("COSTCO WHOLESALE CORP", 948.60, 0.7, 0.025),
    "WMT": Share("WALMART INC", 292.05, 0.5, 0.018),
    "LLY": Share("ELI LILLY & CO", 861.90, 0.6, 0.045),
    "JNJ": Share("JOHNSON & JOHNSON", 168.25, 0.4, 0.020),
    "VOO": Share("VANGUARD S&P 500 ETF", 588.10, 1.0, 0.002),
    "VTI": Share("VANGUARD TOTAL STOCK MARKET ETF", 318.45, 1.0, 0.003),
    "SCHD": Share("SCHWAB US DIVIDEND EQUITY ETF", 28.12, 0.7, 0.008),
    "BND": Share("VANGUARD TOTAL BOND MARKET ETF", 73.64, 0.05, 0.006),
}

# symbol: (cost per share, [(first month it applies to, quantity), ...])
INDIVIDUAL = {
    "AAPL": (142.10, [(0, 150), (11, 120)]),
    "MSFT": (287.55, [(0, 45)]),
    "AMZN": (131.20, [(0, 60), (3, 80)]),
    "VOO": (412.30, [(0, 20), (2, 26), (5, 32), (9, 38)]),
    "JPM": (151.75, [(0, 25), (11, 40)]),
    "COST": (561.40, [(0, 9)]),
}
ROTH = {
    "VTI": (221.60, [(0, 70), (3, 80), (6, 90), (11, 96)]),
    "SCHD": (24.85, [(0, 420)]),
    "BND": (75.90, [(0, 120), (4, 180)]),
    "NVDA": (48.72, [(0, 110)]),
    "LLY": (588.00, [(0, 7)]),
    "JNJ": (157.35, [(0, 32)]),
}
SWEEP = [4120.55, 3987.10, 2260.42, 3105.90, 2874.31, 4410.76, 3922.08, 4685.47, 5230.19, 2918.64, 5376.02, 6412.88]
OPTIONS_CASH = [
    17240.18, 17902.44, 18655.09, 18120.73, 19433.60, 19877.25, 19104.92, 20318.47, 20766.31, 20144.86, 23905.70, 21880.14,
]  # fmt: skip


@dataclass(frozen=True)
class Option:
    symbol: str
    expiry: date
    strike: int
    right: str
    volatility: float
    cost: float
    held: list[tuple[int, int]]  # (first month it applies to, contracts)


OPTIONS = [
    Option("AAPL", date(2026, 3, 20), 210, "put", 0.29, 5.10, [(0, -2), (2, 0)]),
    Option("MSFT", date(2026, 6, 18), 430, "call", 0.25, 17.40, [(1, 1), (5, 0)]),
    Option("NVDA", date(2026, 9, 18), 150, "call", 0.48, 14.25, [(3, 2), (7, 0)]),
    Option("AAPL", date(2026, 10, 16), 220, "put", 0.28, 6.05, [(6, -2), (9, 0)]),
    Option("NVDA", date(2027, 3, 19), 180, "call", 0.46, 13.10, [(9, 2), (11, 6)]),
    Option("AAPL", date(2027, 1, 15), 230, "put", 0.27, 6.45, [(9, -4)]),
    Option("MSFT", date(2027, 3, 19), 470, "call", 0.24, 15.80, [(8, 2)]),
    Option("TSLA", date(2027, 1, 15), 260, "put", 0.58, 12.75, [(11, 3)]),
    Option("AMD", date(2027, 3, 19), 175, "call", 0.49, 9.60, [(11, 2)]),
]
SHORT_TESLA = [(6, -10), (11, -25)]
AMD_PRICE = 163.0  # never written to a file, so the sample shows an option with no share price


def cents(x: float) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"))


def money(x: Decimal) -> str:
    return f"-${-x:,.2f}" if x < 0 else f"${x:,.2f}"


def in_force(steps: list[tuple[int, int]], month: int) -> int:
    return next((quantity for start, quantity in reversed(steps) if start <= month), 0)


def history(rng: random.Random) -> dict[str, list[Decimal]]:
    """Monthly prices, walked backwards so each one ends exactly at its last price."""
    made = {}
    for symbol, share in SHARES.items():
        price, prices = share.now, [cents(share.now)]
        for month in range(LAST, 0, -1):
            price /= math.exp(share.beta * MARKET[month] + rng.gauss(0.002, share.noise))
            prices.append(cents(price))
        made[symbol] = prices[::-1]
    return made


def fidelity(month: int, prices: dict[str, Decimal]) -> str:
    out = [
        "Account Number,Account Name,Symbol,Description,Quantity,Last Price,Current Value,Cost Basis Total,Average Cost Basis,Type"
    ]

    def add(number: str, name: str, symbol: str, quantity: int, cost: float, value: Decimal | None = None) -> None:
        price = prices[symbol]
        out.append(
            f"{number},{name},{symbol},{SHARES[symbol].title},{quantity},{money(price)},"
            f'"{money(price * quantity if value is None else value)}",'
            f'"{money(cents(cost) * quantity)}",{money(cents(cost))},Cash,'
        )

    out.append(f'Z31884207,Individual,SPAXX**,HELD IN MONEY MARKET,,,"{money(cents(SWEEP[month]))}",,,Cash,')
    for symbol, (cost, steps) in INDIVIDUAL.items():
        add("Z31884207", "Individual", symbol, in_force(steps, month), cost)
    if month < LAST:
        add("Z31884207", "Individual", "WMT", 20, 156.00)
    else:  # the quantity reflects a 3-for-1 split and the price does not
        add("Z31884207", "Individual", "WMT", 60, 52.00, prices["WMT"] * 20)
    for symbol, (cost, steps) in ROTH.items():
        add("231559410", "Roth IRA", symbol, in_force(steps, month), cost)
    out += ["", f'"Date downloaded {DATES[month]:%m/%d/%Y} 4:32 p.m. ET"']
    return "\n".join(out) + "\n"


def schwab(month: int, prices: dict[str, Decimal]) -> str:
    on = DATES[month]
    out = [
        f'"Positions for account Options ...003 as of 04:35 PM ET, {on:%m/%d/%Y}"',
        "",
        '"Symbol","Description","Qty (Quantity)","Price","Mkt Val (Market Value)","Cost Basis","Security Type"',
    ]
    spots = prices | {"AMD": cents(AMD_PRICE)}
    for o in OPTIONS:
        contracts = in_force(o.held, month)
        if not contracts:
            continue
        days = (o.expiry - on).days
        fair = black_scholes.value(o.right, spots[o.symbol], Decimal(o.strike), days, RATE, Decimal(str(o.volatility)))
        price = cents(float(fair))
        name = f"{o.symbol} {o.expiry:%m/%d/%Y} {o.strike:.2f} {o.right[0].upper()}"
        value, basis = price * contracts * 100, cents(o.cost) * abs(contracts) * 100
        out.append(
            f'"{name}","{o.right.upper()} {o.symbol}","{contracts}","{price}","{money(value)}","{money(basis)}","Option"'
        )
    short = in_force(SHORT_TESLA, month)
    if short:
        basis = cents(312.18) * abs(short)
        out.append(
            f'"TSLA","TESLA INC","{short}","{prices["TSLA"]}","{money(prices["TSLA"] * short)}","{money(basis)}","Equity"'
        )
    cash = money(cents(OPTIONS_CASH[month]))
    out.append(f'"Cash & Cash Investments","--","--","--","{cash}","--","Cash and Money Market"')
    out.append('"Account Total","--","--","--","--","--","--"')
    return "\n".join(out) + "\n"


TRADES = """Date,Action,Symbol,Quantity,Price
2026-01-14,Buy,PLTR,150,61.20
2026-01-21,Buy,XOM,90,104.35
2026-05-06,Buy,PLTR,60,78.90
2026-06-22,Buy,GE,30,219.10
2026-07-15,Dividend,XOM,,
2026-08-03,Sell,PLTR,85,96.45
2026-09-17,Buy,SNOW,40,171.60
2026-10-28,Sell,XOM,30,117.80
2026-12-18,Sell short,SNOW,75,186.20
2026-12-17,Sell,PLTR,25,92.15
2026-12-18,Buy,XOM,10,113.70
2026-12-18,Buy,GE,12,247.55
"""


def main() -> None:
    walked = history(random.Random(20261222))
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.csv"):
        old.unlink()
    files = {"Trading_history_2026.csv": TRADES}
    for month, on in enumerate(DATES):
        prices = {symbol: series[month] for symbol, series in walked.items()}
        files[f"Portfolio_Positions_{on:%b-%d-%Y}.csv"] = fidelity(month, prices)
        files[f"Options-Positions-{on}.csv"] = schwab(month, prices)
    for name, text in files.items():
        (OUT / name).write_text(text)
    print(len(files), "files")


if __name__ == "__main__":
    main()
