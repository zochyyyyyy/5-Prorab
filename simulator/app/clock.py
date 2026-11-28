"""Simulated clock: real time in Europe/Bratislava, overridable with the SIM_NOW env variable."""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Bratislava")


def parse_iso(value: str) -> datetime:
    """Parse an ISO 8601 date/datetime. Naive values are interpreted as Europe/Bratislava."""
    dt = datetime.fromisoformat(value.strip())
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def now() -> datetime:
    """Current simulated time. SIM_NOW (ISO datetime) freezes the clock for tests and demos."""
    raw = os.environ.get("SIM_NOW", "").strip()
    if raw:
        try:
            return parse_iso(raw)
        except ValueError as exc:
            raise ValueError(f"Invalid SIM_NOW={raw!r}, expected ISO datetime") from exc
    return datetime.now(TZ).replace(microsecond=0)


def base_monday_for(moment: datetime) -> date:
    """Monday of the current ISO week; on Saturday/Sunday the NEXT Monday.

    The persona checks the coming week on Sunday evening, so the weekend already
    belongs to the upcoming week.
    """
    day = moment.astimezone(TZ).date()
    if day.weekday() >= 5:
        return day + timedelta(days=7 - day.weekday())
    return day - timedelta(days=day.weekday())
