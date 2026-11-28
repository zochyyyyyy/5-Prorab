"""Current time in Europe/Bratislava; APP_NOW (ISO datetime) freezes it for tests and demos."""

import os
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Bratislava")


def parse(value: str) -> datetime:
    """ISO 8601 date/datetime; naive values are Europe/Bratislava."""
    dt = datetime.fromisoformat(value.strip())
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def now() -> datetime:
    raw = os.getenv("APP_NOW")
    if raw:
        return parse(raw)
    return datetime.now(TZ).replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.astimezone(TZ).isoformat(timespec="seconds")
