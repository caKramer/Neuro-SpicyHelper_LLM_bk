import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

import db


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
    with db.read() as conn:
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


def _parse_time(text, default):
    for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(str(text or default).strip(), fmt).strftime("%H:%M:%S")
        except ValueError:
            continue
    return "12:00:00"


def _med_title(log):
    return f"💊 {log['name']}" + (f" ({log['dosage']})" if log["dosage"] else "")


def _activity_title(log):
    return f"🧘 {log['name']}" + (f" ({log['duration']}m)" if log["duration"] else "")


@dataclass(frozen=True)
class _Kind:
    """A kind of log that is shown on the calendar. Its events have the id `<prefix>_<log's row id>`."""
    table: str
    title: Callable
    minutes: Callable
    default_time: str
    background: str
    border: str


_KINDS = {
    "med": _Kind("medication_doses", _med_title, lambda log: 15, "08:00 AM", "#3B82F6", "#1D4ED8"),
    "meal": _Kind("meals", lambda log: f"🍽️ {log['type']}: {log['name']}", lambda log: 30, "12:00 PM", "#10B981", "#047857"),
    # Waking up and going to sleep take no time, but need some to be visible
    "act": _Kind("activities", _activity_title, lambda log: log["duration"] or 15, "05:00 PM", "#8B5CF6", "#6D28D9"),
}


def sync_log(conn, user_id, prefix, log_id):
    """Places a log on the calendar at the date and time it was made."""
    kind = _KINDS[prefix]
    log = conn.execute(f"SELECT * FROM {kind.table} WHERE user_id = ? AND id = ?", (user_id, log_id)).fetchone()
    try:
        start = datetime.strptime(f"{log['date']} {_parse_time(log['time'], kind.default_time)}", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return
    _insert_event(conn, user_id, {
        "id": f"{prefix}_{log_id}",
        "title": kind.title(log),
        "start": start.isoformat(),
        "end": (start + timedelta(minutes=kind.minutes(log))).isoformat(),
        "date": log["date"],
        "allDay": False,
        "backgroundColor": kind.background,
        "borderColor": kind.border,
    })


def remove_synced_event(conn, user_id, prefix, log_id):
    conn.execute("UPDATE calendar_events SET deleted_at = ? WHERE user_id = ? AND id = ? AND deleted_at IS NULL",
                 (datetime.now().isoformat(), user_id, f"{prefix}_{log_id}"))


def link_old_events(conn):
    """
    Before database version 3, the ids of synced events were made from the log's time and name, and
    logs were placed on the calendar only when it was opened. Gives those events their current ids.
    """
    today = datetime.now().strftime("%Y-%m-%d")
    for prefix, kind in _KINDS.items():
        for log in conn.execute(f"SELECT * FROM {kind.table} WHERE date IS NOT NULL ORDER BY id").fetchall():
            fallback_time = "12:00" if prefix == "meal" else log["time"]
            stamp = log["timestamp"] or f"{log['date']}_{fallback_time}"
            old_id = f"{prefix}_{stamp}_{log['name']}".replace(" ", "_")
            conn.execute("UPDATE calendar_events SET id = ? WHERE user_id = ? AND id = ?",
                         (f"{prefix}_{log['id']}", log["user_id"], old_id))
            if prefix == "med" and log["undone_at"]:
                remove_synced_event(conn, log["user_id"], prefix, log["id"])
            elif log["date"] == today:
                sync_log(conn, log["user_id"], prefix, log["id"])


def clear_stale_synced_events(user_id):
    """Removes synced events whose log no longer exists. Others, and any edits to them, are kept."""
    with db.transaction() as conn:
        for prefix, kind in _KINDS.items():
            conn.execute(
                f"UPDATE calendar_events SET deleted_at = ? WHERE user_id = ? AND deleted_at IS NULL "
                f"AND id LIKE '{prefix}!_%' ESCAPE '!' AND NOT EXISTS (SELECT 1 FROM {kind.table} AS log "
                f"WHERE log.user_id = calendar_events.user_id AND '{prefix}_' || log.id = calendar_events.id)",
                (datetime.now().isoformat(), user_id))


_EVENT_TIME = re.compile(r"\d{4}-\d\d-\d\d(T\d\d:\d\d(:\d\d(\.\d{1,6})?)?)?")


def _check_times(start, end):
    for value in (start, end):
        if value is not None and not _EVENT_TIME.fullmatch(value):
            raise ValueError("Event times must look like 2026-01-31 or 2026-01-31T09:00:00")
    if end is not None and datetime.fromisoformat(end) < datetime.fromisoformat(start):
        raise ValueError("An event can't end before it starts")
    datetime.fromisoformat(start)


def add_event(user_id, title, start, end, all_day):
    _check_times(start, end)
    event = {
        "id": str(uuid.uuid4()),
        "title": title,
        "start": start,
        "end": end,
        "date": start[:10],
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
        if "start" in changes or "end" in changes:
            _check_times(event["start"], event["end"])
        if "start" in changes:
            event["date"] = changes["start"][:10]
        conn.execute("UPDATE calendar_events SET title = :title, start = :start, end = :end, date = :date, "
                     "all_day = :allDay WHERE user_id = :user_id AND id = :id", {**event, "user_id": user_id})
        return event


def delete_event(user_id, event_id):
    with db.transaction() as conn:
        return conn.execute("UPDATE calendar_events SET deleted_at = ? WHERE user_id = ? AND id = ? "
                            "AND deleted_at IS NULL", (datetime.now().isoformat(), user_id, event_id)).rowcount > 0
