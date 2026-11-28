"""Formatting helpers (ISO, unix time, Slovak dates and numbers)."""

from __future__ import annotations

from datetime import date, datetime

from .clock import TZ

WEEKDAYS_SK = ("pondelok", "utorok", "streda", "štvrtok", "piatok", "sobota", "nedeľa")


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(TZ).isoformat(timespec="seconds") if dt else None


def unix(dt: datetime | None) -> int:
    return int(dt.timestamp()) if dt else 0


def local_input(dt: datetime | None) -> str | None:
    """Value for an HTML datetime-local input (Europe/Bratislava wall time)."""
    return dt.astimezone(TZ).strftime("%Y-%m-%dT%H:%M") if dt else None


def _as_date(value: date | datetime) -> date:
    if isinstance(value, datetime):
        return value.astimezone(TZ).date()
    return value


def weekday_sk(value: date | datetime) -> str:
    return WEEKDAYS_SK[_as_date(value).weekday()]


def dm(value: date | datetime) -> str:
    d = _as_date(value)
    return f"{d.day}. {d.month}."


def dmy(value: date | datetime) -> str:
    d = _as_date(value)
    return f"{d.day}. {d.month}. {d.year}"


def date_sk(value: date | datetime) -> str:
    return f"{weekday_sk(value)} {dmy(value)}"


def datetime_sk(dt: datetime) -> str:
    local = dt.astimezone(TZ)
    return f"{weekday_sk(local)} {dmy(local)} o {local:%H:%M}"


def num_sk(value: float, decimals: int = 2) -> str:
    return f"{value:.{decimals}f}".replace(".", ",")


def points_sk(value: float) -> str:
    """9 -> '9', 9.5 -> '9,5'."""
    if float(value).is_integer():
        return str(int(value))
    return f"{value:g}".replace(".", ",")
