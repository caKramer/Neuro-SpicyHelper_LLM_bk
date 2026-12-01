import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db  # noqa: E402


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """An empty data directory: the database is created in it, and legacy JSON placed in it is imported."""
    monkeypatch.setattr(db, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(db, "IMPORT_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def anonymous(data_dir, monkeypatch):
    """Makes logged-out clients."""
    import accounts
    import api
    from fastapi.testclient import TestClient

    monkeypatch.setattr(accounts, "SCRYPT_N", 2**4)  # fast
    for attempts in (accounts._login_attempts, accounts._account_attempts, accounts._signups):
        attempts.entries.clear()
    return lambda address="testclient": TestClient(api.app, client=(address, 50000))


@pytest.fixture
def sign_up(anonymous):
    """Makes clients logged in to a new account."""

    def make(username="sam", password="correct horse", **extra):
        client = anonymous()
        r = client.post("/api/auth/signup", json={"username": username, "password": password, **extra})
        assert r.status_code == 201, r.text
        client.headers["X-Account"] = str(r.json()["user"]["id"])
        return client

    return make


@pytest.fixture
def client(sign_up):
    return sign_up()


@pytest.fixture
def rows(data_dir):
    def query(sql, *params):
        with db.transaction() as conn:
            return [dict(r) for r in conn.execute(sql, params)]

    return query
