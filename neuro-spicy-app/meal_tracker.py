from datetime import datetime

import db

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


def meals_on(conn, date):
    return [_to_entry(r) for r in conn.execute("SELECT * FROM meals WHERE date = ? ORDER BY id", (date,))]


def today_meals():
    with db.transaction() as conn:
        return meals_on(conn, datetime.now().strftime("%Y-%m-%d"))


def count_drinks_on(conn, date):
    return conn.execute("SELECT COUNT(*) FROM meals WHERE date = ? AND type = 'Drink'", (date,)).fetchone()[0]


def guess_meal_type(name):
    """Assistant suggestions don't come with a type; treat anything drink-like as a Drink."""
    lower = name.lower()
    return "Drink" if any(w in lower for w in DRINK_WORDS) else "Meal"


def log_meal_entry(meal_name, meal_type="Meal", calories=0, effort="None"):
    now = datetime.now()
    row = {
        "timestamp": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%I:%M %p"),
        "name": meal_name,
        "type": meal_type,
        "calories": calories,
        "effort": effort,
    }
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO meals (timestamp, date, time, name, type, calories, effort) "
            "VALUES (:timestamp, :date, :time, :name, :type, :calories, :effort)", row)
    return _to_entry(row)
