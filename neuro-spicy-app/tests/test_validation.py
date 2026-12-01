import json

import pytest

import api
from fastapi.testclient import TestClient


@pytest.mark.parametrize("path,body", [
    ("meals", {"name": "  "}), ("meals/suggestion", {"name": "  "}), ("activities", {"name": "  "}),
    ("medications", {"name": "  "}), ("safe-foods", {"name": "  "}), ("shopping", {"item": "  "}),
    ("meals", {"name": "x" * 201}), ("safe-foods", {"name": "x", "notes": "x" * 2001}),
    ("calendar/events", {"title": "  ", "start": "2026-11-10", "end": "2026-11-11"}),
    ("calendar/events", {"title": "x", "start": "soon", "end": "2026-11-11"}),
    ("calendar/events", {"title": "x", "start": "2026-13-10", "end": "2026-13-11"}),
    ("calendar/events", {"title": "x", "start": "2026-11-10T09:00:00Z", "end": "2026-11-10T10:00:00Z"}),
    ("calendar/events", {"title": "x", "start": "2026-11-10T10:00:00", "end": "2026-11-10T09:00:00"}),
    ("assistant", {"mode": "overwhelm", "text": "x" * 8001}),
])
def test_invalid_input_is_rejected(client, path, body):
    assert client.post(f"/api/{path}", json=body).status_code == 422


def test_names_are_stored_without_surrounding_spaces(client):
    assert client.post("/api/meals", json={"name": " Toast "}).json()["name"] == "Toast"
    assert client.post("/api/shopping", json={"item": " Milk "}).json()["item"] == "Milk"


@pytest.mark.parametrize("changes", [
    {"title": " "}, {"start": "soon"}, {"end": "2026-11-10T08:00:00"}, {"start": "2026-11-10T11:00:00"}])
def test_event_updates_must_leave_a_valid_event(client, changes):
    body = {"title": "Doctor", "start": "2026-11-10T09:00:00", "end": "2026-11-10T10:00:00"}
    event = client.post("/api/calendar/events", json=body).json()
    assert client.put(f"/api/calendar/events/{event['id']}", json=changes).status_code == 422
    assert client.get("/api/calendar/events").json() == [event]


@pytest.mark.parametrize("changes", [
    {"user_name": "x" * 101}, {"colors": {"meal": {"bg": "url(https://example.com)"}}}])
def test_invalid_settings_are_rejected(client, changes):
    assert client.put("/api/settings", json=changes).status_code == 422


def test_layout_values_are_bounded(client):
    layout = client.get("/api/settings").json()["layout"]
    layout[0]["w"] = 13
    assert client.put("/api/settings", json={"layout": layout}).status_code == 422


def test_unusable_imported_colors_fall_back_to_the_defaults(data_dir, sign_up):
    (data_dir / "widget_settings.json").write_text(json.dumps({"colors": {"meal": {"bg": "nope", "text": "#123456"}}}))
    client = sign_up()
    colors = client.get("/api/settings").json()["colors"]
    assert colors["meal"] == {"bg": "#cb8bf5", "text": "#123456"}
    assert client.put("/api/settings", json={"colors": colors}).status_code == 200


@pytest.mark.parametrize("method,path,body", [
    ("POST", "/api/auth/signup", b'{"username": "abc", "password": "aaaaaaaa\\ud800"}'),
    ("POST", "/api/auth/login", b'{"username": "abc\\ud800", "password": "aaaaaaaa"}'),
    ("POST", "/api/auth/login", b'{"username": "sam", "password": "aaaaaaaa\\ud800"}'),
    ("POST", "/api/meals", b'{"name": "a\\ud800"}'),
    ("DELETE", "/api/medications/99999999999999999999", b""),
])
def test_unstorable_input_is_not_a_server_error(client, method, path, body):
    c = TestClient(api.app, raise_server_exceptions=False, cookies=client.cookies, headers=client.headers)
    assert c.request(method, path, content=body, headers={"content-type": "application/json"}).status_code == 422


def test_null_byte_in_a_page_path_is_not_found(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("app")
    monkeypatch.setattr(api, "FRONTEND_DIST", str(tmp_path))
    with pytest.raises(api.HTTPException) as e:
        api.frontend("\0")
    assert e.value.status_code == 404
    assert api.frontend("settings").path == str(tmp_path / "index.html")
