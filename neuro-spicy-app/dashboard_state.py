"""User settings (name, tile colors, grid layout) and today's capacity counters."""
import json
import re
from datetime import datetime

import db
import meal_tracker as meal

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

COLOR_PATTERN = r"^#[0-9a-fA-F]{6}$"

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


def _read_settings(conn, user_id):
    data = {r["key"]: json.loads(r["value"]) for r in conn.execute("SELECT * FROM app_settings WHERE user_id = ?", (user_id,))}
    colors = {k: dict(v) for k, v in DEFAULT_COLORS.items()}
    for tile, pair in (data.get("colors") or {}).items():
        if tile in colors and isinstance(pair, dict):
            colors[tile].update({k: v for k, v in pair.items()
                                 if k in ("bg", "text") and re.match(COLOR_PATTERN, str(v))})
    return {
        "user_name": str(data.get("user_name", "")),
        "colors": colors,
        "layout": clean_layout(data.get("layout")) or _default_layout(),
    }


def load_settings(user_id):
    with db.read() as conn:
        return _read_settings(conn, user_id)


def update_settings(user_id, changes):
    with db.transaction() as conn:
        settings = _read_settings(conn, user_id)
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
        for key, value in settings.items():
            conn.execute("INSERT OR REPLACE INTO app_settings VALUES (?,?,?)", (user_id, key, json.dumps(value)))
        return settings


def reset_layout(user_id):
    return update_settings(user_id, {"layout": _default_layout()})


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def _read_capacity(conn, user_id):
    """
    Today's capacity, folding in any drinks logged in the meal tracker since the last check, so
    logging a drink bumps the hydration count. Spoons and water start fresh each day.
    """
    today = _today()
    row = conn.execute("SELECT * FROM daily_capacity WHERE user_id = ? AND date = ?", (user_id, today)).fetchone()
    state = dict(row) if row else {
        "user_id": user_id, "date": today, "spoons_count": MAX_SPOONS, "water_count": 0, "synced_drink_count": 0}
    before = state["water_count"]
    drinks = meal.count_drinks_on(conn, user_id, today)
    new_drinks = drinks - state["synced_drink_count"]
    if new_drinks > 0:
        state["water_count"] = min(MAX_WATER, state["water_count"] + new_drinks)
    if row is None or new_drinks:
        state["synced_drink_count"] = drinks
        _write_capacity(conn, state, changed=state["water_count"] != before)
    return state


def _write_capacity(conn, state, changed):
    conn.execute("INSERT OR REPLACE INTO daily_capacity (user_id, date, spoons_count, water_count, synced_drink_count) "
                 "VALUES (:user_id, :date, :spoons_count, :water_count, :synced_drink_count)", state)
    if changed:
        conn.execute("INSERT INTO capacity_changes (user_id, timestamp, date, spoons_count, water_count) "
                     "VALUES (?,?,?,?,?)",
                     (state["user_id"], datetime.now().isoformat(), state["date"], state["spoons_count"], state["water_count"]))


def load_capacity(user_id):
    with db.transaction() as conn:
        return _read_capacity(conn, user_id)


def update_capacity(user_id, spoons=None, water=None):
    with db.transaction() as conn:
        state = _read_capacity(conn, user_id)
        before = (state["spoons_count"], state["water_count"])
        if spoons is not None:
            state["spoons_count"] = max(0, min(MAX_SPOONS, int(spoons)))
        if water is not None:
            state["water_count"] = max(0, min(MAX_WATER, int(water)))
        _write_capacity(conn, state, changed=(state["spoons_count"], state["water_count"]) != before)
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
