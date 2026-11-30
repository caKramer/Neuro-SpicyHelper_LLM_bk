from datetime import datetime
from json_store import load_json_list, save_json

ACTIVITY_LOG_FILE = "activity_log.json"


def load_activity_log():
    return load_json_list(ACTIVITY_LOG_FILE)


def save_activity_log(log):
    save_json(ACTIVITY_LOG_FILE, log)


def _is_today(entry, today_str):
    return entry.get("date_str") == today_str or str(entry.get("timestamp", "")).startswith(today_str)


def today_activities():
    today_str = datetime.now().strftime("%Y-%m-%d")
    return [a for a in load_activity_log() if _is_today(a, today_str)]


def log_activity(name, duration=0, intensity="N/A", sensory="N/A"):
    now = datetime.now()
    entry = {
        "timestamp": now.isoformat(),
        "date_str": now.strftime("%Y-%m-%d"),
        "time_str": now.strftime("%I:%M %p"),
        "time": now.strftime("%I:%M %p"),
        "name": name,
        "duration": duration,
        "intensity": intensity,
        "sensory": sensory,
    }
    activities = load_activity_log()
    activities.append(entry)
    save_activity_log(activities)
    return entry


def log_wake_sleep_event(name):
    """Record an 'I'm awake!' or 'Sleep time!' event with the current timestamp."""
    return log_activity(name)
