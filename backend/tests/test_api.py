from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from tests.conftest import PASSWORD
from unsum.config import Settings
from unsum.main import create_app

HOLDINGS = "Symbol,Quantity,Price,Market Value\nAAPL,10,200,2000\nTSLA,-5,300,-1500\nWMT,60,292.05,5841\n"
TRADES = "Date,Action,Symbol,Quantity,Price\n2026-11-02,Buy,XOM,10,100\n2026-11-09,Sell,XOM,4,110\n"


def load(client, text=HOLDINGS, name="holdings.csv", as_of="2026-12-22", headers=None, **extra):
    body = {"filename": name, "text": text, "as_of": as_of, **extra}
    return client.post("/api/book/imports", json=body, headers=headers)


# ---- the sample needs no login or database ----


@pytest.fixture
def without_database():
    with TestClient(create_app(Settings(None, None, False, None))) as client:
        yield client


def test_the_sample_works_without_a_database(without_database):
    for path in (
        "overview",
        "history",
        "positions",
        "limits",
        "imports",
        "held",
        "unsorted",
        "imports/1/rows",
        "positions.csv",
    ):
        assert without_database.get(f"/api/sample/{path}").status_code == 200, path
    refused = without_database.post("/api/auth/login", json={"email": "a@example.com", "password": "x"})
    assert refused.status_code == 503
    assert without_database.get("/api/health").json() == {"ok": True, "accounts": False, "session": False}


def test_a_total_can_be_followed_down_to_the_line_in_the_file(without_database):
    total = without_database.get("/api/sample/working", params={"measure": "net"}).json()
    assert Decimal(total["value"]) == sum(Decimal(c["value"]) for c in total["children"])
    path, node = [], total
    while node["children"]:
        path.append(node["children"][0]["key"])
        node = without_database.get("/api/sample/working", params={"measure": "net", "path": path}).json()
    assert node["lines"][0]["file"].endswith(".csv")


def test_the_example_on_the_front_page_is_still_true(without_database):
    """frontend/src/pages/landing.tsx names this position and rounds these two amounts."""
    rows = without_database.get("/api/sample/positions").json()
    found = next(r for r in rows if r["symbol"] == "NVDA Mar 19 2027 180 call")
    assert (found["quantity"], found["value"], found["exposure"]) == ("6", "7560.00", "49326.38")


def test_the_history_ends_where_the_overview_is(without_database):
    points = without_database.get("/api/sample/history").json()
    overview = without_database.get("/api/sample/overview").json()
    assert [p["on"] for p in points] == overview["dates"]
    assert points[-1]["value"] == overview["figures"]["value"]
    assert sum(Decimal(a["value"]) for a in overview["accounts"]) == Decimal(points[-1]["value"])


def test_companies_have_names(without_database):
    rows = without_database.get("/api/sample/overview").json()["names"]
    assert all(row["title"] for row in rows)


def test_every_position_opens(without_database):
    for row in without_database.get("/api/sample/positions").json():
        found = without_database.get(f"/api/sample/positions/{row['id']}")
        assert found.status_code == 200
        assert found.json()["lines"]


def test_scenario_parts_add_up(without_database):
    shock = {"market": "-0.10", "sectors": {"Technology": "-0.25"}, "volatility": "0.10"}
    result = without_database.post("/api/sample/scenario", json=shock).json()
    assert Decimal(result["result"]) == sum(Decimal(n["result"]) for n in result["names"])


def test_changes_add_up(without_database):
    params = {"start": "2026-11-30", "end": "2026-12-22"}
    found = without_database.get("/api/sample/changes", params=params).json()
    moved = Decimal(found["net_after"]) - Decimal(found["net_before"])
    assert moved == Decimal(found["traded"]) + Decimal(found["market"]) + Decimal(found["not_compared"])


def test_the_sample_cannot_be_changed(without_database):
    assert without_database.post("/api/sample/imports", json={}).status_code == 405


