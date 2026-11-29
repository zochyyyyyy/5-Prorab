"""SQLite access: one connection per request/job, explicit transactions, schema versioning."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

SCHEMA_VERSION = 3
SCHEMA = (Path(__file__).with_name("schema.sql")).read_text(encoding="utf-8")
# version -> statements that bring a database from the previous version to it
MIGRATIONS = {
    2: [
        "ALTER TABLE documents ADD COLUMN week INTEGER",
        "ALTER TABLE documents ADD COLUMN section TEXT NOT NULL DEFAULT ''",
    ],
    3: ["SCHEMA"],  # accounts: the schema file only adds tables that are missing
}


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    # isolation_level=None: autocommit unless a transaction() is open.
    # check_same_thread=False: FastAPI may run a dependency and its endpoint in different threads;
    # a connection is still used by one request at a time.
    conn = sqlite3.connect(path, timeout=10, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def init_db(path: Path) -> None:
    with closing(connect(path)) as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"database schema {version} is newer than this code ({SCHEMA_VERSION})"
            )
        if version == 0:  # new database: the schema file is always the latest version
            conn.executescript(SCHEMA)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            return
        for target in range(version + 1, SCHEMA_VERSION + 1):
            for statement in MIGRATIONS[target]:
                if statement == "SCHEMA":
                    conn.executescript(SCHEMA)
                else:
                    conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {target}")


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def loads(value: str | None, default: object = None) -> object:
    return default if value is None else json.loads(value)
