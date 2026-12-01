import re
from datetime import datetime

import calendar_component as cal
import db
import safe_food_library as sfl

DRINK_WORDS = ("water", "shake", "juice", "drink", "tea", "coffee", "smoothie", "liquid")


def _to_entry(row):
    return {
        "timestamp": row["timestamp"],
        "time_str": row["time"],
        "date_str": row["date"],
        "name": row["name"],
        "type": row["type"],
        "calories": row["calories"],
        "effort": row["effort"],
    }


def meals_on(conn, user_id, date):
    return [_to_entry(r) for r in conn.execute("SELECT * FROM meals WHERE user_id = ? AND date = ? ORDER BY id", (user_id, date))]


def today_meals(user_id):
    with db.read() as conn:
        return meals_on(conn, user_id, datetime.now().strftime("%Y-%m-%d"))


def count_drinks_on(conn, user_id, date):
    return conn.execute("SELECT COUNT(*) FROM meals WHERE user_id = ? AND date = ? AND type = 'Drink'",
                        (user_id, date)).fetchone()[0]


def guess_meal_type(user_id, name):
    """
    Assistant suggestions don't come with a type. The favorite foods say what is a drink; anything
    not in them is one if its name has a drink-like word.
    """
    name = name.lower()
    category = next((f["category"] for f in sfl.load_safe_foods(user_id) if f["name"].lower() == name), "")
    if category in ("", "Other"):
        return "Drink" if re.search(rf"\b(?:{'|'.join(DRINK_WORDS)})s?\b", name) else "Meal"
    return "Drink" if category == "Drink" else "Meal"


def log_meal_entry(user_id, meal_name, meal_type="Meal", calories=0, effort="None"):
    now = datetime.now()
    row = {
        "user_id": user_id,
        "timestamp": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%I:%M %p"),
        "name": meal_name,
        "type": meal_type,
        "calories": calories,
        "effort": effort,
    }
    with db.transaction() as conn:
        meal_id = conn.execute(
            "INSERT INTO meals (user_id, timestamp, date, time, name, type, calories, effort) "
            "VALUES (:user_id, :timestamp, :date, :time, :name, :type, :calories, :effort)", row).lastrowid
        cal.sync_log(conn, user_id, "meal", meal_id)
    return _to_entry(row)
