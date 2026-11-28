"""Simulated clock in Europe/Bratislava: real time + an offset set live by the time machine
(PUT /admin/api/clock, normally driven by the backend so both share one "now").
SIM_NOW (ISO datetime) freezes the clock completely for tests."""

from __future__ import annotations

import os
import threading
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Bratislava")

_offset = timedelta(0)
_lock = threading.Lock()


def parse_iso(value: str) -> datetime:
    """Parse an ISO 8601 date/datetime. Naive values are interpreted as Europe/Bratislava."""
    dt = datetime.fromisoformat(value.strip())
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def real_now() -> datetime:
    return datetime.now(TZ).replace(microsecond=0)


def frozen() -> bool:
    return bool(os.environ.get("SIM_NOW", "").strip())


def now() -> datetime:
    """Current simulated time."""
    raw = os.environ.get("SIM_NOW", "").strip()
    if raw:
        try:
            return parse_iso(raw)
        except ValueError as exc:
            raise ValueError(f"Invalid SIM_NOW={raw!r}, expected ISO datetime") from exc
    with _lock:
        return real_now() + _offset


def offset() -> timedelta:
    with _lock:
        return _offset


def travel_to(moment: datetime | None) -> None:
    """Make now() equal `moment` from this instant on; None = back to real time."""
    global _offset
    with _lock:
        _offset = timedelta(0) if moment is None else moment - real_now()


def base_monday_for(moment: datetime) -> date:
    """Monday of the current ISO week; on Saturday/Sunday the NEXT Monday.

    The persona checks the coming week on Sunday evening, so the weekend already
    belongs to the upcoming week.
    """
    day = moment.astimezone(TZ).date()
    if day.weekday() >= 5:
        return day + timedelta(days=7 - day.weekday())
    return day - timedelta(days=day.weekday())
