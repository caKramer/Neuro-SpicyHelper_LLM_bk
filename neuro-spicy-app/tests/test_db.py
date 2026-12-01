import pytest

import db


def test_original_error_survives_when_sqlite_already_rolled_back(data_dir):
    with pytest.raises(RuntimeError, match="original"):
        with db.transaction() as conn:
            conn.execute("ROLLBACK")
            raise RuntimeError("original")


def test_reads_do_not_wait_for_a_writer(data_dir, client):
    with db.transaction() as conn:
        conn.execute("INSERT INTO meals VALUES (1, 1, NULL, NULL, NULL, 'x', 'Meal', 0, 'None')")
        for path in ("health", "auth/me", "medications", "shopping", "safe-foods", "settings", "meals/today",
                     "activities/today", "calendar/events"):
            assert client.get(f"/api/{path}").status_code == 200


def test_reads_cannot_write(data_dir):
    with pytest.raises(db.sqlite3.OperationalError, match="readonly"):
        with db.read() as conn:
            conn.execute("DELETE FROM meals")
