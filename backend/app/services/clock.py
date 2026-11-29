"""Time machine for demos: "it is week 6 now" for the backend AND the portal simulator, after
which time keeps running from there. Going forward is a normal sync (what was published
since then shows up as new); going back rebuilds the task list, because the future is not
known yet at that point."""

import logging
from datetime import datetime, time, timedelta

import httpx

from app.core import clock
from app.core.config import Settings, get_settings
from app.domain.semester import Semester
from app.services.sync import SyncInProgress, run_sync
from app.storage.db import connect, transaction
from app.storage.repositories import kv

log = logging.getLogger(__name__)

KEY = "clock_offset_s"
WEEK_STARTS_AT = time(8, 0)


def load(settings: Settings) -> None:
    """Restore the time machine after a restart."""
    conn = connect(settings.database_path)
    try:
        clock.set_offset(timedelta(seconds=float(kv.get(conn, KEY, 0) or 0)))
    finally:
        conn.close()


def status(settings: Settings) -> dict:
    semester = Semester.from_profile(settings.semester)
    now = clock.now()
    return {
        "now": clock.iso(now),
        "real_now": clock.iso(clock.real_now()),
        "offset_seconds": int(clock.offset().total_seconds()),
        "frozen": bool(get_settings().app_now),
        "current_week": semester.current_week(now),
        "weeks": semester.weeks,
    }


def monday_of(settings: Settings, week: int) -> datetime:
    semester = Semester.from_profile(settings.semester)
    return datetime.combine(semester.monday(week), WEEK_STARTS_AT, tzinfo=clock.TZ)


def _tell_simulator(settings: Settings, moment: datetime | None) -> str:
    url = settings.sim_base_url.rstrip("/") + "/admin/api/clock"
    try:
        if moment is None:
            resp = httpx.delete(url, timeout=3)
        else:
            resp = httpx.put(url, json={"now": clock.iso(moment)}, timeout=3)
    except httpx.HTTPError as exc:
        log.info("simulator clock not updated: %s", type(exc).__name__)
        return "unreachable"
    return "ok" if resp.status_code < 300 else f"error {resp.status_code}"


def _rebuild(settings: Settings) -> None:
    conn = connect(settings.database_path)
    try:
        with transaction(conn):
            for table in ("tasks", "changes", "syncs"):
                conn.execute(f"DELETE FROM {table}")
    finally:
        conn.close()


def travel(settings: Settings, moment: datetime | None) -> dict:
    """moment=None goes back to real time."""
    before = clock.now()
    if moment is None:
        clock.set_offset(timedelta(0))
    else:
        clock.travel_to(moment)
    conn = connect(settings.database_path)
    try:
        kv.put(conn, KEY, clock.offset().total_seconds())
    finally:
        conn.close()
    simulator = _tell_simulator(settings, moment)
    if clock.now() < before:
        _rebuild(settings)
    try:
        sync = run_sync(settings)
        # the simulator rebuilt its state for the new day: what it no longer has goes now,
        # not after the usual second sync without it (the first sync's counts are reported)
        after = run_sync(settings)
        sync = {**sync, "tasks_total": after["tasks_total"], "conflicts": after["conflicts"]}
    except SyncInProgress:
        sync = None  # the running sync already sees the new time; the next one catches up
    return {**status(settings), "simulator": simulator, "sync": sync}
