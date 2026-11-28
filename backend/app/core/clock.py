"""The one clock of the app, in Europe/Bratislava.

now() = real time + an offset set by the time machine (PUT /api/clock), so after "it is week 6
now" time keeps running from there. APP_NOW (ISO datetime) freezes the clock completely; tests
use it.
"""

import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.constants import TIMEZONE

TZ = ZoneInfo(TIMEZONE)

_offset = timedelta(0)
_lock = threading.Lock()


def parse(value: str) -> datetime:
    """ISO 8601 date/datetime; naive values are Europe/Bratislava."""
    dt = datetime.fromisoformat(value.strip())
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def real_now() -> datetime:
    return datetime.now(TZ).replace(microsecond=0)


def now() -> datetime:
    from app.core.config import get_settings

    frozen = get_settings().app_now
    if frozen:
        return parse(frozen)
    with _lock:
        return real_now() + _offset


def offset() -> timedelta:
    with _lock:
        return _offset


def set_offset(value: timedelta) -> None:
    global _offset
    with _lock:
        _offset = value


def travel_to(moment: datetime) -> timedelta:
    """Make now() equal `moment` from this instant on; returns the new offset."""
    value = moment - real_now()
    set_offset(value)
    return value


def iso(dt: datetime) -> str:
    return dt.astimezone(TZ).isoformat(timespec="seconds")