# ---- accounts ----


def test_signing_up_logging_out_and_in(person):
    client = person("Ada@Example.com ")
    assert client.get("/api/auth/me").json()["email"] == "ada@example.com"
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    wrong = client.post("/api/auth/login", json={"email": "ada@example.com", "password": "not it"})
    assert wrong.status_code == 401
    right = client.post("/api/auth/login", json={"email": "ADA@example.com", "password": PASSWORD})
    assert right.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_password_guessing_is_slowed_down(person):
    client = person("ada@example.com")
    guess = {"email": "ada@example.com", "password": "wrong"}
    codes = [client.post("/api/auth/login", json=guess).status_code for _ in range(12)]
    assert codes[0] == 401
    assert codes[-1] == 429


def test_the_recovery_code_works_once_and_ends_other_sessions(app, person):
    client = person("ada@example.com")
    token = client.post("/api/auth/tokens", json={"name": "a thief's"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert TestClient(app).get("/api/book/overview", headers=headers).status_code == 200
    body = {"email": "ada@example.com", "code": client.recovery_code, "password": PASSWORD + "-new"}
    assert TestClient(app).post("/api/auth/recover", json=body).status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    assert TestClient(app).get("/api/book/overview", headers=headers).status_code == 401
    assert TestClient(app).post("/api/auth/recover", json=body).status_code == 401


def test_tokens_can_read_but_not_write(app, person):
    client = person("ada@example.com")
    load(client)
    token = client.post("/api/auth/tokens", json={"name": "script"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    script = TestClient(app)
    assert script.get("/api/book/overview", headers=headers).json()["empty"] is False
    assert load(script, as_of="2026-12-01", headers=headers).status_code == 401
    assert script.get("/api/book/export", headers=headers).status_code == 401


def test_requests_from_other_sites_cannot_change_anything(person):
    client = person("ada@example.com")
    assert load(client, headers={"Origin": "https://evil.example"}).status_code == 403
    assert load(client, headers={"Origin": "http://testserver"}).status_code == 201


def test_deleting_an_account_removes_everything(app, person):
    client = person("ada@example.com")
    load(client)
    assert client.post("/api/auth/delete", json={"password": "wrong"}).status_code == 403
    assert client.post("/api/auth/delete", json={"password": PASSWORD}).status_code == 204
    with app.state.engine.connect() as conn:
        for name in ("users", "sessions", "imports", "rows"):
            assert conn.exec_driver_sql(f"SELECT count(*) FROM {name}").scalar() == 0, name


# ---- one person's portfolio is never another's ----


def test_nobody_can_reach_someone_elses_things(person):
    ada, bob = person("ada@example.com"), person("bob@example.com")
    import_id = load(ada).json()["id"]
    row_id = ada.get("/api/book/held").json()[0]["id"]
    ada.put("/api/book/limits", json={"measure": "company", "percent": "20"})
    shock = {"name": "Crash", "shock": {"market": "-0.3"}}
    scenario_id = ada.post("/api/book/scenarios", json=shock).json()["id"]

    assert bob.get("/api/book/overview").json() == {"empty": True}
    assert bob.get("/api/book/imports").json() == []
    assert bob.get(f"/api/book/imports/{import_id}/rows").status_code == 404
    assert bob.delete(f"/api/book/imports/{import_id}").status_code == 404
    assert bob.patch(f"/api/book/rows/{row_id}", json={"accept_value": True}).status_code == 404
    assert bob.post(f"/api/book/rows/{row_id}/dismiss").status_code == 404
    bob.delete("/api/book/limits/company")
    bob.delete(f"/api/book/scenarios/{scenario_id}")
    assert len(ada.get("/api/book/limits").json()) == 1
    assert len(ada.get("/api/book/scenarios").json()) == 1
    theirs = bob.get("/api/book/export").json()
    assert all(theirs[k] == [] for k in ("imports", "rows", "limits", "scenarios"))


# ---- importing ----


def test_preview_and_import_agree(person):
    client = person("ada@example.com")
    body = {"filename": "holdings.csv", "text": HOLDINGS, "as_of": "2026-12-22"}
    before = client.post("/api/book/imports/preview", json=body).json()
    assert client.get("/api/book/imports").json() == []
    after = client.post("/api/book/imports", json=body).json()
    assert before["counts"] == after["counts"] == {"ok": 2, "held": 1}


def test_figures_after_an_import_and_a_correction(person):
    client = person("ada@example.com")
    load(client)
    seen = client.get("/api/book/overview").json()
    assert (seen["figures"]["net"], seen["held"]) == ("500.00", 1)
    row = client.get("/api/book/held").json()[0]
    bad = client.patch(f"/api/book/rows/{row['id']}", json={"fields": {"quantity": "61"}})
    assert bad.status_code == 422
    good = client.patch(f"/api/book/rows/{row['id']}", json={"fields": {"quantity": "20"}})
    assert good.status_code == 200
    seen = client.get("/api/book/overview").json()
    assert (seen["figures"]["net"], seen["held"]) == ("6341.00", 0)


def test_dismissing_and_restoring_a_row(person):
    client = person("ada@example.com")
    load(client)
    row = client.get("/api/book/held").json()[0]["id"]
    assert client.post(f"/api/book/rows/{row}/dismiss").status_code == 204
    assert client.get("/api/book/held").json() == []
    assert client.post(f"/api/book/rows/{row}/restore").status_code == 204
    assert len(client.get("/api/book/held").json()) == 1


def test_dismissing_every_row_of_the_newest_file_does_not_bring_back_the_older_one(person):
    client = person("ada@example.com")
    load(client, "Symbol,Quantity,Price\nAAPL,10,200\n", as_of="2026-11-30")
    load(client, "Symbol,Quantity,Price\nMSFT,ten,400\n")
    row = client.get("/api/book/held").json()[0]["id"]
    client.post(f"/api/book/rows/{row}/dismiss")
    assert client.get("/api/book/positions").json() == []
    assert client.get("/api/book/overview").json()["held"] == 0
    assert load(client, TRADES, "trades.csv").status_code == 409


def test_a_newer_file_replaces_the_older_one(person):
    client = person("ada@example.com")
    load(client, as_of="2026-11-30")
    load(client, "Symbol,Quantity,Price\nAAPL,1,100\n")
    assert client.get("/api/book/overview").json()["figures"]["net"] == "100.00"
    old = client.get("/api/book/overview", params={"as_of": "2026-11-30"}).json()
    assert old["figures"]["net"] == "500.00"


def test_the_same_file_is_not_imported_twice(person):
    client = person("ada@example.com")
    assert load(client).status_code == 201
    assert load(client).status_code == 409


def test_overlapping_trade_files_count_each_trade_once(person):
    client = person("ada@example.com")
    first = load(client, TRADES, "november.csv", "2026-11-30").json()["id"]
    second = load(client, TRADES + "2026-12-01,Buy,XOM,5,105\n", "all.csv")
    assert second.json()["counts"] == {"duplicate": 2, "ok": 1}
    assert client.get("/api/book/positions").json()[0]["quantity"] == "11"
    client.delete(f"/api/book/imports/{first}")
    assert client.get("/api/book/positions").json()[0]["quantity"] == "11"


@pytest.mark.parametrize(
    "lines",
    [
        ["2026-11-02 15:00,Buy,XOM,1,120", "2026-11-02 12:00,Sell,XOM,1,110", "2026-11-02 09:00,Buy,XOM,1,100"],
        [
            "2026-11-03,Buy,CVX,1,50",
            "2026-11-02,Buy,XOM,1,120",
            "2026-11-02,Sell,XOM,1,110",
            "2026-11-02,Buy,XOM,1,100",
        ],
        [
            "2026-11-02,Buy,XOM,1,100",
            "2026-11-02,Sell,XOM,1,110",
            "2026-11-02,Buy,XOM,1,120",
            "2026-11-03,Buy,CVX,1,50",
        ],
    ],
    ids=["with times", "newest first", "oldest first"],
)
def test_trades_on_one_day_are_replayed_in_the_order_they_happened(person, lines):
    client = person("ada@example.com")
    load(client, "Date,Action,Symbol,Quantity,Price\n" + "\n".join(lines) + "\n", "trades.csv")
    [held] = [p for p in client.get("/api/book/positions").json() if p["symbol"] == "XOM"]
    assert (held["quantity"], float(held["price"]), float(held["gain"])) == ("1", 120, 0)
    detail = client.get(f"/api/book/positions/{held['id']}").json()
    assert float(detail["realized"]) == 10


UNCLEAR = "Date,Action,Symbol,Quantity,Price\n2026-11-02,Buy,XOM,ten,100\n"
CLEAR = UNCLEAR.replace("ten", "10")


def correct(client) -> dict:
    row = client.get("/api/book/held").json()[0]["id"]
    return client.patch(f"/api/book/rows/{row}", json={"fields": {"quantity": "10"}}).json()


def owned(client) -> list[str]:
    return [p["quantity"] for p in client.get("/api/book/positions").json()]


def test_a_corrected_trade_is_recognised_in_a_later_file(person):
    client = person("ada@example.com")
    first = load(client, UNCLEAR, "first.csv").json()["id"]
    assert correct(client)["status"] == "ok"
    assert load(client, CLEAR, "second.csv").json()["counts"] == {"duplicate": 1}
    assert owned(client) == ["10"]
    client.delete(f"/api/book/imports/{first}")
    assert owned(client) == ["10"]


def test_correcting_a_trade_that_another_file_already_has(person):
    client = person("ada@example.com")
    load(client, UNCLEAR, "first.csv")
    second = load(client, CLEAR, "second.csv").json()["id"]
    fixed = correct(client)
    assert (fixed["status"], fixed["reason"]) == ("duplicate", "Already imported from second.csv")
    assert owned(client) == ["10"]
    client.delete(f"/api/book/imports/{second}")
    assert owned(client) == ["10"]


def test_a_corrected_trade_can_equal_another_in_its_own_file(person):
    client = person("ada@example.com")
    twice = UNCLEAR + "2026-11-02,Buy,XOM,10,100\n"
    load(client, twice, "first.csv")
    assert correct(client)["status"] == "ok"
    assert owned(client) == ["20"]
    assert load(client, twice.replace("ten", "10"), "second.csv").json()["counts"] == {"duplicate": 2}


def test_two_equal_trades_stay_two_when_one_is_corrected(person):
    client = person("ada@example.com")
    load(client, UNCLEAR, "first.csv")
    load(client, UNCLEAR + "2026-11-02,Buy,XOM,10,100\n", "second.csv")
    assert correct(client)["status"] == "ok"
    assert owned(client) == ["20"]


def test_a_copy_of_a_corrected_trade_is_not_lost_when_the_file_is_undone(person):
    client = person("ada@example.com")
    first = load(client, UNCLEAR, "first.csv").json()["id"]
    load(client, UNCLEAR + "2026-11-09,Buy,XOM,1,100\n", "second.csv")
    correct(client)
    client.delete(f"/api/book/imports/{first}")
    assert len(client.get("/api/book/held").json()) == 1


def test_an_account_is_positions_or_trades_not_both(person):
    client = person("ada@example.com")
    load(client)
    assert load(client, TRADES, "trades.csv").status_code == 409
    assert load(client, TRADES, "trades.csv", account="Other").status_code == 201


def test_undoing_an_import(person):
    client = person("ada@example.com")
    import_id = load(client).json()["id"]
    assert client.delete(f"/api/book/imports/{import_id}").status_code == 204
    assert client.get("/api/book/overview").json() == {"empty": True}


@pytest.mark.parametrize("text", ["hello", "\x00\x01", '"', ",,,\n,,,\n", "Symbol,Quantity\n", "Symbol\nAAPL\n"])
def test_bad_files_get_a_clear_refusal(person, text):
    found = load(person("ada@example.com"), text)
    assert found.status_code == 422
    assert isinstance(found.json()["detail"], str)


def test_exported_cells_cannot_run_as_formulas(person):
    client = person("ada@example.com")
    load(client, "Symbol,Quantity,Price\nAAPL,1,100\n", account="=HYPERLINK(1)")
    assert "'=HYPERLINK(1)" in client.get("/api/book/positions.csv").text


# ---- outside data ----


def test_a_price_can_be_entered_by_hand(person):
    client = person("ada@example.com")
    load(client, "Symbol,Quantity\nAAPL,10\n")
    assert client.get("/api/book/overview").json()["problems"][0]["code"] == "no_price"
    assert client.put("/api/book/prices", json={"symbol": "AAPL", "price": "150"}).status_code == 204
    assert client.get("/api/book/overview").json()["figures"]["net"] == "1500.00"


def treasury_says(on: str, percent: str = "3.60") -> str:
    return f"""<m:properties><d:NEW_DATE m:type="Edm.DateTime">{on}T00:00:00</d:NEW_DATE>
<d:BC_3MONTH m:type="Edm.Double">{percent}</d:BC_3MONTH></m:properties>"""


def answers(request: httpx.Request) -> httpx.Response:
    if request.url.host == "home.treasury.gov":
        return httpx.Response(200, text=treasury_says("2026-12-21") + treasury_says(str(date.today())))
    if request.url.path == "/files/company_tickers.json":
        return httpx.Response(200, json={"0": {"cik_str": 7, "ticker": "ZZZZ", "title": "Zed"}})
    if request.url.host == "data.sec.gov":
        return httpx.Response(200, json={"sic": "1311", "sicDescription": "Crude petroleum"})
    if request.headers.get("authorization") != "Token good-key":
        return httpx.Response(401)
    return httpx.Response(200, json=[{"date": "2026-12-22T00:00:00.000Z", "close": 12.5}])


def test_refresh_uses_each_source(person, web):
    web.answer = answers
    client = person("ada@example.com")
    load(client, "Symbol,Quantity,Price\nZZZZ,10,10\n", as_of="2026-12-21")
    client.patch("/api/book/preferences", json={"tiingo_key": "good-key"})
    report = client.post("/api/book/refresh").json()
    assert all(step["ok"] for step in report.values()), report
    row = client.get("/api/book/positions").json()[0]
    assert (row["sector"], row["price"], row["value"]) == ("Energy", "12.5", "125.00")


def test_refresh_reports_what_failed_and_keeps_the_rest(person, web):
    client = person("ada@example.com")
    load(client)
    report = client.post("/api/book/refresh").json()
    assert report["rates"]["ok"] is False
    assert "Tiingo key" in report["prices"]["detail"]
    web.answer = answers
    client.patch("/api/book/preferences", json={"tiingo_key": "bad-key"})
    assert "did not accept" in client.post("/api/book/refresh").json()["prices"]["detail"]
    assert client.get("/api/book/overview").json()["figures"]["net"] == "500.00"


def test_the_tiingo_key_is_sealed_and_never_sent_back(app, person):
    client = person("ada@example.com")
    client.patch("/api/book/preferences", json={"tiingo_key": "good-key"})
    assert client.get("/api/auth/me").json()["has_tiingo_key"] is True
    assert "good-key" not in json.dumps([client.get("/api/auth/me").json(), client.get("/api/book/export").json()])
    with app.state.engine.connect() as conn:
        assert "good-key" not in conn.exec_driver_sql("SELECT tiingo_key FROM users").scalar()


# ---- live Treasury rates ----

CALL = "Symbol,Quantity,Price\nAAPL,10,200\nAAPL 03/19/2027 200.00 C,1,12\n"


def rate_used(client) -> dict:
    position = next(p for p in client.get("/api/book/positions").json() if p["kind"] == "option")
    tree = client.get(f"/api/book/positions/{position['id']}").json()["working"]["exposure"]
    delta = next(c for c in tree["children"] if c["key"] == "delta")
    return next(c for c in delta["children"] if c["key"] == "rate")


def test_importing_options_brings_in_the_rate_for_that_date(person, web):
    web.answer = answers
    client = person("ada@example.com")
    assert load(client, CALL).status_code == 201
    used = rate_used(client)
    assert (Decimal(used["value"]), used["assumed"]) == (Decimal("0.036"), False)
    assert "Dec 21, 2026" in used["label"]


def test_an_import_works_when_the_treasury_does_not(person):
    client = person("ada@example.com")
    assert load(client, CALL).status_code == 201
    assert rate_used(client)["assumed"] is True


def test_live_rates_are_remembered_and_failures_are_not_hammered(app, web):
    asked = []

    def count(request):
        asked.append(request)
        return answers(request)

    client = TestClient(app)
    assert client.get("/api/rates").status_code == 502
    web.answer = count
    assert client.get("/api/rates").status_code == 502, "it waits a minute before asking again"
    assert asked == []
    app.state.treasury._failed.clear()
    for _ in range(3):
        assert client.get("/api/rates").json() == {
            "on": str(date.today()),
            "source": "home.treasury.gov",
            "rates": {"3M": "0.036"},
        }
    assert len(asked) == 1


# ---- serving the website ----


def test_one_address_serves_the_site_and_the_api(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app-1a2b.js").write_text("1")
    (tmp_path / "index.html").write_text("<title>Unsum</title>")
    (tmp_path / "icon.svg").write_text("<svg/>")
    with TestClient(create_app(Settings(None, None, False, None, site=tmp_path))) as client:
        for page in ("/", "/sample/positions", "/../../etc/passwd", "/%2e%2e/%2e%2e/etc/passwd"):
            shown = client.get(page)
            assert "Unsum" in shown.text, page
            assert "default-src 'self'" in shown.headers["content-security-policy"]
        assert client.get("/icon.svg").text == "<svg/>"
        assert "immutable" in client.get("/assets/app-1a2b.js").headers["cache-control"]
        assert client.get("/assets/gone.js").status_code == 404
        assert client.get("/api/nothing").json() == {"detail": "There is nothing at this address"}
        assert client.get("/api/sample/overview").json()["empty"] is False


def test_the_visitor_header_is_ignored_unless_the_host_sets_one(settings):
    """Otherwise anyone could dodge the limit on guesses by sending a new address each time."""
    with TestClient(create_app(settings)) as client:
        wrong = {"email": "ada@example.com", "password": "not the password"}
        codes = [
            client.post("/api/auth/login", json=wrong, headers={"X-Real-IP": f"10.0.0.{n}"}).status_code
            for n in range(30)
        ]
    assert codes[0] == 401 and codes[-1] == 429


def test_a_row_that_was_cut_short_can_be_completed(person):
    client = person("ada@example.com")
    load(client, "Date,Action,Symbol,Quantity,Price\n2026-11-02,Buy,XOM,10\n", "trades.csv")
    [row] = client.get("/api/book/held").json()
    assert row["fields"]["price"] == ""
    assert client.patch(f"/api/book/rows/{row['id']}", json={"fields": {"price": "100"}}).json()["status"] == "ok"
    assert owned(client) == ["10"]


def test_a_file_with_an_unknown_price_column_can_be_set_up_as_trades(person):
    client = person("ada@example.com")
    file = {"filename": "t.csv", "text": "Date,Action,Symbol,Quantity,Execution Rate\n2026-11-02,Buy,XOM,10,100\n"}
    assert client.post("/api/book/imports/preview", json=file).json()["kind"] == "positions"

    file["kind"] = "trades"
    seen = client.post("/api/book/imports/preview", json=file).json()
    assert (seen["kind"], seen["missing"], seen["rows"]) == ("trades", ["price"], [])
    assert seen["mapping"]["date"] == 0
    refused = client.post("/api/book/imports", json=file)
    assert (refused.status_code, refused.json()["detail"]) == (422, "Choose a column for: price")

    file["mapping"] = seen["mapping"] | {"price": 4}
    seen = client.post("/api/book/imports/preview", json=file).json()
    assert (seen["missing"], seen["counts"]) == ([], {"ok": 1})
    assert client.post("/api/book/imports", json=file).status_code == 201


def test_every_limit_reading_can_be_followed_down_to_the_line_in_the_file(without_database):
    found = without_database.get("/api/sample/limits").json()
    assert any(len(limit["readings"]) > 1 for limit in found)
    for limit in found:
        for reading in limit["readings"]:
            path, node = [], reading["working"]
            while node["children"] or node["hidden"]:
                if node["hidden"]:
                    asked = {"subject": reading["subject"], "path": path}
                    node = without_database.get(f"/api/sample/limits/{limit['measure']}/working", params=asked).json()
                path.append(node["children"][0]["key"])
                node = node["children"][0]
            assert node["lines"][0]["file"].endswith(".csv")
    missing = without_database.get("/api/sample/limits/company/working", params={"subject": "Nobody"})
    assert missing.status_code == 404


def test_nothing_is_reported_as_saved_before_it_is(app):
    def fail(_conn):
        raise RuntimeError("the database went away")

    client = TestClient(app, raise_server_exceptions=False)
    event.listen(app.state.engine, "commit", fail)
    answer = client.post("/api/auth/signup", json={"email": "ada@example.com", "password": PASSWORD})
    event.remove(app.state.engine, "commit", fail)
    assert answer.status_code == 500
    assert "set-cookie" not in answer.headers


def test_every_company_over_a_limit_is_listed(person):
    client = person("ada@example.com")
    load(client, "Symbol,Quantity,Price\n" + "".join(f"AB{c},10,100\n" for c in "CDEFGHJKLMNPQRS"))
    client.put("/api/book/limits", json={"measure": "company", "percent": "5"})
    [limit] = client.get("/api/book/limits").json()
    assert limit["measurable"]
    assert limit["over"] == len(limit["readings"]) == 15
    client.put("/api/book/limits", json={"measure": "company", "percent": "50"})
    [limit] = client.get("/api/book/limits").json()
    assert (limit["over"], len(limit["readings"])) == (0, 12)


def test_a_limit_is_not_called_met_when_there_is_no_net_worth_to_measure_it_by(person):
    client = person("ada@example.com")
    client.put("/api/book/limits", json={"measure": "gross", "percent": "50"})
    load(client, "Symbol,Quantity,Price\nAAPL,-10,100\n")
    [limit] = client.get("/api/book/limits").json()
    assert (limit["measurable"], limit["over"], limit["readings"]) == (False, 0, [])


def test_a_file_with_an_unknown_quantity_column_can_be_set_up(person):
    client = person("ada@example.com")
    text = "Report for Ada\nTicker,Position Size,Last Price\nAAPL,10,200\n"
    file = {"filename": "p.csv", "text": text, "as_of": "2026-12-22"}
    seen = client.post("/api/book/imports/preview", json=file).json()
    assert (seen["missing"], seen["headers"]) == (["quantity"], ["Ticker", "Position Size", "Last Price"])
    file["mapping"] = seen["mapping"] | {"quantity": 1}
    assert client.post("/api/book/imports", json=file).status_code == 201
    assert owned(client) == ["10"]


def test_the_start_page_shows_what_the_api_answers():
    """If this fails, run scripts/bake_sample.py."""
    from scripts.bake_sample import BAKED, made

    assert json.loads(BAKED.read_text()) == made()
