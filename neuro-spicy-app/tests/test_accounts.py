import os
import sqlite3
import time

import pytest

import accounts
import api
import db

PUBLIC = {"/api/health", "/api/auth/me", "/api/auth/signup", "/api/auth/login", "/api/auth/logout"}


def api_routes():
    spec = api.app.openapi()["paths"]
    return [(m.upper(), p) for p, ops in spec.items() if p.startswith("/api/") and p not in PUBLIC for m in ops]


def test_every_data_route_requires_login(anonymous):
    c = anonymous()
    routes = api_routes()
    assert len(routes) > 25
    for method, path in routes:
        url = path.replace("{med_id}", "0").replace("{food_id}", "x").replace("{event_id}", "x").replace("{item_id}", "1")
        assert c.request(method, url, json={}, headers={"X-Account": "1"}).status_code == 401, (method, path)


def test_data_comes_back_after_logging_in_again(client, anonymous):
    client.post("/api/meals", json={"name": "Toast"})
    client.put("/api/settings", json={"user_name": "Sam"})
    client.put("/api/capacity", json={"spoons_count": 4})
    old_cookie = client.cookies[api.SESSION_COOKIE]
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/meals/today").status_code == 401
    # The old cookie is dead on the server too, not just cleared in the browser
    assert accounts.session_user(old_cookie) is None

    c = anonymous()
    user = c.post("/api/auth/login", json={"username": "SAM", "password": "correct horse"}).json()["user"]
    c.headers["X-Account"] = str(user["id"])
    assert c.get("/api/auth/me").json()["user"] == {"id": user["id"], "username": "sam"}
    assert [m["name"] for m in c.get("/api/meals/today").json()] == ["Toast"]
    assert c.get("/api/settings").json()["user_name"] == "Sam"
    assert c.get("/api/capacity").json()["spoons_count"] == 4


def test_accounts_cannot_see_or_change_each_others_data(sign_up, monkeypatch):
    import assistant

    monkeypatch.setattr(assistant, "generate", lambda sys_p, *_: sys_p)
    a, b = sign_up("alice"), sign_up("bob")
    a.put("/api/settings", json={"user_name": "Alice"})
    a.put("/api/capacity", json={"spoons_count": 3})
    a.post("/api/meals/water")
    a.post("/api/activities", json={"name": "Walk"})
    a.post("/api/medications", json={"name": "MedA"})
    a.post("/api/medications/1/taken")
    milk = a.post("/api/shopping", json={"item": "Milk"}).json()
    food = a.post("/api/safe-foods", json={"name": "SecretFood"}).json()
    event = a.post("/api/calendar/events", json={"title": "Private", "start": "2026-11-10", "end": "2026-11-11"}).json()
    assert len(a.get("/api/calendar/events").json()) == 4

    assert b.get("/api/settings").json()["user_name"] == ""
    cap = b.get("/api/capacity").json()
    assert (cap["spoons_count"], cap["water_count"]) == (12, 0)
    for path in ("meals/today", "activities/today", "medications", "shopping", "calendar/events"):
        assert b.get(f"/api/{path}").json() == [], path
    assert len(b.get("/api/safe-foods").json()) == 3  # own defaults, same ids as Alice's
    assert "SecretFood" not in b.post("/api/assistant", json={"mode": "food"}).json()["response"]
    assert "SecretFood" in a.post("/api/assistant", json={"mode": "food"}).json()["response"]

    assert b.delete(f"/api/safe-foods/{food['id']}").status_code == 404
    assert b.put(f"/api/safe-foods/{food['id']}", json={"name": "x"}).status_code == 404
    assert b.put(f"/api/calendar/events/{event['id']}", json={"title": "x"}).status_code == 404
    assert b.delete(f"/api/calendar/events/{event['id']}").status_code == 404
    for call in (b.post("/api/medications/1/taken"), b.post("/api/medications/1/reset"), b.delete("/api/medications/1")):
        assert call.status_code == 404
    assert b.patch(f"/api/shopping/{milk['id']}", json={"bought": True}).status_code == 404
    assert b.delete(f"/api/shopping/{milk['id']}").status_code == 404
    b.post("/api/shopping/clear-bought")
    b.post("/api/calendar/clean-stale")
    b.delete("/api/safe-foods/food_greek_yogurt")  # an id both accounts have
    b.put("/api/safe-foods/food_apple_pb", json={"name": "changed"})
    assert a.get("/api/shopping").json()[0]["item"] == "Milk"
    assert len(a.get("/api/calendar/events").json()) == 4
    names = [f["name"] for f in a.get("/api/safe-foods").json()]
    assert "Greek Yogurt" in names and "changed" not in names


