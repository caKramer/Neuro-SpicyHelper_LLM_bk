import uuid
from datetime import datetime, timedelta, time
from json_store import load_json_list, save_json

EVENTS_FILE = "calendar_events.json"
MEDS_LOG_FILE = "medication_log.json"
MEAL_LOG_FILE = "meal_log.json"
ACTIVITY_LOG_FILE = "activity_log.json"
DISMISSED_SYNCS_FILE = "calendar_dismissed_syncs.json"
SYNCED_ID_PREFIXES = ("med_", "meal_", "act_")


def load_events():
    """Loads saved calendar events from disk and validates/normalizes date strings."""
    validated_events = []
    for event in load_json_list(EVENTS_FILE):
        start_str = str(event.get("start", ""))

        # Guard against malformed start times missing the YYYY-MM-DD date prefix
        if "T" not in start_str and len(start_str) < 10:
            stored_date = event.get("date") or event.get("date_str")
            if stored_date:
                event["start"] = f"{stored_date}T{start_str}"
            else:
                continue  # Drop events missing valid date context to prevent leaking onto today's view

        validated_events.append(event)

    return validated_events


def save_events(events):
    save_json(EVENTS_FILE, events)


def load_dismissed_sync_ids():
    """Ids of synced events the user deleted, so the sync doesn't re-create them."""
    return set(load_json_list(DISMISSED_SYNCS_FILE))


def dismiss_synced_event(event_id):
    dismissed = load_dismissed_sync_ids()
    dismissed.add(event_id)
    save_json(DISMISSED_SYNCS_FILE, sorted(dismissed))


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
    if not m.get("taken"):
        return None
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


def _meal_event(meal, today_str):
    e_date, e_time = _extract_item_date_and_time(meal, "12:00 PM")
    if e_date != today_str:
        return None
    m_type = meal.get("type", "Meal")
    m_name = meal.get("name", "Food")
    stamp = meal.get("timestamp") or f"{e_date}_{meal.get('time', '12:00')}"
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


def _activity_event(act, today_str):
    e_date, e_time = _extract_item_date_and_time(act, "05:00 PM")
    if e_date != today_str:
        return None
    act_name = act.get("name", "Activity")
    duration = int(act.get("duration") or 30)
    stamp = act.get("timestamp") or f"{e_date}_{act.get('time', '17:00')}"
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


def sync_daily_logs_to_calendar():
    """
    Places today's logged Medications, Meals, and Activities on the calendar
    at the exact date/time they were logged.
    """
    today_str = datetime.now().strftime("%Y-%m-%d")
    events = load_events()
    existing_ids = {e.get("id") for e in events if e.get("id")}
    existing_ids |= load_dismissed_sync_ids()
    updated = False

    sources = (
        (MEDS_LOG_FILE, _med_event),
        (MEAL_LOG_FILE, _meal_event),
        (ACTIVITY_LOG_FILE, _activity_event),
    )
    for filename, build in sources:
        for item in load_json_list(filename):
            if not isinstance(item, dict):
                continue
            try:
                event = build(item, today_str)
            except (ValueError, TypeError):
                continue
            if event and event["id"] not in existing_ids:
                events.append(event)
                existing_ids.add(event["id"])
                updated = True

    if updated:
        save_events(events)


def clear_stale_synced_events():
    """Removes all synced events, keeping only ones the user created by hand."""
    events = load_events()
    save_events([e for e in events if not str(e.get("id", "")).startswith(SYNCED_ID_PREFIXES)])


def purge_duplicate_events():
    events = load_events()
    cleaned, seen = [], set()
    for e in events:
        eid = e.get("id")
        if eid and eid in seen:
            continue
        if eid:
            seen.add(eid)
        cleaned.append(e)
    save_events(cleaned)
    return len(events) - len(cleaned)


def add_event(title, start, end, all_day):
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
    events = load_events()
    events.append(event)
    save_events(events)
    return event


def update_event(event_id, changes):
    events = load_events()
    for e in events:
        if e.get("id") == event_id:
            e.update(changes)
            if "start" in changes:
                e["date"] = str(changes["start"])[:10]
            save_events(events)
            return e
    return None


def delete_event(event_id):
    events = load_events()
    remaining = [e for e in events if e.get("id") != event_id]
    if len(remaining) == len(events):
        return False
    save_events(remaining)
    if event_id.startswith(SYNCED_ID_PREFIXES):
        dismiss_synced_event(event_id)
    return True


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
