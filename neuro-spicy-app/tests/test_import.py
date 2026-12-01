"""First-run import of the legacy JSON files."""
import json
from datetime import datetime

import pytest

import db

TODAY = datetime.now().strftime("%Y-%m-%d")


def write(d, name, data):
    (d / name).write_text(json.dumps(data))


def test_imports_legacy_files_once_and_leaves_them_alone(data_dir, sign_up):
    files = {
        "activity_log.json": [{"timestamp": f"{TODAY}T20:04:52.1", "date_str": TODAY, "time_str": "08:04 PM",
                               "time": "08:04 PM", "name": "walk", "duration": 15, "intensity": "Moderate", "sensory": "Calm & Quiet"}],
        "meal_log.json": [{"timestamp": f"{TODAY}T09:00:00", "time_str": "09:00 AM", "date_str": TODAY, "name": "Tea", "type": "Drink"}],
        "medication_log.json": [
            {"name": "A", "dosage": "10mg", "time": "Morning", "taken": True, "logged_at_time": "8:04 PM",
             "date_str": TODAY, "timestamp": f"{TODAY}T20:04:04.0"},
            {"name": "B", "dosage": "1 tab", "time": "12:27 PM", "taken": True, "logged_at_time": "12:27 PM"},
            {"name": "C", "dosage": "", "time": "", "taken": False, "logged_at_time": None}],
        "calendar_events.json": [
            {"id": f"meal_{TODAY}T09:00:00_Tea", "title": "Tea", "start": f"{TODAY}T09:00:00", "end": f"{TODAY}T09:30:00", "date": TODAY, "allDay": False},
            {"id": "x", "title": "bad", "start": "09:00"}],
        "calendar_dismissed_syncs.json": [f"act_{TODAY}T20:04:52.1_walk"],
        "safe_foods.json": [{"name": "Rice"}],
        "shopping_list.json": [{"item": "Milk", "category": "Dairy", "bought": True}],
        "capacity_state.json": {"spoons_count": 6, "water_count": 7, "synced_drink_count": 1, "date": TODAY},
        "widget_settings.json": {"user_name": "Sam"},
    }
    for name, data in files.items():
        write(data_dir, name, data)
    before = {n: (data_dir / n).read_bytes() for n in files}

    client = sign_up()
    assert client.get("/api/settings").json()["user_name"] == "Sam"
    cap = client.get("/api/capacity").json()
    assert (cap["spoons_count"], cap["water_count"]) == (6, 7)
    assert client.get("/api/activities/today").json()[0]["name"] == "walk"
    assert client.get("/api/meals/today").json()[0]["effort"] == "None"
    meds = client.get("/api/medications").json()
    assert [(m["name"], m["taken"], m["taken_today"]) for m in meds] == [("A", True, True), ("B", True, False), ("C", False, False)]
    assert meds[0]["logged_at_time"] == "8:04 PM"
    assert [{k: i[k] for k in ("item", "category", "bought")} for i in client.get("/api/shopping").json()] == files["shopping_list.json"]
    assert [f["name"] for f in client.get("/api/safe-foods").json()] == ["Rice"]
    ids = [e["id"] for e in client.get("/api/calendar/events").json()]
    # Imported event isn't duplicated, dismissed one stays gone, undatable one is hidden
    assert sorted(ids) == ["meal_1", "med_1"]

    assert {n: (data_dir / n).read_bytes() for n in files} == before
    db._ready.clear()  # simulate a restart
    assert len(client.get("/api/medications").json()) == 3


def test_recovers_dates_of_undated_meals(data_dir, rows):
    write(data_dir, "meal_log.json", [
        {"name": "coffee", "type": "Drink", "time": "08:59 AM"},
        {"name": "biscuit", "type": "Breakfast"}])
    write(data_dir, "meals_logged.json", [
        {"food": "coffee", "category": "Drink", "timestamp": "2026-09-19T08:59:22.9"},
        {"food": "soup", "category": "Meal", "timestamp": "2026-09-20T12:00:00"}])
    got = {r["name"]: r["date"] for r in rows("SELECT * FROM meals")}
    assert got == {"coffee": "2026-09-19", "biscuit": None, "soup": "2026-09-20"}


def test_corrupt_file_stops_the_import_without_a_partial_database(data_dir, rows):
    write(data_dir, "activity_log.json", [{"name": "walk"}])
    (data_dir / "shopping_list.json").write_text("{nope")
    with pytest.raises(db.ImportFailed, match="shopping_list.json"):
        rows("SELECT 1")
    write(data_dir, "shopping_list.json", [])
    assert len(rows("SELECT * FROM activities")) == 1


def test_empty_directory_seeds_default_foods(rows):
    assert len(rows("SELECT * FROM safe_foods")) == 3


def test_duplicate_food_ids_are_imported_under_new_ids(data_dir, rows):
    write(data_dir, "safe_foods.json", [{"id": "1", "name": "Rice"}, {"id": "1", "name": "Soup"}])
    foods = rows("SELECT id, name FROM safe_foods ORDER BY position")
    assert [f["name"] for f in foods] == ["Rice", "Soup"]
    assert foods[0]["id"] == "1" != foods[1]["id"]
