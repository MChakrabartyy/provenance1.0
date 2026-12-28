"""The limits that keep a flood from using up the host, the database or other people's services."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, update

from tests.conftest import PASSWORD
from tests.test_assistant import address, use  # noqa: F401  (address is a fixture)
from unsum import config, guard, security
from unsum import tables as t
from unsum.api import accounts, writing
from unsum.config import Settings
from unsum.main import create_app

ASK = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
ACCEPT = {"Accept": "application/json, text/event-stream"}
FILE = {"filename": "a.csv", "text": "Symbol,Quantity,Price\nAAPL,10,200\n", "as_of": "2026-12-22"}


@pytest.fixture
def proxied():
    with TestClient(create_app(Settings(None, None, False, None, visitor_header="CF-Connecting-IP"))) as client:
        yield client


@pytest.fixture
def statements(app):
    """Everything asked of the database from here on."""
    seen = []
    event.listen(app.state.engine, "before_cursor_execute", lambda *a: seen.append(a[2]))
    event.listen(app.state.engine, "checkout", lambda *_: seen.append("connected"))
    return seen


@pytest.mark.parametrize(
    ("kind", "method", "path", "body"),
    [
        ("read", "GET", "/api/sample/overview", None),
        ("read", "GET", "/api/health", None),
        ("read", "GET", "/api/rates", None),
        ("history", "GET", "/api/sample/history", None),
        ("read", "POST", "/api/sample/scenario", {"market": "-0.2"}),
        ("mcp", "POST", "/mcp", ASK),
        ("files", "POST", "/api/book/imports", FILE),
        ("files", "POST", "/api/book/imports/preview", FILE),
        ("files", "POST", "/api/book/refresh", None),
        ("auth", "POST", "/api/auth/login", {"email": "a@example.com", "password": "x"}),
        ("auth", "POST", "/api/auth/signup", {"email": "a@example.com", "password": PASSWORD}),
    ],
)
def test_every_kind_of_request_has_a_limit_for_each_visitor(monkeypatch, kind, method, path, body):
    limits = dict(guard.PER_MINUTE) | {kind: 3}
    settings = Settings(None, None, False, None, visitor_header="CF-Connecting-IP", per_minute=limits)
    with TestClient(create_app(settings)) as client:

        def send(who):
            return client.request(method, path, json=body, headers=ACCEPT | {"CF-Connecting-IP": who})

        assert 429 not in [send("203.0.113.1").status_code for _ in range(3)]
        refused = send("203.0.113.1")
        assert refused.status_code == 429 and 1 <= int(refused.headers["retry-after"]) <= 60
        assert send("203.0.113.2").status_code != 429


def test_an_ordinary_visit_is_never_refused(proxied):
    for _ in range(8):
        for path in ("overview", "history", "positions", "limits", "held", "imports"):
            assert proxied.get(f"/api/sample/{path}").status_code == 200


def test_the_limit_starts_again_after_a_minute(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(guard.time, "monotonic", lambda: clock[0])
    window = guard.Window(60)
    assert [window.add("read", "a") for _ in range(3)] == [1, 2, 3]
    clock[0] += 60
    assert window.add("read", "a") == 1


def test_counting_visitors_cannot_fill_the_memory(monkeypatch):
    monkeypatch.setattr(guard, "MOST_VISITORS", 5)
    window = guard.Window(60)
    for n in range(100):
        window.add("read", str(n))
    assert len(window.counts) == 6


@pytest.mark.parametrize(
    ("header", "sent", "expected"),
    [
        (None, "203.0.113.9", "198.51.100.1"),
        ("CF-Connecting-IP", "203.0.113.9", "203.0.113.9"),
        ("CF-Connecting-IP", "2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
        ("CF-Connecting-IP", "::ffff:203.0.113.9", "203.0.113.9"),
        ("CF-Connecting-IP", "203.0.113.9, 10.0.0.1", "198.51.100.1"),
        ("CF-Connecting-IP", "nonsense", "198.51.100.1"),
    ],
)
def test_whose_request_it_is(header, sent, expected):
    scope = {"type": "http", "headers": [(b"cf-connecting-ip", sent.encode())], "client": ("198.51.100.1", 1)}
    assert guard.visitor(scope, header) == expected


def test_a_header_visitors_can_write_in_is_refused_at_the_start(monkeypatch):
    monkeypatch.setenv("UNSUM_VISITOR_HEADER", "X-Forwarded-For")
    with pytest.raises(ValueError, match="visitors can write"):
        config.load()


def test_requests_that_are_too_large_are_refused(proxied):
    large = "x" * (guard.SMALL + 1)
    assert proxied.post("/api/auth/login", content=large).status_code == 413
    assert proxied.post("/mcp", content=large).status_code == 413
    pieces = (b"x" * 1024 for _ in range(100))  # sent without saying how long it is
    assert proxied.post("/api/sample/scenario", content=pieces).status_code == 413
    assert proxied.post("/api/book/imports", content="x" * (guard.FILE + 1)).status_code == 413


def test_strangers_and_made_up_tokens_do_not_reach_the_database(app, statements):
    client = TestClient(app)
    assert client.get("/api/book/overview").status_code == 401
    assert client.post("/api/book/imports", json=FILE).status_code == 401
    assert client.get("/api/book/overview", headers={"Authorization": "Bearer guess"}).status_code == 401
    assert statements == []


def test_guessing_tokens_stops_reaching_the_database(app, statements):
    client = TestClient(app)
    codes = []
    for n in range(guard.BAD_TOKENS + 5):
        guess = f"unsum_{n:043d}"
        codes.append(client.get("/api/book/overview", headers={"Authorization": f"Bearer {guess}"}).status_code)
    assert codes == [401] * guard.BAD_TOKENS + [429] * 5
    statements.clear()
    client.get("/api/book/overview", headers={"Authorization": f"Bearer unsum_{99:043d}"})
    assert statements == []


def test_guessing_tokens_through_the_assistant_is_stopped_too(address):  # noqa: F811
    calls = [("portfolio_overview", {})] * (guard.BAD_TOKENS + 1)
    answers = use(address, *calls, token=f"unsum_{0:043d}")
    assert "not valid" in answers[0].content[0].text
    assert "Too many attempts" in answers[-1].content[0].text


def test_the_mark_for_inside_requests_cannot_be_sent_from_outside(monkeypatch):
    settings = Settings(None, None, False, None, per_minute=dict(guard.PER_MINUTE) | {"read": 2})
    with TestClient(create_app(settings)) as client:
        codes = [
            client.get("/api/health", headers={guard.INSIDE: "1", guard.VISITOR: str(n)}).status_code for n in range(4)
        ]
    assert codes == [200, 200, 429, 429]


def test_one_request_cannot_carry_many_tool_calls(proxied):
    call = ASK | {"method": "tools/call", "params": {"name": "portfolio_overview", "arguments": {}}}
    assert proxied.post("/mcp", json=[call] * 50, headers=ACCEPT).status_code == 400


# ---- limits kept in the database ----


def test_new_accounts_have_a_daily_total(app, person, monkeypatch):
    monkeypatch.setattr(accounts, "NEW_ACCOUNTS_A_DAY", 2)
    first = person("a@example.com")
    first.post("/api/auth/delete", json={"password": PASSWORD}).raise_for_status()
    person("b@example.com")
    refused = TestClient(app).post("/api/auth/signup", json={"email": "c@example.com", "password": PASSWORD})
    assert refused.status_code == 429 and "today" in refused.json()["detail"]
    assert TestClient(app).post("/api/auth/login", json={"email": "b@example.com", "password": PASSWORD}).is_success


def test_new_accounts_have_a_daily_total_from_one_place(app, person, monkeypatch):
    monkeypatch.setattr(accounts, "NEW_ACCOUNTS_A_DAY_FROM_ONE_PLACE", 1)
    person("a@example.com")
    refused = TestClient(app).post("/api/auth/signup", json={"email": "b@example.com", "password": PASSWORD})
    assert refused.status_code == 429


def test_imports_have_an_hourly_limit_for_each_person(person, monkeypatch):
    monkeypatch.setattr(writing, "IMPORTS_AN_HOUR", 1)
    ada, bob = person("ada@example.com"), person("bob@example.com")
    again = FILE | {"as_of": "2026-12-21"}
    assert ada.post("/api/book/imports", json=FILE).status_code == 201
    assert ada.post("/api/book/imports", json=again).status_code == 429
    assert bob.post("/api/book/imports", json=FILE).status_code == 201


def test_imports_stop_before_the_database_is_full(person, monkeypatch):
    monkeypatch.setattr(writing, "ROWS_FOR_NEW_ACCOUNTS", 1)
    ada, bob = person("ada@example.com"), person("bob@example.com")
    assert ada.post("/api/book/imports", json=FILE).status_code == 201
    assert bob.post("/api/book/imports", json=FILE).status_code == 503
    assert ada.get("/api/book/overview").json()["empty"] is False


def test_accounts_older_than_a_week_have_room_that_new_ones_cannot_take(app, person, monkeypatch):
    monkeypatch.setattr(writing, "ROWS_FOR_NEW_ACCOUNTS", 1)
    ada, bob = person("ada@example.com"), person("bob@example.com")
    assert bob.post("/api/book/imports", json=FILE).status_code == 201
    assert ada.post("/api/book/imports", json=FILE).status_code == 503
    with app.state.engine.begin() as conn:
        joined = security.now() - timedelta(days=8)
        conn.execute(update(t.users).where(t.users.c.email == "ada@example.com").values(created_at=joined))
    assert ada.post("/api/book/imports", json=FILE).status_code == 201


def test_more_accounts_do_not_give_one_place_more_room(person, monkeypatch):
    monkeypatch.setattr(writing, "BLOCK", 2)
    monkeypatch.setattr(writing, "BLOCKS_A_DAY_FROM_ONE_PLACE", 3)
    ada, bob = person("ada@example.com"), person("bob@example.com")
    three = FILE | {"text": "Symbol,Quantity,Price\nAAPL,10,200\nMSFT,1,400\nXOM,5,100\n"}
    assert ada.post("/api/book/imports", json=three).status_code == 201
    assert bob.post("/api/book/imports", json=three).status_code == 429
    assert bob.post("/api/book/imports", json=FILE).status_code == 201
    assert ada.post("/api/book/imports", json=FILE).status_code == 429


def test_refreshing_has_a_limit_for_each_person_and_for_everyone(person, web, monkeypatch):
    monkeypatch.setattr(writing, "REFRESHES_AN_HOUR", 1)
    monkeypatch.setattr(writing, "REFRESHES_A_DAY_IN_ALL", 2)
    ada, bob, cy = (person(f"{name}@example.com") for name in ("ada", "bob", "cy"))
    assert ada.post("/api/book/refresh").status_code == 200
    assert ada.post("/api/book/refresh").status_code == 429
    assert bob.post("/api/book/refresh").status_code == 200
    asked = []
    web.answer = lambda request: asked.append(request)
    assert cy.post("/api/book/refresh").status_code == 429
    assert asked == []


def test_prices_and_sectors_cannot_pile_up(person, monkeypatch):
    monkeypatch.setattr(writing, "MAX_PRICES", 1)
    monkeypatch.setattr(writing, "MAX_SECTORS", 1)
    ada = person("ada@example.com")
    ada.post("/api/book/imports", json=FILE).raise_for_status()
    assert ada.put("/api/book/prices", json={"symbol": "AAPL", "price": "1"}).status_code == 204
    assert ada.put("/api/book/prices", json={"symbol": "TSLA", "price": "1"}).status_code == 409
    assert ada.put("/api/book/sectors/AAPL", json={"sector": "Energy"}).status_code == 204
    assert ada.put("/api/book/sectors/TSLA", json={"sector": "Energy"}).status_code == 409


def test_a_stolen_session_cannot_be_used_to_guess_the_password(person):
    ada = person("ada@example.com")
    codes = [ada.post("/api/auth/delete", json={"password": f"guess {n}"}).status_code for n in range(12)]
    assert codes == [403] * 10 + [429] * 2
    assert ada.post("/api/auth/recovery-code", json={"password": PASSWORD}).status_code == 429
