import uuid
from datetime import datetime, timedelta, time

import activity_tracker as act
import db
import meal_tracker as meal
import medication_tracker as med

SYNCED_ID_PREFIXES = ("med_", "meal_", "act_")
_IS_SYNCED = " OR ".join(f"id LIKE '{p[:-1]}!_%' ESCAPE '!'" for p in SYNCED_ID_PREFIXES)


def _to_event(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "start": row["start"],
        "end": row["end"],
        "date": row["date"],
        "allDay": bool(row["all_day"]),
        "backgroundColor": row["background_color"],
        "borderColor": row["border_color"],
    }


def _insert_event(conn, user_id, event):
    """Adds an event unless its id was ever used, so deleted synced events aren't re-created."""
    conn.execute(
        "INSERT OR IGNORE INTO calendar_events (user_id, id, title, start, end, date, all_day, background_color, "
        "border_color) VALUES (:user_id, :id, :title, :start, :end, :date, :allDay, :backgroundColor, :borderColor)",
        {**event, "user_id": user_id})


def load_events(user_id):
    """Loads calendar events, normalizing start times that lack their date."""
    with db.transaction() as conn:
        rows = conn.execute("SELECT * FROM calendar_events WHERE user_id = ? AND deleted_at IS NULL ORDER BY position",
                            (user_id,)).fetchall()
    events = []
    for event in map(_to_event, rows):
        # Guard against malformed start times missing the YYYY-MM-DD date prefix
        if "T" not in event["start"] and len(event["start"]) < 10:
            if not event["date"]:
                continue  # Without a date it would leak onto today's view
            event["start"] = f"{event['date']}T{event['start']}"
        events.append(event)
    return events


def _extract_item_date_and_time(item, default_time_str="12:00 PM"):
    """
    Extracts explicit date (YYYY-MM-DD) and 24h formatted time (HH:MM:SS)
    from a logged item dictionary. Returns None for event_date if no valid date is recorded.
    """
    raw_date = item.get("date_str") or item.get("date")
    if not raw_date and item.get("timestamp"):
        raw_date = str(item.get("timestamp")).split("T")[0]

    event_date = raw_date  # Do NOT fallback to datetime.now() for historical items

    raw_time = (
        item.get("logged_at_time")
        or item.get("time")
        or item.get("time_str")
        or default_time_str
    )

    clean_time_str = str(raw_time).strip()
    parsed_time = "12:00:00"
    for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M:%S", "%H:%M"):
        try:
            parsed_time = datetime.strptime(clean_time_str, fmt).strftime("%H:%M:%S")
            break
        except ValueError:
            continue

    return event_date, parsed_time


def _create_iso_range(e_date, e_time, duration_minutes=30):
    """Helper to generate ISO start and end timestamps with explicit duration."""
    start_dt = datetime.strptime(f"{e_date} {e_time}", "%Y-%m-%d %H:%M:%S")
    end_dt = start_dt + timedelta(minutes=duration_minutes)
    return start_dt.strftime("%Y-%m-%dT%H:%M:%S"), end_dt.strftime("%Y-%m-%dT%H:%M:%S")


def _med_event(m, today_str):
    e_date, e_time = _extract_item_date_and_time(m, "08:00 AM")
    if e_date != today_str:
        return None
    med_name = m.get("name", "Medication")
    dosage = f" ({m.get('dosage')})" if m.get("dosage") else ""
    stamp = m.get("timestamp") or f"{e_date}_{m.get('time', '08:00')}"
    start_iso, end_iso = _create_iso_range(e_date, e_time, duration_minutes=15)
    return {
        "id": f"med_{stamp}_{med_name}".replace(" ", "_"),
        "title": f"💊 {med_name}{dosage}",
        "start": start_iso,
        "end": end_iso,
        "date": e_date,
        "allDay": False,
        "backgroundColor": "#3B82F6",
        "borderColor": "#1D4ED8",
    }


def _meal_event(m, today_str):
    e_date, e_time = _extract_item_date_and_time(m, "12:00 PM")
    if e_date != today_str:
        return None
    m_type = m.get("type", "Meal")
    m_name = m.get("name", "Food")
    stamp = m.get("timestamp") or f"{e_date}_{m.get('time', '12:00')}"
    start_iso, end_iso = _create_iso_range(e_date, e_time, duration_minutes=30)
    return {
        "id": f"meal_{stamp}_{m_name}".replace(" ", "_"),
        "title": f"🍽️ {m_type}: {m_name}",
        "start": start_iso,
        "end": end_iso,
        "date": e_date,
        "allDay": False,
        "backgroundColor": "#10B981",
        "borderColor": "#047857",
    }


