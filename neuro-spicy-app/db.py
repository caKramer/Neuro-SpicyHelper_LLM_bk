"""SQLite storage. The database is created, and legacy JSON data imported, on first use."""
import os
import sqlite3
import threading
from contextlib import contextmanager

_APP_DIR = os.path.dirname(os.path.abspath(__file__))

# Where the database lives, and where to look for JSON files from before the database existed.
DATA_DIR = os.environ.get("NEURO_SPICY_DATA_DIR") or _APP_DIR
IMPORT_DIR = os.environ.get("NEURO_SPICY_IMPORT_DIR") or DATA_DIR
DB_FILENAME = "neuro_spicy.db"

SCHEMA_VERSION = 3

# Timestamps are local ISO strings; `date` is the local YYYY-MM-DD they fall on. Both are NULL
# for legacy records that never had one. Removed rows are kept and marked rather than deleted.
# A user with no username is the placeholder owner of data from before accounts existed; the
# first person to sign up takes it over.
SCHEMA = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE COLLATE NOCASE,
    password_hash TEXT,
    created_at TEXT
);
CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    expires_at INTEGER NOT NULL
);

CREATE TABLE app_settings (
    user_id INTEGER NOT NULL REFERENCES users (id),
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (user_id, key)
);

CREATE TABLE daily_capacity (
    user_id INTEGER NOT NULL REFERENCES users (id),
    date TEXT NOT NULL,
    spoons_count INTEGER NOT NULL,
    water_count INTEGER NOT NULL,
    synced_drink_count INTEGER NOT NULL,
    PRIMARY KEY (user_id, date)
);
CREATE TABLE capacity_changes (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    timestamp TEXT NOT NULL,
    date TEXT NOT NULL,
    spoons_count INTEGER NOT NULL,
    water_count INTEGER NOT NULL
);
CREATE INDEX capacity_changes_date ON capacity_changes (user_id, date);

CREATE TABLE activities (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    timestamp TEXT,
    date TEXT,
    time TEXT,
    name TEXT NOT NULL,
    duration INTEGER NOT NULL,
    intensity TEXT NOT NULL,
    sensory TEXT NOT NULL
);
CREATE INDEX activities_date ON activities (user_id, date);

CREATE TABLE meals (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    timestamp TEXT,
    date TEXT,
    time TEXT,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    calories INTEGER NOT NULL,
    effort TEXT NOT NULL
);
CREATE INDEX meals_date ON meals (user_id, date);

CREATE TABLE medications (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    name TEXT NOT NULL,
    dosage TEXT NOT NULL,
    time TEXT NOT NULL,
    removed_at TEXT
);
-- name and dosage are copied so history stays accurate if a medication changes
CREATE TABLE medication_doses (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    medication_id INTEGER NOT NULL REFERENCES medications (id),
    name TEXT NOT NULL,
    dosage TEXT NOT NULL,
    timestamp TEXT,
    date TEXT,
    time TEXT,
    undone_at TEXT
);
CREATE INDEX medication_doses_medication ON medication_doses (medication_id);
CREATE INDEX medication_doses_date ON medication_doses (user_id, date);

CREATE TABLE safe_foods (
    position INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    id TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    texture TEXT NOT NULL,
    taste TEXT NOT NULL,
    temp TEXT NOT NULL,
    effort TEXT NOT NULL,
    notes TEXT NOT NULL,
    deleted_at TEXT,
    UNIQUE (user_id, id)
);

CREATE TABLE shopping_items (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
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
    user_id INTEGER NOT NULL REFERENCES users (id),
    id TEXT NOT NULL,
    title TEXT NOT NULL,
    start TEXT NOT NULL,
    end TEXT,
    date TEXT,
    all_day INTEGER NOT NULL,
    background_color TEXT,
    border_color TEXT,
    deleted_at TEXT,
    UNIQUE (user_id, id)
);

CREATE TABLE assistant_interactions (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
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
CREATE INDEX assistant_interactions_date ON assistant_interactions (user_id, date);
"""


# Version 1 had these tables without user_id. Parents come before the tables that reference them.
_V1_TABLES = ("app_settings", "daily_capacity", "capacity_changes", "activities", "meals", "medications",
              "medication_doses", "safe_foods", "shopping_items", "calendar_events", "assistant_interactions")


class ImportFailed(Exception):
    pass


_ready = set()
_ready_lock = threading.Lock()


def _open(path):
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _roll_back(conn):
    # SQLite has already rolled back after some errors; rolling back again would hide the real one
    if conn.in_transaction:
        conn.execute("ROLLBACK")


def _create_schema(conn):
    """Creates the tables and returns the id of the unclaimed user."""
    for statement in SCHEMA.split(";\n"):
        if statement.strip():
            conn.execute(statement)
    return conn.execute("INSERT INTO users (username) VALUES (NULL)").lastrowid


def _migrate_v1(conn):
    """Moves version 1's data, from before there were accounts, to the unclaimed user."""
    for name in [r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL")]:
        conn.execute(f"DROP INDEX {name}")
    for table in _V1_TABLES:
        conn.execute(f"ALTER TABLE {table} RENAME TO v1_{table}")
    user_id = _create_schema(conn)
    for table in _V1_TABLES:
        columns = ", ".join(r["name"] for r in conn.execute(f"PRAGMA table_info(v1_{table})"))
        conn.execute(f"INSERT INTO {table} (user_id, {columns}) SELECT ?, {columns} FROM v1_{table}", (user_id,))
    for table in reversed(_V1_TABLES):
        conn.execute(f"DROP TABLE v1_{table}")


def _ensure_ready(path):
    with _ready_lock:
        if path in _ready and os.path.exists(path):
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        conn = _open(path)
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            # Schema and import commit together, so a failed import is retried from scratch.
            conn.execute("BEGIN IMMEDIATE")
            try:
                version = conn.execute("PRAGMA user_version").fetchone()[0]
                if version > SCHEMA_VERSION:
                    raise RuntimeError(f"{path} was created by a newer version of this app (schema {version})")
                if version == 0:
                    import legacy_import

                    legacy_import.run(conn, _create_schema(conn), IMPORT_DIR)
                elif version == 1:
                    _migrate_v1(conn)
                if version < 3:
                    import calendar_component

                    calendar_component.link_old_events(conn)
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                conn.execute("COMMIT")
            except BaseException:
                _roll_back(conn)
                raise
        finally:
            conn.close()
        _ready.add(path)


def initialize():
    _ensure_ready(os.path.join(DATA_DIR, DB_FILENAME))


@contextmanager
def read():
    """Yields a read-only connection with one consistent view of the data. Doesn't wait for writers."""
    path = os.path.join(DATA_DIR, DB_FILENAME)
    _ensure_ready(path)
    conn = _open(path)
    try:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction():
    """Yields a connection holding the write lock: commits on success, rolls back on error. Don't nest."""
    path = os.path.join(DATA_DIR, DB_FILENAME)
    _ensure_ready(path)
    conn = _open(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            _roll_back(conn)
            raise
    finally:
        conn.close()
