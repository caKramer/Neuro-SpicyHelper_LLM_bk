-- The version 1 database schema, kept to test migrating from it.
CREATE TABLE app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE daily_capacity (
    date TEXT PRIMARY KEY,
    spoons_count INTEGER NOT NULL,
    water_count INTEGER NOT NULL,
    synced_drink_count INTEGER NOT NULL
);
CREATE TABLE capacity_changes (
    id INTEGER PRIMARY KEY,
    timestamp TEXT NOT NULL,
    date TEXT NOT NULL,
    spoons_count INTEGER NOT NULL,
    water_count INTEGER NOT NULL
);
CREATE INDEX capacity_changes_date ON capacity_changes (date);

CREATE TABLE activities (
    id INTEGER PRIMARY KEY,
    timestamp TEXT,
    date TEXT,
    time TEXT,
    name TEXT NOT NULL,
    duration INTEGER NOT NULL,
    intensity TEXT NOT NULL,
    sensory TEXT NOT NULL
);
CREATE INDEX activities_date ON activities (date);

CREATE TABLE meals (
    id INTEGER PRIMARY KEY,
    timestamp TEXT,
    date TEXT,
    time TEXT,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    calories INTEGER NOT NULL,
    effort TEXT NOT NULL
);
CREATE INDEX meals_date ON meals (date);

CREATE TABLE medications (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    dosage TEXT NOT NULL,
    time TEXT NOT NULL,
    removed_at TEXT
);
-- name and dosage are copied so history stays accurate if a medication changes
CREATE TABLE medication_doses (
    id INTEGER PRIMARY KEY,
    medication_id INTEGER NOT NULL REFERENCES medications (id),
    name TEXT NOT NULL,
    dosage TEXT NOT NULL,
    timestamp TEXT,
    date TEXT,
    time TEXT,
    undone_at TEXT
);
CREATE INDEX medication_doses_medication ON medication_doses (medication_id);
CREATE INDEX medication_doses_date ON medication_doses (date);

CREATE TABLE safe_foods (
    position INTEGER PRIMARY KEY,
    id TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    texture TEXT NOT NULL,
    taste TEXT NOT NULL,
    temp TEXT NOT NULL,
    effort TEXT NOT NULL,
    notes TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE shopping_items (
    id INTEGER PRIMARY KEY,
    position INTEGER NOT NULL,
    item TEXT NOT NULL,
    category TEXT NOT NULL,
    bought INTEGER NOT NULL,
    added_at TEXT,
    bought_at TEXT,
    removed_at TEXT
);

CREATE TABLE calendar_events (
    position INTEGER PRIMARY KEY,
    id TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    start TEXT NOT NULL,
    end TEXT,
    date TEXT,
    all_day INTEGER NOT NULL,
    background_color TEXT,
    border_color TEXT,
    deleted_at TEXT
);

CREATE TABLE assistant_interactions (
    id INTEGER PRIMARY KEY,
    timestamp TEXT NOT NULL,
    date TEXT NOT NULL,
    mode TEXT NOT NULL,
    energy TEXT NOT NULL,
    texture TEXT NOT NULL,
    model TEXT NOT NULL,
    temperature REAL NOT NULL,
    system_prompt TEXT NOT NULL,
    user_prompt TEXT NOT NULL,
    response TEXT,
    suggestions TEXT NOT NULL,
    error TEXT
);
CREATE INDEX assistant_interactions_date ON assistant_interactions (date);
