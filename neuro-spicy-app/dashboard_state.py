"""User settings (name, tile colors, grid layout) and today's capacity counters."""
from datetime import datetime
import meal_tracker as meal
from json_store import load_json, save_json

SETTINGS_FILE = "widget_settings.json"
CAPACITY_STATE_FILE = "capacity_state.json"

TILE_IDS = ("calendar", "activity", "meal", "foods")

DEFAULT_LAYOUT = [
    {"i": "calendar", "x": 0, "y": 0, "w": 6, "h": 14},
    {"i": "activity", "x": 6, "y": 0, "w": 6, "h": 14},
    {"i": "meal", "x": 0, "y": 14, "w": 6, "h": 14},
    {"i": "foods", "x": 6, "y": 14, "w": 6, "h": 14},
]

DEFAULT_COLORS = {
    "calendar": {"bg": "#ef95d7", "text": "#b61886"},
    "meal": {"bg": "#cb8bf5", "text": "#511ca5"},
    "activity": {"bg": "#3eb0e6", "text": "#0c3359"},
    "foods": {"bg": "#41efe7", "text": "#042c31"},
}

MAX_SPOONS = 12
MAX_WATER = 16


def _default_layout():
    return [dict(item) for item in DEFAULT_LAYOUT]


def clean_layout(layout):
    """Returns a normalized layout, or None if it doesn't cover exactly the four tiles."""
    if not isinstance(layout, list):
        return None
    try:
        clean = [
            {
                "i": str(item["i"]),
                "x": int(item.get("x", 0)),
                "y": int(item.get("y", 0)),
                "w": int(item.get("w", 6)),
                "h": int(item.get("h", 14)),
            }
            for item in layout
            if isinstance(item, dict) and "i" in item
        ]
    except (TypeError, ValueError):
        return None
    if len(clean) != len(TILE_IDS) or {c["i"] for c in clean} != set(TILE_IDS):
        return None
    return clean


def load_settings():
    data = load_json(SETTINGS_FILE, {})
    if not isinstance(data, dict):
        data = {}
    colors = {k: dict(v) for k, v in DEFAULT_COLORS.items()}
    for tile, pair in (data.get("colors") or {}).items():
        if tile in colors and isinstance(pair, dict):
            colors[tile].update({k: str(v) for k, v in pair.items() if k in ("bg", "text")})
    return {
        "user_name": str(data.get("user_name", "")),
        "colors": colors,
        "layout": clean_layout(data.get("layout")) or _default_layout(),
    }


def save_settings(settings):
    save_json(SETTINGS_FILE, settings)


def update_settings(changes):
    settings = load_settings()
    if "user_name" in changes and changes["user_name"] is not None:
        settings["user_name"] = str(changes["user_name"])
    if changes.get("colors"):
        for tile, pair in changes["colors"].items():
            if tile in settings["colors"] and isinstance(pair, dict):
                settings["colors"][tile].update({k: str(v) for k, v in pair.items() if k in ("bg", "text")})
    if changes.get("layout") is not None:
        layout = clean_layout(changes["layout"])
        if layout is None:
            raise ValueError("layout must contain exactly the calendar, activity, meal and foods tiles")
        settings["layout"] = layout
    save_settings(settings)
    return settings


def reset_layout():
    return update_settings({"layout": _default_layout()})


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def _load_raw_capacity():
    """Today's counters plus whether they need writing; spoons and water start fresh each day."""
    default_state = {"spoons_count": MAX_SPOONS, "water_count": 0, "synced_drink_count": 0, "date": _today()}
    data = load_json(CAPACITY_STATE_FILE, None)
    # Files saved before dates were tracked are treated as today's
    if not isinstance(data, dict) or data.get("date", _today()) != _today():
        return default_state, True
    stale = "date" not in data
    for key, default in default_state.items():
        data.setdefault(key, default)
    return data, stale


def load_capacity():
    """
    Loads today's capacity and folds in any drinks logged in the meal tracker
    since the last check, so logging a drink bumps the hydration count.
    """
    state, dirty = _load_raw_capacity()
    drinks = meal.count_drinks_today()
    new_drinks = drinks - state["synced_drink_count"]
    if new_drinks > 0:
        state["water_count"] = min(MAX_WATER, state["water_count"] + new_drinks)
    if dirty or drinks != state["synced_drink_count"]:
        state["synced_drink_count"] = drinks
        save_json(CAPACITY_STATE_FILE, state)
    return state


def update_capacity(spoons=None, water=None):
    state = load_capacity()
    if spoons is not None:
        state["spoons_count"] = max(0, min(MAX_SPOONS, int(spoons)))
    if water is not None:
        state["water_count"] = max(0, min(MAX_WATER, int(water)))
    save_json(CAPACITY_STATE_FILE, state)
    return state


def energy_from_spoons(spoons):
    """Maps Spoons Capacity (0-12) to an energy level label."""
    if spoons <= 1:
        return "None"
    if spoons <= 5:
        return "Low"
    if spoons <= 9:
        return "Medium"
    return "High"
