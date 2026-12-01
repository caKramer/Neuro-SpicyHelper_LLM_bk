"""Doses must be recorded against the right medication, once, and shown consistently."""
import pytest

import db


def titles(client):
    return [e["title"] for e in client.get("/api/calendar/events").json()]


@pytest.fixture
def meds(client):
    client.post("/api/medications", json={"name": "A"})
    return [m["id"] for m in client.post("/api/medications", json={"name": "B"}).json()]


def test_removed_medication_id_never_reaches_another_medication(client, meds, rows):
    a, b = meds
    client.delete(f"/api/medications/{a}")
    assert client.post(f"/api/medications/{a}/taken").status_code == 404
    assert client.post(f"/api/medications/{a}/reset").status_code == 404
    assert client.delete(f"/api/medications/{a}").status_code == 404
    assert rows("SELECT * FROM medication_doses") == []
    assert [m["id"] for m in client.get("/api/medications").json()] == [b]


def test_marking_taken_twice_records_one_dose(client, meds, rows):
    for _ in range(2):
        assert client.post(f"/api/medications/{meds[0]}/taken").json()[0]["taken_today"] is True
    assert len(rows("SELECT * FROM medication_doses")) == 1
    assert titles(client) == ["💊 A"]


def test_resetting_a_dose_removes_its_calendar_event(client, meds):
    client.post(f"/api/medications/{meds[0]}/taken")
    client.post(f"/api/medications/{meds[1]}/taken")
    client.post(f"/api/medications/{meds[0]}/reset")
    assert titles(client) == ["💊 B"]
    client.post(f"/api/medications/{meds[0]}/taken")
    assert sorted(titles(client)) == ["💊 A", "💊 B"]


def test_each_medication_shows_its_latest_dose_that_was_not_undone(client, meds):
    a, b = meds
    client.post(f"/api/medications/{a}/taken")
    with db.transaction() as conn:
        conn.execute("UPDATE medication_doses SET date = '2020-01-01', time = '8:00 AM'")
    client.post(f"/api/medications/{a}/taken")
    latest = client.get("/api/medications").json()
    assert latest[0]["taken_today"] is True and latest[0]["logged_at_time"] != "8:00 AM"
    assert latest[1]["taken"] is False
    client.post(f"/api/medications/{a}/reset")
    latest = client.get("/api/medications").json()
    assert (latest[0]["taken"], latest[0]["taken_today"], latest[0]["logged_at_time"]) == (True, False, "8:00 AM")
