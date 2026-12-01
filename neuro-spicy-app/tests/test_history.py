"""Data the JSON files used to overwrite or never store."""
from concurrent.futures import ThreadPoolExecutor

import dashboard_state as dash
import db


def test_every_dose_is_kept(client, rows):
    client.post("/api/medications", json={"name": "Vitamin D"})
    client.post("/api/medications/1/taken")
    client.post("/api/medications/1/reset")
    meds = client.post("/api/medications/1/taken").json()
    assert meds[0]["taken_today"] is True
    doses = rows("SELECT * FROM medication_doses ORDER BY id")
    assert len(doses) == 2
    assert doses[0]["undone_at"] and not doses[1]["undone_at"]


def test_dose_from_a_previous_day_is_not_taken_today_but_is_kept(client, rows):
    client.post("/api/medications", json={"name": "Vitamin D"})
    client.post("/api/medications/1/taken")
    with db.transaction() as conn:
        conn.execute("UPDATE medication_doses SET date='2020-01-01', timestamp='2020-01-01T08:00:00'")
    assert client.get("/api/medications").json()[0]["taken_today"] is False
    client.post("/api/medications/1/taken")
    assert len(rows("SELECT * FROM medication_doses WHERE undone_at IS NULL")) == 2


def test_deleting_a_medication_keeps_its_doses(client, rows):
    client.post("/api/medications", json={"name": "A"})
    client.post("/api/medications", json={"name": "B"})
    client.post("/api/medications/1/taken")
    meds = client.delete("/api/medications/1").json()
    assert [(m["id"], m["name"]) for m in meds] == [(2, "B")]
    assert len(rows("SELECT * FROM medication_doses")) == 1
    # A dose that was really taken still reaches the calendar
    assert any("A" in e["title"] for e in client.get("/api/calendar/events").json())


def test_capacity_keeps_each_day_and_each_change(client, rows, monkeypatch):
    monkeypatch.setattr(dash, "_today", lambda: "2026-11-01")
    client.put("/api/capacity", json={"spoons_count": 5, "water_count": 3})
    client.put("/api/capacity", json={"spoons_count": 4})
    monkeypatch.setattr(dash, "_today", lambda: "2026-11-02")
    assert client.get("/api/capacity").json()["spoons_count"] == 12
    days = rows("SELECT date, spoons_count, water_count FROM daily_capacity ORDER BY date")
    assert days[0] == {"date": "2026-11-01", "spoons_count": 4, "water_count": 3}
    assert [c["spoons_count"] for c in rows("SELECT * FROM capacity_changes WHERE date='2026-11-01' ORDER BY id")] == [5, 4]


def test_concurrent_drink_syncs_count_once(client):
    client.post("/api/meals/water")
    with ThreadPoolExecutor(8) as pool:
        counts = list(pool.map(lambda _: dash.load_capacity(1)["water_count"], range(16)))
    assert set(counts) == {1}


def test_concurrent_logs_are_all_saved(client):
    import meal_tracker as meal

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda i: meal.log_meal_entry(1, f"m{i}"), range(40)))
    assert len(client.get("/api/meals/today").json()) == 40


def test_assistant_exchanges_and_failures_are_saved(client, rows, monkeypatch):
    import assistant

    monkeypatch.setattr(assistant, "generate", lambda *_: "1. **Toast**")
    client.post("/api/assistant", json={"mode": "food", "energy": "Low"})

    def boom(*_):
        raise assistant.AssistantError("no ollama")

    monkeypatch.setattr(assistant, "generate", boom)
    assert client.post("/api/assistant", json={"mode": "overwhelm", "text": "too loud"}).status_code == 502
    ok, failed = rows("SELECT * FROM assistant_interactions ORDER BY id")
    assert ok["response"] == "1. **Toast**" and ok["suggestions"] == '["Toast"]' and ok["energy"] == "Low"
    assert failed["error"] == "no ollama" and failed["user_prompt"] == "too loud"


def test_shopping_history_survives_list_changes(client, rows):
    first = client.post("/api/shopping", json={"item": "Milk", "category": "Dairy"}).json()
    client.post("/api/shopping", json={"item": "Milk", "category": "Dairy"})  # duplicates are allowed
    client.patch(f"/api/shopping/{first['id']}", json={"bought": True})
    bought_at = rows("SELECT bought_at FROM shopping_items WHERE id = ?", first["id"])[0]["bought_at"]
    client.patch(f"/api/shopping/{first['id']}", json={"bought": True})  # unchanged, so the time stays
    client.post("/api/shopping/clear-bought")
    items = rows("SELECT * FROM shopping_items ORDER BY id")
    assert bought_at and items[0]["bought_at"] == bought_at and items[0]["removed_at"]
    assert items[0]["added_at"] and not items[1]["removed_at"]


def test_deleted_foods_and_events_are_kept_in_the_database(client, rows):
    food = client.get("/api/safe-foods").json()[0]
    client.delete(f"/api/safe-foods/{food['id']}")
    assert rows("SELECT deleted_at FROM safe_foods WHERE id=?", food["id"])[0]["deleted_at"]
    ev = client.post("/api/calendar/events", json={"title": "X", "start": "2026-11-10", "end": "2026-11-11"}).json()
    client.delete(f"/api/calendar/events/{ev['id']}")
    assert rows("SELECT deleted_at FROM calendar_events WHERE id=?", ev["id"])[0]["deleted_at"]
    assert client.put(f"/api/calendar/events/{ev['id']}", json={"title": "Y"}).status_code == 404


def test_clean_stale_does_not_restore_deleted_synced_events(client):
    client.post("/api/activities", json={"name": "Walk"})
    client.post("/api/activities", json={"name": "Swim"})
    walk = next(e for e in client.get("/api/calendar/events").json() if "Walk" in e["title"])
    client.delete(f"/api/calendar/events/{walk['id']}")
    titles = [e["title"] for e in client.post("/api/calendar/clean-stale").json()]
    assert len(titles) == 1 and "Swim" in titles[0]


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}
