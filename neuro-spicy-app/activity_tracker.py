from datetime import datetime

import calendar_component as cal
import db


def _to_entry(row):
    return {
        "timestamp": row["timestamp"],
        "date_str": row["date"],
        "time_str": row["time"],
        "time": row["time"],
        "name": row["name"],
        "duration": row["duration"],
        "intensity": row["intensity"],
        "sensory": row["sensory"],
    }


def activities_on(conn, user_id, date):
    return [_to_entry(r) for r in conn.execute("SELECT * FROM activities WHERE user_id = ? AND date = ? ORDER BY id", (user_id, date))]


def today_activities(user_id):
    with db.read() as conn:
        return activities_on(conn, user_id, datetime.now().strftime("%Y-%m-%d"))


def log_activity(user_id, name, duration=0, intensity="N/A", sensory="N/A"):
    now = datetime.now()
    row = {
        "user_id": user_id,
        "timestamp": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%I:%M %p"),
        "name": name,
        "duration": duration,
        "intensity": intensity,
        "sensory": sensory,
    }
    with db.transaction() as conn:
        activity_id = conn.execute(
            "INSERT INTO activities (user_id, timestamp, date, time, name, duration, intensity, sensory) "
            "VALUES (:user_id, :timestamp, :date, :time, :name, :duration, :intensity, :sensory)", row).lastrowid
        cal.sync_log(conn, user_id, "act", activity_id)
    return _to_entry(row)


def log_wake_sleep_event(user_id, name):
    """Record an 'I'm awake!' or 'Sleep time!' event with the current timestamp."""
    return log_activity(user_id, name)
