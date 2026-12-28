from __future__ import annotations

import os
from datetime import date
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from unsum.config import Settings
from unsum.engine.types import Holding, Instrument, Price, SourceLine
from unsum.main import create_app

POSTGRES = os.environ.get("TEST_POSTGRES_URL")
PASSWORD = "a-long-test-phrase"


def stock(id: str, symbol: str, quantity, price=None, *, account="Main", cost=None, on=date(2026, 12, 22)) -> Holding:
    line = SourceLine(int(id.strip("rt") or 0), "file.csv", 2, f"{symbol},{quantity},{price}")
    quoted = None if price is None else Price(Decimal(str(price)), on, "file", line)
    average = None if cost is None else Decimal(str(cost))
    return Holding(
        id, account, Instrument(symbol, "stock"), Decimal(str(quantity)), quoted, average_cost=average, lines=(line,)
    )


def option(id: str, underlying: str, right: str, strike, expiry: date, quantity, price=None, **extra) -> Holding:
    made = stock(id, underlying, quantity, price, **extra)
    symbol = f"{underlying} {expiry} {strike} {right}"
    contract = Instrument(symbol, "option", underlying, expiry, Decimal(str(strike)), right, Decimal(100))
    return Holding(id, made.account, contract, made.quantity, made.price, made.average_cost, lines=made.lines)


def _offline(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("tests do not use the network", request=request)


@pytest.fixture(params=["sqlite", "postgres"] if POSTGRES else ["sqlite"])
def settings(request, tmp_path) -> Settings:
    url = f"sqlite:///{tmp_path}/test.db"
    if request.param == "postgres":
        url = POSTGRES
        engine = create_engine(url)
        with engine.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE"))
            conn.execute(text("CREATE SCHEMA public"))
        engine.dispose()
    return Settings(url, "test-secret", secure_cookies=False, sec_user_agent="test")


@pytest.fixture
def web():
    """Replace `web.answer` to script what outside services say."""

    class Web:
        answer = staticmethod(_offline)

    return Web()


@pytest.fixture
def app(settings, web):
    http = httpx.Client(transport=httpx.MockTransport(lambda request: web.answer(request)))
    app = create_app(settings, http)
    with TestClient(app):
        yield app


@pytest.fixture
def person(app):
    """Makes signed-up people, each with their own browser."""

    def make(email: str) -> TestClient:
        client = TestClient(app)
        made = client.post("/api/auth/signup", json={"email": email, "password": PASSWORD})
        assert made.status_code == 201, made.text
        client.recovery_code = made.json()["recovery_code"]
        return client

    return make
