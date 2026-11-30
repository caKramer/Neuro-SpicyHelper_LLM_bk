from datetime import datetime
from json_store import load_json_list, save_json

MEDS_LOG_FILE = "medication_log.json"


def load_medications():
    return load_json_list(MEDS_LOG_FILE)


def save_medications(meds):
    save_json(MEDS_LOG_FILE, meds)


def is_taken_today(med):
    """A dose only counts as taken on the day it was logged."""
    return bool(med.get("taken")) and med.get("date_str") == datetime.now().strftime("%Y-%m-%d")


def add_medication(name, dosage, sched_time):
    meds = load_medications()
    med = {"name": name, "dosage": dosage, "time": sched_time, "taken": False, "logged_at_time": None}
    meds.append(med)
    save_medications(meds)
    return med


def log_medication_taken(med_index):
    """Marks a medication as taken and records the exact current timestamp."""
    meds = load_medications()
    if not 0 <= med_index < len(meds):
        return False
    now = datetime.now()
    meds[med_index]["taken"] = True
    meds[med_index]["logged_at_time"] = now.strftime("%I:%M %p").lstrip("0")
    meds[med_index]["date_str"] = now.strftime("%Y-%m-%d")
    meds[med_index]["timestamp"] = now.isoformat()
    save_medications(meds)
    return True


def reset_medication(med_index):
    meds = load_medications()
    if not 0 <= med_index < len(meds):
        return False
    meds[med_index]["taken"] = False
    meds[med_index]["logged_at_time"] = None
    save_medications(meds)
    return True


def delete_medication(med_index):
    meds = load_medications()
    if not 0 <= med_index < len(meds):
        return False
    meds.pop(med_index)
    save_medications(meds)
    return True
