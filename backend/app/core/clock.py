"""Current time in Europe/Bratislava; APP_NOW freezes it for tests and demos."""

from datetime import datetime
from zoneinfo import ZoneInfo

from app.core.constants import TIMEZONE

TZ = ZoneInfo(TIMEZONE)


def parse(value: str) -> datetime:
    """ISO 8601 date/datetime; naive values are Europe/Bratislava."""
    dt = datetime.fromisoformat(value.strip())
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def now() -> datetime:
    from app.core.config import get_settings

    frozen = get_settings().app_now
    if frozen:
        return parse(frozen)
    return datetime.now(TZ).replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.astimezone(TZ).isoformat(timespec="seconds")
