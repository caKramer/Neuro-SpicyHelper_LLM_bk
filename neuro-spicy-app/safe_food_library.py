import uuid
from datetime import datetime

import db

FOOD_FIELDS = ("name", "category", "texture", "taste", "temp", "effort", "notes")

DEFAULT_SAFE_FOODS = [
    {
        "id": "food_mac_and_cheese",
        "name": "Mac & Cheese",
        "category": "Lunch",
        "texture": "Soft",
        "taste": "Savory",
        "temp": "Warm",
        "effort": "Low",
        "notes": "Easy comfort food",
    },
    {
        "id": "food_apple_pb",
        "name": "Apple Slices & Peanut Butter",
        "category": "Snack",
        "texture": "Crunchy",
        "taste": "Sweet",
        "temp": "Room Temperature",
        "effort": "Low",
        "notes": "Quick energy",
    },
    {
        "id": "food_greek_yogurt",
        "name": "Greek Yogurt",
        "category": "Snack",
        "texture": "Smooth",
        "taste": "Sour",
        "temp": "Cold",
        "effort": "Low",
        "notes": "High protein",
    },
]


def new_food_id():
    return f"food_{uuid.uuid4().hex[:8]}"


def clean_food(record):
    food = {k: str(record.get(k, "") or "").strip() for k in FOOD_FIELDS}
    food["id"] = str(record.get("id") or new_food_id())
    return food


def insert_food(conn, food):
    conn.execute(
        "INSERT INTO safe_foods (id, name, category, texture, taste, temp, effort, notes) "
        "VALUES (:id, :name, :category, :texture, :taste, :temp, :effort, :notes)", food)


def load_safe_foods():
    with db.transaction() as conn:
        rows = conn.execute("SELECT * FROM safe_foods WHERE deleted_at IS NULL ORDER BY position")
        return [{k: r[k] for k in ("id", *FOOD_FIELDS)} for r in rows]


def add_safe_food(record):
    food = clean_food({**record, "id": None})
    with db.transaction() as conn:
        insert_food(conn, food)
    return food


def update_safe_food(food_id, record):
    food = clean_food({**record, "id": food_id})
    with db.transaction() as conn:
        updated = conn.execute(
            "UPDATE safe_foods SET name = :name, category = :category, texture = :texture, taste = :taste, "
            "temp = :temp, effort = :effort, notes = :notes WHERE id = :id AND deleted_at IS NULL", food).rowcount
    return food if updated else None


def delete_safe_food(food_id):
    with db.transaction() as conn:
        return conn.execute("UPDATE safe_foods SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL",
                            (datetime.now().isoformat(), food_id)).rowcount > 0


def _active_shopping_rows(conn):
    return conn.execute("SELECT * FROM shopping_items WHERE removed_at IS NULL ORDER BY position, id").fetchall()


def load_shopping_list():
    with db.transaction() as conn:
        return [{"item": r["item"], "category": r["category"], "bought": bool(r["bought"])}
                for r in _active_shopping_rows(conn)]


def save_shopping_list(items):
    """
    Makes `items` the current list. Items already on it keep their row, so when each was added,
    bought and removed stays on record.
    """
    now = datetime.now().isoformat()
    with db.transaction() as conn:
        current = _active_shopping_rows(conn)
        matched = {}
        # Among duplicates, prefer the row whose bought state is unchanged
        for same_state in (True, False):
            for position, item in enumerate(items):
                if position in matched:
                    continue
                row = next((r for r in current if r["item"] == item["item"] and r["category"] == item["category"]
                            and (not same_state or bool(r["bought"]) == item["bought"])), None)
                if row is not None:
                    matched[position] = row
                    current.remove(row)
        for position, item in enumerate(items):
            row = matched.get(position)
            if row is None:
                conn.execute(
                    "INSERT INTO shopping_items (position, item, category, bought, added_at, bought_at) "
                    "VALUES (?,?,?,?,?,?)",
                    (position, item["item"], item["category"], item["bought"], now, now if item["bought"] else None))
                continue
            bought_at = row["bought_at"] if bool(row["bought"]) == item["bought"] else (now if item["bought"] else None)
            conn.execute("UPDATE shopping_items SET position = ?, bought = ?, bought_at = ? WHERE id = ?",
                         (position, item["bought"], bought_at, row["id"]))
        for row in current:
            conn.execute("UPDATE shopping_items SET removed_at = ? WHERE id = ?", (now, row["id"]))