def test_tab_left_open_on_another_account_is_rejected(sign_up):
    a, b = sign_up("alice"), sign_up("bob")
    stale = a.headers["X-Account"]
    b.headers["X-Account"] = stale
    assert b.put("/api/settings", json={"user_name": "oops"}).status_code == 401
    del b.headers["X-Account"]
    assert b.post("/api/meals/water").status_code == 401


def test_first_account_takes_over_existing_data_and_later_ones_do_not(data_dir, anonymous, sign_up):
    (data_dir / "widget_settings.json").write_text('{"user_name": "Callista"}')
    (data_dir / "shopping_list.json").write_text('[{"item": "Milk", "category": "Dairy", "bought": false}]')
    assert anonymous().get("/api/auth/me").json() == {
        "user": None, "first_account": True, "signup_allowed": True, "setup_code_required": False}
    a = sign_up("alice")
    assert a.get("/api/settings").json()["user_name"] == "Callista"
    assert len(a.get("/api/shopping").json()) == 1
    assert anonymous().get("/api/auth/me").json()["first_account"] is False
    b = sign_up("bob", display_name=" Bob ")
    assert b.get("/api/settings").json()["user_name"] == "Bob"
    assert b.get("/api/shopping").json() == []


@pytest.mark.parametrize("username,password,status", [
    ("ab", "long enough", 422), ("has space", "long enough", 422), ("sam2", "short", 422),
    ("sam2", "x" * 129, 422), ("SAM", "long enough", 409)])
def test_sign_up_rejections(client, anonymous, username, password, status):
    r = anonymous().post("/api/auth/signup", json={"username": username, "password": password})
    assert r.status_code == status and isinstance(r.json()["detail"], str)
    assert api.SESSION_COOKIE not in r.cookies


