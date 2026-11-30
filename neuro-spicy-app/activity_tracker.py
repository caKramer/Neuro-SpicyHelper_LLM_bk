from datetime import datetime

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


def activities_on(conn, date):
    return [_to_entry(r) for r in conn.execute("SELECT * FROM activities WHERE date = ? ORDER BY id", (date,))]


def today_activities():
    with db.transaction() as conn:
        return activities_on(conn, datetime.now().strftime("%Y-%m-%d"))


def log_activity(name, duration=0, intensity="N/A", sensory="N/A"):
    now = datetime.now()
    row = {
        "timestamp": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%I:%M %p"),
        "name": name,
        "duration": duration,
        "intensity": intensity,
        "sensory": sensory,
    }
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO activities (timestamp, date, time, name, duration, intensity, sensory) "
            "VALUES (:timestamp, :date, :time, :name, :duration, :intensity, :sensory)", row)
    return _to_entry(row)


def log_wake_sleep_event(name):
    """Record an 'I'm awake!' or 'Sleep time!' event with the current timestamp."""
    return log_activity(name)
