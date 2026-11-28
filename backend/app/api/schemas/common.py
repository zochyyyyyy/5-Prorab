"""Shared literal types of CONTRACT.md v2. Unknown text fields are "" (never null)."""

from datetime import datetime
from typing import Literal

SourceType = Literal["course_page", "moodle", "mais", "mail", "timetable"]
TaskKind = Literal["assignment", "test", "exam", "exam_registration", "project", "other"]
TaskStatus = Literal["proposed", "confirmed", "dismissed", "done"]
Flag = Literal["new", "changed", "conflict", "uncertain"]
ChangeKind = Literal["created", "deadline_changed", "updated", "removed", "conflict"]

HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


def require_offset(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("must be an ISO 8601 datetime") from exc
    if dt.tzinfo is None:
        raise ValueError("must include a UTC offset, e.g. 2026-12-03T23:59:00+01:00")
    return value
