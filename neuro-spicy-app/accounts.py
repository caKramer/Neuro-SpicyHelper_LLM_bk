"""User accounts, passwords and login sessions.

Reset a forgotten password with:  python accounts.py reset-password USERNAME
"""
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
from datetime import datetime

import db
import safe_food_library as sfl

USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_.-]{3,32}")
MIN_PASSWORD, MAX_PASSWORD = 8, 128
SESSION_SECONDS = 30 * 24 * 3600

# scrypt cost: about 32 MB per hash
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 3

# Each hash is slow and memory-hungry, so only a few run at once
MAX_HASHES, HASH_WAIT_SECONDS = 3, 10
_hash_slots = threading.BoundedSemaphore(MAX_HASHES)

# Failures are limited per address, so nobody can lock another person out, with a higher limit for
# an account overall, so guessing can't be spread over many addresses.
MAX_FAILURES, MAX_ACCOUNT_FAILURES, FAILURE_WINDOW_SECONDS = 10, 100, 300
MAX_SIGNUPS, SIGNUP_WINDOW_SECONDS = 20, 3600

ALLOW_SIGNUP = os.environ.get("ALLOW_SIGNUP", "true").strip().lower() not in ("false", "0", "no", "off")
# If set, needed to create the first account, which takes over the data saved before accounts existed.
SETUP_CODE = os.environ.get("SETUP_CODE", "")


class _Throttle:
    def __init__(self):
        self.entries = {}
        self._lock = threading.Lock()

    def allow(self, key, limit, window):
        """Counts an attempt, unless there were already `limit` of them in the last `window` seconds."""
        now = time.monotonic()
        with self._lock:
            self.entries = {k: recent for k, times in self.entries.items() if (recent := [t for t in times if t > now - window])}
            if len(self.entries.get(key, ())) >= limit:
                return False
            self.entries.setdefault(key, []).append(now)
            return True

    def forget(self, key):
        with self._lock:
            self.entries.pop(key, None)


_login_attempts, _account_attempts, _signups = _Throttle(), _Throttle(), _Throttle()


class AccountError(Exception):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


def _scrypt(password, salt, n, r, p):
    if not _hash_slots.acquire(timeout=HASH_WAIT_SECONDS):
        raise AccountError("The app is busy. Please try again in a moment.", 503)
    try:
        return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=256 * n * r, dklen=32)
    finally:
        _hash_slots.release()


def hash_password(password):
    salt = os.urandom(16)
    digest = _scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def check_password(password, stored):
    _, n, r, p, salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p)), bytes.fromhex(digest))


def _validate_password(password):
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise AccountError(f"Password must be {MIN_PASSWORD} to {MAX_PASSWORD} characters.")


def _unclaimed_id(conn):
    """The placeholder owner of data saved before accounts existed, until someone signs up."""
    row = conn.execute("SELECT id FROM users WHERE username IS NULL").fetchone()
    return row["id"] if row else None


def has_unclaimed_data():
    with db.read() as conn:
        return _unclaimed_id(conn) is not None


def setup_code_required():
    return bool(SETUP_CODE) and has_unclaimed_data()


def sign_up(username, password, display_name="", setup_code="", address=""):
    if not ALLOW_SIGNUP:
        raise AccountError("New accounts are turned off.", 403)
    username = username.strip()
    if not USERNAME_PATTERN.fullmatch(username):
        raise AccountError("Username must be 3 to 32 letters, numbers, dots, dashes or underscores.")
    _validate_password(password)
    if not _signups.allow(address, MAX_SIGNUPS, SIGNUP_WINDOW_SECONDS):
        raise AccountError("Too many new accounts. Please try again later.", 429)
    # Data that has been claimed never becomes unclaimed again, so this can't change before it's used
    if setup_code_required() and not hmac.compare_digest(setup_code.encode(), SETUP_CODE.encode()):
        raise AccountError("The setup code is wrong.", 403)
    password_hash = hash_password(password)
    now = datetime.now().isoformat()
    with db.transaction() as conn:
        if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            raise AccountError("That username is already taken.", 409)
        user_id = _unclaimed_id(conn)
        if user_id is not None:
            conn.execute("UPDATE users SET username = ?, password_hash = ?, created_at = ? WHERE id = ?",
                         (username, password_hash, now, user_id))
        else:
            user_id = conn.execute("INSERT INTO users (username, password_hash, created_at) VALUES (?,?,?)",
                                   (username, password_hash, now)).lastrowid
            for food in sfl.DEFAULT_SAFE_FOODS:
                sfl.insert_food(conn, user_id, sfl.clean_food(food))
        if display_name.strip():
            conn.execute("INSERT OR REPLACE INTO app_settings (user_id, key, value) VALUES (?, 'user_name', ?)",
                         (user_id, json.dumps(display_name.strip())))
    return {"id": user_id, "username": username}


def log_in(username, password, address=""):
    key = username.strip().lower()[:64]
    # Counted before the slow password check, so parallel guesses can't slip past the limit
    if not (_login_attempts.allow((key, address), MAX_FAILURES, FAILURE_WINDOW_SECONDS)
            and _account_attempts.allow(key, MAX_ACCOUNT_FAILURES, FAILURE_WINDOW_SECONDS)):
        raise AccountError("Too many attempts. Please wait a few minutes and try again.", 429)
    with db.read() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (key,)).fetchone()
    if row is None:
        hash_password(password[:MAX_PASSWORD])  # take as long as a real check, so usernames can't be probed by timing
    if row is None or len(password) > MAX_PASSWORD or not check_password(password, row["password_hash"]):
        raise AccountError("Wrong username or password.", 401)
    _login_attempts.forget((key, address))
    _account_attempts.forget(key)
    return {"id": row["id"], "username": row["username"]}


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(user_id):
    """Returns a session token. Only its hash is stored, so a copied database can't be used to log in."""
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with db.transaction() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        conn.execute("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?,?,?)",
                     (_token_hash(token), user_id, now + SESSION_SECONDS))
    return token


def session_user(token):
    if not token:
        return None
    with db.read() as conn:
        row = conn.execute(
            "SELECT users.id, users.username FROM sessions JOIN users ON users.id = sessions.user_id "
            "WHERE token_hash = ? AND expires_at > ?", (_token_hash(token), int(time.time()))).fetchone()
    return dict(row) if row else None


def end_session(token):
    if token:
        with db.transaction() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))


def reset_password(username, password):
    """Sets a new password and logs the account out everywhere."""
    _validate_password(password)
    password_hash = hash_password(password)
    with db.transaction() as conn:
        row = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            raise AccountError(f"No account named {username}.", 404)
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, row["id"]))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "reset-password":
        sys.exit(__doc__)
    new_password = getpass.getpass("New password: ")
    if new_password != getpass.getpass("Repeat it: "):
        sys.exit("The passwords don't match.")
    try:
        reset_password(sys.argv[2], new_password)
    except AccountError as e:
        sys.exit(str(e))
    print("Password changed.")
