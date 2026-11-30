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
def client(data_dir):
    from fastapi.testclient import TestClient
    import api

    return TestClient(api.app)


@pytest.fixture
def rows(data_dir):
    def query(sql, *params):
        with db.transaction() as conn:
            return [dict(r) for r in conn.execute(sql, params)]

    return query
