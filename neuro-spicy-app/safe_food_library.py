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


def insert_food(conn, user_id, food):
    conn.execute(
        "INSERT INTO safe_foods (user_id, id, name, category, texture, taste, temp, effort, notes) "
        "VALUES (:user_id, :id, :name, :category, :texture, :taste, :temp, :effort, :notes)", {**food, "user_id": user_id})


def load_safe_foods(user_id):
    with db.read() as conn:
        rows = conn.execute("SELECT * FROM safe_foods WHERE user_id = ? AND deleted_at IS NULL ORDER BY position",
                            (user_id,))
        return [{k: r[k] for k in ("id", *FOOD_FIELDS)} for r in rows]


def add_safe_food(user_id, record):
    food = clean_food({**record, "id": None})
    with db.transaction() as conn:
        insert_food(conn, user_id, food)
    return food


def update_safe_food(user_id, food_id, record):
    food = clean_food({**record, "id": food_id})
    with db.transaction() as conn:
        updated = conn.execute(
            "UPDATE safe_foods SET name = :name, category = :category, texture = :texture, taste = :taste, "
            "temp = :temp, effort = :effort, notes = :notes WHERE user_id = :user_id AND id = :id AND deleted_at IS NULL",
            {**food, "user_id": user_id}).rowcount
    return food if updated else None


def delete_safe_food(user_id, food_id):
    with db.transaction() as conn:
        return conn.execute("UPDATE safe_foods SET deleted_at = ? WHERE user_id = ? AND id = ? AND deleted_at IS NULL",
                            (datetime.now().isoformat(), user_id, food_id)).rowcount > 0


def _to_shopping_item(row):
    return {"id": row["id"], "item": row["item"], "category": row["category"], "bought": bool(row["bought"])}


def _find_shopping_item(conn, user_id, item_id):
    return conn.execute("SELECT * FROM shopping_items WHERE user_id = ? AND id = ? AND removed_at IS NULL",
                        (user_id, item_id)).fetchone()


def load_shopping_list(user_id):
    with db.read() as conn:
        return [_to_shopping_item(r) for r in conn.execute(
            "SELECT * FROM shopping_items WHERE user_id = ? AND removed_at IS NULL ORDER BY position, id", (user_id,))]


def add_shopping_item(user_id, item, category):
    with db.transaction() as conn:
        item_id = conn.execute(
            "INSERT INTO shopping_items (user_id, position, item, category, bought, added_at) VALUES "
            "(?, (SELECT COALESCE(MAX(position) + 1, 0) FROM shopping_items WHERE user_id = ?), ?, ?, 0, ?)",
            (user_id, user_id, item, category, datetime.now().isoformat())).lastrowid
        return _to_shopping_item(_find_shopping_item(conn, user_id, item_id))


def set_shopping_item_bought(user_id, item_id, bought):
    with db.transaction() as conn:
        row = _find_shopping_item(conn, user_id, item_id)
        if row is None:
            return None
        if bool(row["bought"]) != bought:
            conn.execute("UPDATE shopping_items SET bought = ?, bought_at = ? WHERE id = ?",
                         (bought, datetime.now().isoformat() if bought else None, item_id))
        return _to_shopping_item(_find_shopping_item(conn, user_id, item_id))


def remove_shopping_item(user_id, item_id):
    with db.transaction() as conn:
        return conn.execute("UPDATE shopping_items SET removed_at = ? WHERE user_id = ? AND id = ? AND removed_at IS NULL",
                            (datetime.now().isoformat(), user_id, item_id)).rowcount > 0


def clear_bought_shopping_items(user_id):
    with db.transaction() as conn:
        conn.execute("UPDATE shopping_items SET removed_at = ? WHERE user_id = ? AND bought = 1 AND removed_at IS NULL",
                     (datetime.now().isoformat(), user_id))
