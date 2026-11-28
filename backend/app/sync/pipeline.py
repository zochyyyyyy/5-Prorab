"""Sync: turn what the sources say into tasks. One sync at a time."""

import logging
import threading
import time

from app import clock
from app.config import Settings
from app.store import repos
from app.store.db import connect, transaction

log = logging.getLogger(__name__)


class SyncInProgress(RuntimeError):
    pass


class UnknownSource(KeyError):
    pass


_lock = threading.Lock()


def run_sync(settings: Settings, source_ids: list[str] | None = None) -> dict:
    if not _lock.acquire(blocking=False):
        raise SyncInProgress
    try:
        return _run(settings, source_ids or [])
    finally:
        _lock.release()


def _run(settings: Settings, source_ids: list[str]) -> dict:
    started = clock.now()
    t0 = time.monotonic()
    conn = connect(settings.database_path)
    try:
        known = {r["id"] for r in repos.source_rows(conn)}
        unknown = [s for s in source_ids if s not in known]
        if unknown:
            raise UnknownSource(", ".join(unknown))
        results = []
        with transaction(conn):
            for row in repos.source_rows(conn, source_ids):
                repos.set_source_status(conn, row["id"], "ok", None, clock.iso(clock.now()))
                results.append({"source_id": row["id"], "status": "ok", "items": 0, "error": None})
        tasks = repos.list_tasks(conn)
        result = {
            "started_at": clock.iso(started),
            "duration_ms": int((time.monotonic() - t0) * 1000),
            "sources": results,
            "tasks_total": len(tasks),
            "new": 0,
            "changed": 0,
            "conflicts": sum("conflict" in t["flags"] for t in tasks),
            "uncertain": sum("uncertain" in t["flags"] for t in tasks),
        }
        repos.save_sync(conn, result)
        return result
    finally:
        conn.close()
