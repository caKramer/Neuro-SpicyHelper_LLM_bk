from datetime import datetime

import db


def _active_rows(conn, user_id):
    return conn.execute("SELECT * FROM medications WHERE user_id = ? AND removed_at IS NULL ORDER BY id",
                        (user_id,)).fetchall()


def _row_at(conn, user_id, index):
    """The API addresses medications by their position in the active list."""
    rows = _active_rows(conn, user_id)
    return rows[index] if 0 <= index < len(rows) else None


def load_medications(user_id):
    """Active medications, each with its most recent dose."""
    with db.transaction() as conn:
        meds = []
        for m in _active_rows(conn, user_id):
            dose = conn.execute(
                "SELECT * FROM medication_doses WHERE medication_id = ? AND undone_at IS NULL ORDER BY id DESC LIMIT 1",
                (m["id"],)).fetchone()
            meds.append({
                "name": m["name"],
                "dosage": m["dosage"],
                "time": m["time"],
                "taken": dose is not None,
                "logged_at_time": dose["time"] if dose else None,
                "date_str": dose["date"] if dose else None,
                "timestamp": dose["timestamp"] if dose else None,
            })
        return meds


def is_taken_today(med):
    """A dose only counts as taken on the day it was logged."""
    return bool(med.get("taken")) and med.get("date_str") == datetime.now().strftime("%Y-%m-%d")


def doses_on(conn, user_id, date):
    return conn.execute(
        "SELECT * FROM medication_doses WHERE user_id = ? AND date = ? AND undone_at IS NULL ORDER BY id",
        (user_id, date)).fetchall()


def add_medication(user_id, name, dosage, sched_time):
    with db.transaction() as conn:
        conn.execute("INSERT INTO medications (user_id, name, dosage, time) VALUES (?,?,?,?)",
                     (user_id, name, dosage, sched_time))


def log_medication_taken(user_id, med_index):
    """Records a dose with the exact current timestamp."""
    now = datetime.now()
    with db.transaction() as conn:
        med = _row_at(conn, user_id, med_index)
        if med is None:
            return False
        conn.execute(
            "INSERT INTO medication_doses (user_id, medication_id, name, dosage, timestamp, date, time) "
            "VALUES (?,?,?,?,?,?,?)",
            (user_id, med["id"], med["name"], med["dosage"], now.isoformat(), now.strftime("%Y-%m-%d"),
             now.strftime("%I:%M %p").lstrip("0")))
        return True


def reset_medication(user_id, med_index):
    """Marks today's doses as logged by mistake; earlier days are untouched."""
    now = datetime.now()
    with db.transaction() as conn:
        med = _row_at(conn, user_id, med_index)
        if med is None:
            return False
        conn.execute(
            "UPDATE medication_doses SET undone_at = ? WHERE medication_id = ? AND date = ? AND undone_at IS NULL",
            (now.isoformat(), med["id"], now.strftime("%Y-%m-%d")))
        return True


def delete_medication(user_id, med_index):
    with db.transaction() as conn:
        med = _row_at(conn, user_id, med_index)
        if med is None:
            return False
        conn.execute("UPDATE medications SET removed_at = ? WHERE id = ?", (datetime.now().isoformat(), med["id"]))
        return True
