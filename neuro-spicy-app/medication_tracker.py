from datetime import datetime

import calendar_component as cal
import db


def _find(conn, user_id, med_id):
    return conn.execute("SELECT * FROM medications WHERE user_id = ? AND id = ? AND removed_at IS NULL",
                        (user_id, med_id)).fetchone()


def _doses_on(conn, med_id, date):
    return conn.execute("SELECT id FROM medication_doses WHERE medication_id = ? AND date = ? AND undone_at IS NULL",
                        (med_id, date)).fetchall()


def load_medications(user_id):
    """Active medications, each with its most recent dose."""
    with db.read() as conn:
        rows = conn.execute(
            "SELECT m.id, m.name, m.dosage, m.time, dose.id AS dose_id, dose.time AS dose_time, dose.date AS dose_date, "
            "dose.timestamp AS dose_timestamp FROM medications AS m LEFT JOIN medication_doses AS dose ON dose.id = "
            "(SELECT MAX(id) FROM medication_doses WHERE medication_id = m.id AND undone_at IS NULL) "
            "WHERE m.user_id = ? AND m.removed_at IS NULL ORDER BY m.id", (user_id,)).fetchall()
    return [{
        "id": r["id"],
        "name": r["name"],
        "dosage": r["dosage"],
        "time": r["time"],
        "taken": r["dose_id"] is not None,
        "logged_at_time": r["dose_time"],
        "date_str": r["dose_date"],
        "timestamp": r["dose_timestamp"],
    } for r in rows]


def is_taken_today(med):
    """A dose only counts as taken on the day it was logged."""
    return bool(med.get("taken")) and med.get("date_str") == datetime.now().strftime("%Y-%m-%d")


def add_medication(user_id, name, dosage, sched_time):
    with db.transaction() as conn:
        conn.execute("INSERT INTO medications (user_id, name, dosage, time) VALUES (?,?,?,?)",
                     (user_id, name, dosage, sched_time))


def log_medication_taken(user_id, med_id):
    """Records a dose with the exact current timestamp, unless today's is already recorded."""
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    with db.transaction() as conn:
        med = _find(conn, user_id, med_id)
        if med is None:
            return False
        if _doses_on(conn, med_id, today):
            return True
        dose_id = conn.execute(
            "INSERT INTO medication_doses (user_id, medication_id, name, dosage, timestamp, date, time) "
            "VALUES (?,?,?,?,?,?,?)",
            (user_id, med_id, med["name"], med["dosage"], now.isoformat(), today,
             now.strftime("%I:%M %p").lstrip("0"))).lastrowid
        cal.sync_log(conn, user_id, "med", dose_id)
        return True


def reset_medication(user_id, med_id):
    """Marks today's doses as logged by mistake; earlier days are untouched."""
    now = datetime.now()
    with db.transaction() as conn:
        if _find(conn, user_id, med_id) is None:
            return False
        for dose in _doses_on(conn, med_id, now.strftime("%Y-%m-%d")):
            conn.execute("UPDATE medication_doses SET undone_at = ? WHERE id = ?", (now.isoformat(), dose["id"]))
            cal.remove_synced_event(conn, user_id, "med", dose["id"])
        return True


def delete_medication(user_id, med_id):
    with db.transaction() as conn:
        if _find(conn, user_id, med_id) is None:
            return False
        conn.execute("UPDATE medications SET removed_at = ? WHERE id = ?", (datetime.now().isoformat(), med_id))
        return True
