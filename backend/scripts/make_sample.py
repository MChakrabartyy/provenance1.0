"""Writes the files behind the sample portfolio. Run from backend/:  python -m scripts.make_sample

The person, the holdings and every price are invented. The files copy the layouts brokers export, including
the parts that go wrong: a bond listed among the shares, and a row whose price missed a stock split.
"""

from __future__ import annotations

import random
from datetime import date
from decimal import Decimal
from pathlib import Path

from unsum.engine import black_scholes

OUT = Path(__file__).resolve().parent.parent / "unsum" / "sample"
NOVEMBER, DECEMBER = date(2026, 11, 30), date(2026, 12, 22)
RATE = Decimal("0.0375")

PRICES = {
    "AAPL": 241.30, "MSFT": 452.10, "AMZN": 218.40, "NVDA": 171.85, "META": 612.75, "TSLA": 287.20,
    "JPM": 262.40, "COST": 948.60, "WMT": 97.35, "LLY": 861.90, "JNJ": 168.25, "VOO": 588.10, "VTI": 318.45,
    "SCHD": 28.12, "BND": 73.64, "PLTR": 92.15, "XOM": 113.70, "GE": 246.80, "SNOW": 188.35,
}  # fmt: skip
BROKERAGE = {
    "AAPL": (120, 142.10),
    "MSFT": (45, 287.55),
    "AMZN": (80, 131.20),
    "VOO": (38, 412.30),
    "JPM": (40, 151.75),
    "COST": (9, 561.40),
}
RETIREMENT = {
    "VTI": (96, 221.60),
    "SCHD": (420, 24.85),
    "BND": (180, 75.90),
    "NVDA": (110, 48.72),
    "LLY": (7, 588.00),
    "JNJ": (32, 157.35),
}
# symbol, expiry, strike, right, contracts, volatility, cost per share
OPTIONS = [
    ("NVDA", date(2027, 3, 19), 180, "call", 6, 0.46, 13.10),
    ("AAPL", date(2027, 1, 15), 230, "put", -4, 0.27, 6.45),
    ("MSFT", date(2027, 3, 19), 470, "call", 2, 0.24, 15.80),
    ("TSLA", date(2027, 1, 15), 260, "put", 3, 0.58, 12.75),
    ("AMD", date(2027, 3, 19), 175, "call", 2, 0.49, 9.60),
]
AMD_PRICE = 163.0  # never written to a file, so the sample shows an option with no share price


def cents(x: float) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"))


def money(x: Decimal) -> str:
    return f"-${-x:,.2f}" if x < 0 else f"${x:,.2f}"


def drifted(rng: random.Random) -> dict[str, Decimal]:
    return {s: cents(p * (1 + rng.gauss(0.006, 0.045))) for s, p in PRICES.items()}


def fidelity(on: date, prices: dict[str, Decimal], brokerage: dict, retirement: dict) -> str:
    out = [
        "Account Number,Account Name,Symbol,Description,Quantity,Last Price,Current Value,Cost Basis Total,Average Cost Basis,Type"
    ]

    def add(number: str, name: str, symbol: str, quantity: int, cost: float) -> None:
        price = prices[symbol]
        out.append(
            f'{number},{name},{symbol},,{quantity},{money(price)},"{money(price * quantity)}",'
            f'"{money(cents(cost) * quantity)}",{money(cents(cost))},Cash,'
        )

    out.append('Z00000001,Brokerage,SPAXX**,HELD IN MONEY MARKET,,,"$6,412.88",,,Cash,')
    for symbol, (quantity, cost) in brokerage.items():
        add("Z00000001", "Brokerage", symbol, quantity, cost)
    # Walmart: the quantity reflects a 3-for-1 split and the price does not.
    out.append(
        f'Z00000001,Brokerage,WMT,WALMART INC,60,{money(prices["WMT"] * 3)},"{money(prices["WMT"] * 60)}","$3,120.00",$52.00,Cash,'
    )
    for symbol, (quantity, cost) in retirement.items():
        add("200000002", "Retirement", symbol, quantity, cost)
    out.append(
        '200000002,Retirement,91282CJN2,US TREASURY NOTE 4.375% 11/30/2028,10000,$100.42,"$10,042.00","$9,987.50",$99.88,Cash,'
    )
    out += [
        "",
        f'"Date downloaded {on:%m/%d/%Y} 4:32 p.m. ET"',
        '"Sample file. Every holding and price in it is made up."',
    ]
    return "\n".join(out) + "\n"


def schwab(on: date, prices: dict[str, Decimal], options: list, short: int) -> str:
    out = [
        f'"Positions for account Options ...003 as of 04:35 PM ET, {on:%m/%d/%Y}"',
        "",
        '"Symbol","Description","Qty (Quantity)","Price","Mkt Val (Market Value)","Cost Basis","Security Type"',
    ]
    spots = prices | {"AMD": cents(AMD_PRICE)}
    for symbol, expiry, strike, right, contracts, vol, cost in options:
        fair = black_scholes.value(right, spots[symbol], Decimal(strike), (expiry - on).days, RATE, Decimal(str(vol)))
        price = cents(float(fair))
        name = f"{symbol} {expiry:%m/%d/%Y} {strike:.2f} {right[0].upper()}"
        value, basis = price * contracts * 100, cents(cost) * abs(contracts) * 100
        out.append(
            f'"{name}","{right.upper()} {symbol}","{contracts}","{price}","{money(value)}","{money(basis)}","Option"'
        )
    out.append(
        f'"TSLA","TESLA INC","{short}","{prices["TSLA"]}","{money(prices["TSLA"] * short)}","$7,804.50","Equity"'
    )
    out.append('"Cash & Cash Investments","--","--","--","$21,880.14","--","Cash and Money Market"')
    out.append('"Account Total","--","--","--","--","--","--"')
    return "\n".join(out) + "\n"


TRADES = """Date,Action,Symbol,Quantity,Price
2026-03-09,Buy,PLTR,150,61.20
2026-04-14,Buy,XOM,90,104.35
2026-05-06,Buy,PLTR,60,78.90
2026-06-22,Buy,GE,30,219.10
2026-07-15,Dividend,XOM,,
2026-08-03,Sell,PLTR,85,96.45
2026-09-17,Buy,SNOW,40,171.60
2026-10-28,Sell,XOM,30,117.80
2026-12-08,Sell short,SNOW,75,186.20
2026-12-18,Buy,GE,12,247.55
"""


def main() -> None:
    rng = random.Random(20261222)
    OUT.mkdir(parents=True, exist_ok=True)
    now = {s: cents(p) for s, p in PRICES.items()}
    then = drifted(rng)
    before_b = BROKERAGE | {"AAPL": (150, 142.10), "JPM": (25, 144.20)}
    before_r = RETIREMENT | {"NVDA": (110, 48.72), "VTI": (90, 215.10)}
    before_o = [o if o[0] != "NVDA" else (*o[:4], 2, *o[5:]) for o in OPTIONS if o[0] != "TSLA"]
    files = {
        "fidelity-2026-11-30.csv": fidelity(NOVEMBER, then, before_b, before_r),
        "fidelity-2026-12-22.csv": fidelity(DECEMBER, now, BROKERAGE, RETIREMENT),
        "schwab-2026-11-30.csv": schwab(NOVEMBER, then, before_o, -10),
        "schwab-2026-12-22.csv": schwab(DECEMBER, now, OPTIONS, -25),
        "trades-2026.csv": TRADES,
    }
    for name, text in files.items():
        (OUT / name).write_text(text)
        print(name, len(text.splitlines()), "lines")


if __name__ == "__main__":
    main()