def test_wrong_password_and_unknown_user_look_the_same(client, anonymous):
    c = anonymous()
    wrong = c.post("/api/auth/login", json={"username": "sam", "password": "nope"})
    unknown = c.post("/api/auth/login", json={"username": "nobody", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_unclaimed_account_cannot_be_logged_in_to(anonymous):
    for name in ("", "None", "null"):
        assert anonymous().post("/api/auth/login", json={"username": name, "password": ""}).status_code == 401


def test_repeated_failures_are_throttled(client, anonymous, monkeypatch):
    c = anonymous()
    for _ in range(accounts.MAX_FAILURES):
        assert c.post("/api/auth/login", json={"username": "sam", "password": "nope"}).status_code == 401
    good = {"username": "Sam", "password": "correct horse"}
    assert c.post("/api/auth/login", json=good).status_code == 429
    later = time.monotonic() + accounts.FAILURE_WINDOW_SECONDS + 1
    monkeypatch.setattr(accounts.time, "monotonic", lambda: later)
    assert c.post("/api/auth/login", json=good).status_code == 200


def test_failures_from_one_address_do_not_lock_out_another(client, anonymous):
    attacker, owner = anonymous("10.0.0.1"), anonymous("10.0.0.2")
    for _ in range(accounts.MAX_FAILURES + 1):
        r = attacker.post("/api/auth/login", json={"username": "sam", "password": "nope"})
    assert r.status_code == 429
    assert owner.post("/api/auth/login", json={"username": "sam", "password": "correct horse"}).status_code == 200


def test_guessing_one_account_from_many_addresses_is_throttled(client, anonymous, monkeypatch):
    monkeypatch.setattr(accounts, "MAX_ACCOUNT_FAILURES", 3)
    codes = [anonymous(f"10.0.0.{i}").post("/api/auth/login", json={"username": "sam", "password": "nope"}).status_code
             for i in range(4)]
    assert codes == [401, 401, 401, 429]


def test_old_failures_are_forgotten(client, anonymous, monkeypatch):
    for i in range(5):
        anonymous().post("/api/auth/login", json={"username": f"u{i}", "password": "nope"})
    later = time.monotonic() + accounts.FAILURE_WINDOW_SECONDS + 1
    monkeypatch.setattr(accounts.time, "monotonic", lambda: later)
    anonymous().post("/api/auth/login", json={"username": "one-more", "password": "nope"})
    assert len(accounts._login_attempts.entries) <= 2


def test_sign_ups_are_throttled(anonymous, monkeypatch):
    monkeypatch.setattr(accounts, "MAX_SIGNUPS", 2)
    codes = [anonymous().post("/api/auth/signup", json={"username": f"user{i}", "password": "correct horse"}).status_code
             for i in range(3)]
    assert codes == [201, 201, 429]


def test_password_hashing_gives_up_when_too_busy(client, anonymous, monkeypatch):
    monkeypatch.setattr(accounts, "HASH_WAIT_SECONDS", 0.01)
    for _ in range(accounts.MAX_HASHES):
        accounts._hash_slots.acquire()
    try:
        r = anonymous().post("/api/auth/login", json={"username": "sam", "password": "correct horse"})
    finally:
        accounts._hash_slots.release(accounts.MAX_HASHES)
    assert r.status_code == 503


def test_sign_up_can_be_turned_off(client, anonymous, monkeypatch):
    monkeypatch.setattr(accounts, "ALLOW_SIGNUP", False)
    assert anonymous().get("/api/auth/me").json()["signup_allowed"] is False
    r = anonymous().post("/api/auth/signup", json={"username": "bob", "password": "correct horse"})
    assert r.status_code == 403


def test_setup_code_protects_the_first_account_only(anonymous, monkeypatch):
    monkeypatch.setattr(accounts, "SETUP_CODE", "let-me-in")
    body = {"username": "alice", "password": "correct horse"}
    assert anonymous().get("/api/auth/me").json()["setup_code_required"] is True
    assert anonymous().post("/api/auth/signup", json=body).status_code == 403
    assert anonymous().post("/api/auth/signup", json={**body, "setup_code": "wrong"}).status_code == 403
    assert anonymous().post("/api/auth/signup", json={**body, "setup_code": "let-me-in"}).status_code == 201
    assert anonymous().get("/api/auth/me").json()["setup_code_required"] is False
    assert anonymous().post("/api/auth/signup", json={**body, "username": "bob"}).status_code == 201


@pytest.mark.parametrize("setting,scheme,secure", [
    ("auto", "http", False), ("auto", "https", True), ("true", "http", True), ("false", "https", False)])
def test_secure_cookie_setting(anonymous, monkeypatch, setting, scheme, secure):
    monkeypatch.setattr(api, "COOKIE_SECURE", setting)
    c = anonymous()
    c.base_url = f"{scheme}://testserver"
    r = c.post("/api/auth/signup", json={"username": "sam", "password": "correct horse"})
    assert ("secure" in r.headers["set-cookie"].lower()) is secure
    assert ("secure" in c.post("/api/auth/logout").headers["set-cookie"].lower()) is secure


def test_secrets_are_not_stored_in_the_clear(client, data_dir, rows):
    token = client.cookies[api.SESSION_COOKIE]
    dump = str(rows("SELECT * FROM users")) + str(rows("SELECT * FROM sessions"))
    assert "correct horse" not in dump and token not in dump


def test_cookie_flags_and_no_caching(anonymous):
    r = anonymous().post("/api/auth/signup", json={"username": "sam", "password": "correct horse"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert r.headers["cache-control"] == "no-store"


def test_expired_session(client):
    with db.transaction() as conn:
        conn.execute("UPDATE sessions SET expires_at = 1")
    assert client.get("/api/settings").status_code == 401


def test_reset_password_logs_out_everywhere(client, anonymous):
    accounts.reset_password("sam", "a new password")
    assert client.get("/api/settings").status_code == 401
    c = anonymous()
    assert c.post("/api/auth/login", json={"username": "sam", "password": "correct horse"}).status_code == 401
    assert c.post("/api/auth/login", json={"username": "sam", "password": "a new password"}).status_code == 200


def test_version_1_database_is_migrated_to_the_first_account(data_dir, sign_up, rows):
    conn = sqlite3.connect(data_dir / db.DB_FILENAME)
    with open(os.path.join(os.path.dirname(__file__), "schema_v1.sql")) as f:
        conn.executescript(f.read())
    conn.executescript("""
        INSERT INTO app_settings VALUES ('user_name', '"Callista"');
        INSERT INTO daily_capacity VALUES ('2026-11-01', 5, 2, 0);
        INSERT INTO medications VALUES (7, 'MedA', '1', '8', NULL);
        INSERT INTO medication_doses VALUES (9, 7, 'MedA', '1', '2026-11-01T08:00:00', '2026-11-01', '8:00 AM', NULL);
        INSERT INTO safe_foods VALUES (1, '1.0', 'Rice', '', '', '', '', '', '', NULL);
        INSERT INTO calendar_events VALUES (1, 'x', 'Doctor', '2026-11-10', NULL, '2026-11-10', 0, NULL, NULL, NULL);
        PRAGMA user_version = 1;
    """)
    conn.close()
    a, b = sign_up("alice"), sign_up("bob")
    assert a.get("/api/settings").json()["user_name"] == "Callista"
    assert [f["name"] for f in a.get("/api/safe-foods").json()] == ["Rice"]
    assert a.get("/api/medications").json()[0]["taken"] is True
    assert [e["title"] for e in a.get("/api/calendar/events").json()] == ["Doctor"]
    assert b.get("/api/medications").json() == []
    assert rows("SELECT spoons_count FROM daily_capacity WHERE user_id = 1 AND date = '2026-11-01'")
    assert rows("PRAGMA foreign_key_check") == []
    # Same schema as a brand-new database
    fresh = sqlite3.connect(":memory:")
    fresh.executescript(db.SCHEMA)
    names = "SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name"
    assert [r["name"] for r in rows(names)] == [r[0] for r in fresh.execute(names)]
