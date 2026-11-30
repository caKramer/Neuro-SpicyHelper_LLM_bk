import json
import os
import tempfile

# JSON data files live next to the app unless NEURO_SPICY_DATA_DIR points elsewhere.
DATA_DIR = os.environ.get("NEURO_SPICY_DATA_DIR", os.path.dirname(os.path.abspath(__file__)))


def data_path(filename):
    return os.path.join(DATA_DIR, filename)


def load_json(filename, default):
    """Reads a data file, returning `default` when it is missing or unreadable."""
    path = data_path(filename)
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, ValueError, OSError):
        return default


def load_json_list(filename):
    data = load_json(filename, [])
    return data if isinstance(data, list) else []


def save_json(filename, data):
    """Atomically writes data so concurrent readers never see a partial file."""
    path = data_path(filename)
    directory = os.path.dirname(path)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp_path, 0o644)  # mkstemp creates files as 0600
        os.replace(tmp_path, path)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
