"""One-time import of the JSON files the app used before it had a database. Never modifies them."""
import json
import os
import uuid
from datetime import datetime

import db
from safe_food_library import DEFAULT_SAFE_FOODS, clean_food, insert_food, new_food_id


def _read(directory, filename, expected):
    path = os.path.join(directory, filename)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (ValueError, OSError) as e:
        raise db.ImportFailed(f"Could not read {path}: {e}. Fix or move the file, then start the app again.") from e
    if not isinstance(data, expected):
        raise db.ImportFailed(f"{path} does not contain a JSON {expected.__name__}")
    return data


def _records(directory, filename):
    return [r for r in _read(directory, filename, list) or [] if isinstance(r, dict)]


def _int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _when(r):
    """(timestamp, date, time) of a legacy log entry; parts it never had are None."""
    timestamp = r.get("timestamp") or None
    date = r.get("date_str") or r.get("date") or (str(timestamp)[:10] if timestamp else None)
    return timestamp, date, r.get("logged_at_time") or r.get("time_str") or r.get("time") or None


def _import_meals(conn, user_id, directory):
    meals = _records(directory, "meal_log.json")
    # meals_logged.json is an older log of the same meals that kept the dates meal_log.json lost
    for old in _records(directory, "meals_logged.json"):
        try:
            dt = datetime.fromisoformat(str(old.get("timestamp")))
        except ValueError:
            dt = None
        name = str(old.get("food") or "")
        fields = {"timestamp": old["timestamp"], "date_str": dt.strftime("%Y-%m-%d"),
                  "time_str": dt.strftime("%I:%M %p")} if dt else {}
        match = next((m for m in meals if dt and m.get("name") == name
                      and (m.get("time_str") or m.get("time")) == fields["time_str"]
                      and _when(m)[1] in (None, fields["date_str"])), None)
        if match is None:
            meals.append({"name": name, "type": old.get("category"), **fields})
        elif _when(match)[1] is None:
            match.update(fields)
    for m in sorted(meals, key=lambda m: str(_when(m)[0] or "")):
        conn.execute(
            "INSERT INTO meals (user_id, timestamp, date, time, name, type, calories, effort) VALUES (?,?,?,?,?,?,?,?)",
            (user_id, *_when(m), str(m.get("name") or "Food"), m.get("type") or "Meal", _int(m.get("calories")),
             m.get("effort") or "None"))


def _import_medications(conn, user_id, directory):
    for m in _records(directory, "medication_log.json"):
        name, dosage = str(m.get("name") or "Medication"), str(m.get("dosage") or "")
        med_id = conn.execute("INSERT INTO medications (user_id, name, dosage, time) VALUES (?,?,?,?)",
                              (user_id, name, dosage, str(m.get("time") or ""))).lastrowid
        if m.get("taken"):
            timestamp = m.get("timestamp") or None
            date = m.get("date_str") or (str(timestamp)[:10] if timestamp else None)
            conn.execute(
                "INSERT INTO medication_doses (user_id, medication_id, name, dosage, timestamp, date, time) "
                "VALUES (?,?,?,?,?,?,?)",
                (user_id, med_id, name, dosage, timestamp, date, m.get("logged_at_time")))


def _import_calendar(conn, user_id, directory):
    insert = ("INSERT OR IGNORE INTO calendar_events (user_id, id, title, start, end, date, all_day, background_color, "
              "border_color, deleted_at) VALUES (?,?,?,?,?,?,?,?,?,?)")
    for e in _records(directory, "calendar_events.json"):
        conn.execute(insert, (user_id, str(e.get("id") or uuid.uuid4()), str(e.get("title") or ""), str(e.get("start") or ""),
                              e.get("end"), e.get("date") or e.get("date_str"), bool(e.get("allDay")),
                              e.get("backgroundColor"), e.get("borderColor"), None))
    now = datetime.now().isoformat()
    for event_id in _read(directory, "calendar_dismissed_syncs.json", list) or []:
        conn.execute(insert, (user_id, str(event_id), "", "", None, None, False, None, None, now))
        conn.execute("UPDATE calendar_events SET deleted_at = ? WHERE user_id = ? AND id = ?", (now, user_id, str(event_id)))


def run(conn, user_id, directory):
    for a in _records(directory, "activity_log.json"):
        conn.execute(
            "INSERT INTO activities (user_id, timestamp, date, time, name, duration, intensity, sensory) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (user_id, *_when(a), str(a.get("name") or "Activity"), _int(a.get("duration")), a.get("intensity") or "N/A",
             a.get("sensory") or "N/A"))
    _import_meals(conn, user_id, directory)
    _import_medications(conn, user_id, directory)
    _import_calendar(conn, user_id, directory)

    foods = _read(directory, "safe_foods.json", list)
    food_ids = set()
    for food in DEFAULT_SAFE_FOODS if foods is None else foods:
        if isinstance(food, dict):
            food = clean_food(food)
            if food["id"] in food_ids:
                food["id"] = new_food_id()
            food_ids.add(food["id"])
            insert_food(conn, user_id, food)

    for position, i in enumerate(_records(directory, "shopping_list.json")):
        conn.execute("INSERT INTO shopping_items (user_id, position, item, category, bought) VALUES (?,?,?,?,?)",
                     (user_id, position, str(i.get("item") or ""), i.get("category") or "Other", bool(i.get("bought"))))

    cap = _read(directory, "capacity_state.json", dict)
    if cap:
        # Files saved before dates were tracked are treated as today's
        conn.execute("INSERT INTO daily_capacity VALUES (?,?,?,?,?)",
                     (user_id, cap.get("date") or datetime.now().strftime("%Y-%m-%d"), _int(cap.get("spoons_count", 12)),
                      _int(cap.get("water_count")), _int(cap.get("synced_drink_count"))))

    for key, value in (_read(directory, "widget_settings.json", dict) or {}).items():
        conn.execute("INSERT INTO app_settings VALUES (?,?,?)", (user_id, key, json.dumps(value)))
