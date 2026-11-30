from datetime import datetime
from json_store import load_json_list, save_json

MEAL_LOG_FILE = "meal_log.json"

DRINK_WORDS = ("water", "shake", "juice", "drink", "tea", "coffee", "smoothie", "liquid")


def load_meal_log():
    return load_json_list(MEAL_LOG_FILE)


def save_meal_log(log):
    save_json(MEAL_LOG_FILE, log)


def _is_today(entry, today_str):
    return entry.get("date_str") == today_str or str(entry.get("timestamp", "")).startswith(today_str)


def today_meals():
    today_str = datetime.now().strftime("%Y-%m-%d")
    return [m for m in load_meal_log() if _is_today(m, today_str)]


def count_drinks_today():
    return sum(1 for m in today_meals() if m.get("type") == "Drink")


def guess_meal_type(name):
    """Assistant suggestions don't come with a type; treat anything drink-like as a Drink."""
    lower = name.lower()
    return "Drink" if any(w in lower for w in DRINK_WORDS) else "Meal"


def log_meal_entry(meal_name, meal_type="Meal", calories=0, effort="None"):
    now = datetime.now()
    entry = {
        "timestamp": now.isoformat(),
        "time_str": now.strftime("%I:%M %p"),
        "date_str": now.strftime("%Y-%m-%d"),
        "name": meal_name,
        "type": meal_type,
        "calories": calories,
        "effort": effort,
    }
    log = load_meal_log()
    log.append(entry)
    save_meal_log(log)
    return entry
