import uuid
from json_store import load_json, load_json_list, save_json

SAFE_FOODS_FILE = "safe_foods.json"
SHOPPING_FILE = "shopping_list.json"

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


def load_safe_foods():
    data = load_json(SAFE_FOODS_FILE, None)
    if data is None:
        save_safe_foods(DEFAULT_SAFE_FOODS)
        return [dict(f) for f in DEFAULT_SAFE_FOODS]
    if not isinstance(data, list):
        return [dict(f) for f in DEFAULT_SAFE_FOODS]

    # Auto-backfill missing IDs for existing legacy records
    updated = False
    for item in data:
        if not item.get("id"):
            item["id"] = new_food_id()
            updated = True
    if updated:
        save_safe_foods(data)
    return data


def save_safe_foods(foods_list):
    save_json(SAFE_FOODS_FILE, foods_list)


def clean_food(record):
    food = {k: str(record.get(k, "") or "").strip() for k in FOOD_FIELDS}
    food["id"] = str(record.get("id") or new_food_id())
    return food


def add_safe_food(record):
    foods = load_safe_foods()
    food = clean_food({**record, "id": None})
    foods.append(food)
    save_safe_foods(foods)
    return food


def update_safe_food(food_id, record):
    foods = load_safe_foods()
    for i, food in enumerate(foods):
        if food.get("id") == food_id:
            foods[i] = clean_food({**record, "id": food_id})
            save_safe_foods(foods)
            return foods[i]
    return None


def delete_safe_food(food_id):
    foods = load_safe_foods()
    remaining = [f for f in foods if f.get("id") != food_id]
    if len(remaining) == len(foods):
        return False
    save_safe_foods(remaining)
    return True


def load_shopping_list():
    return load_json_list(SHOPPING_FILE)


def save_shopping_list(items):
    save_json(SHOPPING_FILE, items)
