from contextlib import closing

from app.core.config import database_path
from app.storage.db import SCHEMA_VERSION, connect, init_db, transaction


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert set(body) == {"status", "version", "model", "simulator", "now"}


def test_unknown_route_uses_error_format(client):
    r = client.get("/api/nope")
    assert r.status_code == 404
    assert r.json() == {"error": "Not Found", "code": "not_found"}


def test_init_db_is_idempotent(tmp_path):
    path = tmp_path / "x.db"
    init_db(path)
    init_db(path)
    with closing(connect(path)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"sources", "documents", "extractions", "tasks", "changes", "syncs"} <= tables


def test_transaction_rolls_back(tmp_path):
    path = tmp_path / "x.db"
    init_db(path)
    with closing(connect(path)) as conn:
        try:
            with transaction(conn):
                conn.execute("INSERT INTO settings (key, value) VALUES ('a', '1')")
                raise RuntimeError
        except RuntimeError:
            pass
        assert conn.execute("SELECT COUNT(*) FROM settings").fetchone()[0] == 0


def test_database_url_forms():
    assert str(database_path("sqlite:////data/radar.db")).replace("\\", "/") == "/data/radar.db"
    assert database_path("sqlite:///rel.db").name == "rel.db"


def test_old_database_is_migrated(tmp_path):
    path = tmp_path / "v1.db"
    with closing(connect(path)) as conn:
        conn.execute(
            "CREATE TABLE documents (source_id TEXT, url TEXT, title TEXT, text TEXT,"
            " content_hash TEXT, links TEXT, relevant INTEGER, depth INTEGER, etag TEXT,"
            " last_modified TEXT, fetched_at TEXT, checked_at TEXT)"
        )
        conn.execute("PRAGMA user_version = 1")
    init_db(path)
    with closing(connect(path)) as conn:
        columns = {r[1] for r in conn.execute("PRAGMA table_info(documents)")}
        assert {"week", "section"} <= columns
        assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