def _activity_event(a, today_str):
    e_date, e_time = _extract_item_date_and_time(a, "05:00 PM")
    if e_date != today_str:
        return None
    act_name = a.get("name", "Activity")
    duration = int(a.get("duration") or 30)
    stamp = a.get("timestamp") or f"{e_date}_{a.get('time', '17:00')}"
    start_iso, end_iso = _create_iso_range(e_date, e_time, duration_minutes=duration)
    return {
        "id": f"act_{stamp}_{act_name}".replace(" ", "_"),
        "title": f"🧘 {act_name} ({duration}m)",
        "start": start_iso,
        "end": end_iso,
        "date": e_date,
        "allDay": False,
        "backgroundColor": "#8B5CF6",
        "borderColor": "#6D28D9",
    }


def sync_daily_logs_to_calendar(user_id):
    """
    Places today's logged Medications, Meals, and Activities on the calendar
    at the exact date/time they were logged.
    """
    today_str = datetime.now().strftime("%Y-%m-%d")
    with db.transaction() as conn:
        sources = (
            (map(dict, med.doses_on(conn, user_id, today_str)), _med_event),
            (meal.meals_on(conn, user_id, today_str), _meal_event),
            (act.activities_on(conn, user_id, today_str), _activity_event),
        )
        for items, build in sources:
            for item in items:
                try:
                    event = build(item, today_str)
                except (ValueError, TypeError):
                    continue
                if event:
                    _insert_event(conn, user_id, event)


def clear_stale_synced_events(user_id):
    """Removes all synced events, keeping ones the user created by hand and records of deleted ones."""
    with db.transaction() as conn:
        conn.execute(f"DELETE FROM calendar_events WHERE user_id = ? AND deleted_at IS NULL AND ({_IS_SYNCED})",
                     (user_id,))


def purge_duplicate_events():
    """Event ids are unique in the database, so there is never anything left to purge."""
    return 0


def add_event(user_id, title, start, end, all_day):
    date_part = str(start)[:10]
    event = {
        "id": str(uuid.uuid4()),
        "title": title,
        "start": start,
        "end": end,
        "date": date_part,
        "allDay": all_day,
        "backgroundColor": "#6366F1",
        "borderColor": "#4338CA",
    }
    with db.transaction() as conn:
        _insert_event(conn, user_id, event)
    return event


def update_event(user_id, event_id, changes):
    with db.transaction() as conn:
        row = conn.execute("SELECT * FROM calendar_events WHERE user_id = ? AND id = ? AND deleted_at IS NULL",
                           (user_id, event_id)).fetchone()
        if row is None:
            return None
        event = {**_to_event(row), **changes}
        if "start" in changes:
            event["date"] = str(changes["start"])[:10]
        conn.execute("UPDATE calendar_events SET title = :title, start = :start, end = :end, date = :date, "
                     "all_day = :allDay WHERE user_id = :user_id AND id = :id", {**event, "user_id": user_id})
        return event


def delete_event(user_id, event_id):
    with db.transaction() as conn:
        return conn.execute("UPDATE calendar_events SET deleted_at = ? WHERE user_id = ? AND id = ? "
                            "AND deleted_at IS NULL", (datetime.now().isoformat(), user_id, event_id)).rowcount > 0


def _to_local(iso_str):
    """Parses a FullCalendar ISO string (UTC 'Z' or date-only) into a naive local datetime."""
    s = str(iso_str).strip()
    if "T" not in s:
        return datetime.strptime(s[:10], "%Y-%m-%d")
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = dt.astimezone().replace(tzinfo=None)
    return dt


def parse_selection(start_str, end_str):
    """
    Converts a calendar click/selection into (local_date, start_time, end_time).
    FullCalendar reports selections via toISOString() (UTC), so the raw date prefix
    is wrong for evening slots and the clicked time must be converted back to local.
    """
    start_dt = _to_local(start_str)
    try:
        end_dt = _to_local(end_str)
    except (ValueError, TypeError):
        end_dt = start_dt

    if end_dt <= start_dt:
        end_dt = start_dt + timedelta(hours=1)

    if end_dt.date() != start_dt.date():
        end_time = time(23, 59)
    else:
        end_time = end_dt.time().replace(second=0, microsecond=0)

    return start_dt.date(), start_dt.time().replace(second=0, microsecond=0), end_time
