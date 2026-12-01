"""Logs appear on the calendar when they are made, and stay there."""
import sqlite3
from datetime import datetime
from urllib.parse import quote

import db


def events(client):
    return client.get("/api/calendar/events").json()


def test_logs_reach_the_calendar_without_it_being_opened(client, rows):
    client.post("/api/meals", json={"name": "Toast"})
    client.post("/api/activities", json={"name": "Walk"})
    assert [r["id"] for r in rows("SELECT id FROM calendar_events ORDER BY position")] == ["meal_1", "act_1"]


def test_wake_and_sleep_events_have_no_duration(client):
    client.post("/api/wake-sleep", json={"event": "awake"})
    event, = events(client)
    assert event["title"] == "🧘 Woke Up"
    assert event["end"] > event["start"]  # still visible


def test_event_with_a_slash_in_its_name_can_be_deleted(client):
    client.post("/api/meals", json={"name": "Half/half toast"})
    event_id = events(client)[0]["id"]
    assert client.delete("/api/calendar/events/" + quote(event_id, safe="")).status_code == 204
    assert events(client) == []


def test_cleaning_keeps_past_events_and_edits(client):
    client.post("/api/meals", json={"name": "Toast"})
    client.put("/api/calendar/events/meal_1", json={"title": "Edited"})
    with db.transaction() as conn:
        conn.execute("UPDATE meals SET date = '2026-01-01'")
        conn.execute("UPDATE calendar_events SET date = '2026-01-01'")
    assert [e["title"] for e in client.post("/api/calendar/clean-stale").json()] == ["Edited"]


def test_cleaning_marks_events_without_a_log_as_deleted(client, rows):
    client.post("/api/meals", json={"name": "Toast"})
    client.post("/api/calendar/events", json={"title": "Doctor", "start": "2026-11-10T09:00:00", "end": "2026-11-10T10:00:00"})
    with db.transaction() as conn:
        conn.execute("DELETE FROM meals")
    assert [e["title"] for e in client.post("/api/calendar/clean-stale").json()] == ["Doctor"]
    assert rows("SELECT deleted_at FROM calendar_events WHERE id = 'meal_1'")[0]["deleted_at"]


def test_version_2_events_are_linked_to_their_logs(data_dir, client):
    today = datetime.now().strftime("%Y-%m-%d")
    stamp = f"{today}T09:00:00"
    with db.transaction() as conn:
        conn.execute("INSERT INTO meals VALUES (5, 1, ?, ?, '09:00 AM', 'Oat/meal bar', 'Meal', 0, 'None')", (stamp, today))
        conn.execute("INSERT INTO meals VALUES (6, 1, ?, ?, '09:00 AM', 'Gone', 'Meal', 0, 'None')", (stamp, today))
        conn.execute("INSERT INTO medications VALUES (3, 1, 'Med A', '', '', NULL)")
        conn.execute("INSERT INTO medication_doses VALUES (7, 1, 3, 'Med A', '', ?, ?, '9:00 AM', ?)", (stamp, today, stamp))
        insert = "INSERT INTO calendar_events (user_id, id, title, start, all_day, deleted_at) VALUES (1,?,?,?,0,?)"
        conn.execute(insert, (f"meal_{stamp}_Oat/meal_bar", "Renamed by hand", stamp, None))
        conn.execute(insert, (f"meal_{stamp}_Gone", "Deleted by hand", stamp, stamp))
        conn.execute(insert, (f"med_{stamp}_Med_A", "Undone dose", stamp, None))
    conn = sqlite3.connect(data_dir / db.DB_FILENAME)
    conn.execute("PRAGMA user_version = 2")
    conn.close()
    db._ready.clear()
    assert [(e["id"], e["title"]) for e in events(client)] == [("meal_5", "Renamed by hand")]
