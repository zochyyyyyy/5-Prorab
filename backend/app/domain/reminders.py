"""When to remind about one deadline, from the student's ReminderSettings (CONTRACT.md)."""

from copy import deepcopy
from datetime import datetime, time, timedelta

DEFAULT_REMINDER_SETTINGS: dict = {
    "rules": [
        {
            "kind": "assignment",
            "offsets_hours": [72, 24, 0],
            "at_time": "18:00",
            "day_of_at_time": "08:00",
        },
        {"kind": "test", "offsets_hours": [168, 48, 24], "at_time": "18:00"},
        {"kind": "exam", "offsets_hours": [336, 168, 48, 24], "at_time": "18:00"},
    ],
    "course_overrides": [{"course_code": "KP", "kind": "assignment", "offsets_hours": [168, 24]}],
    "instant": ["deadline_changed", "created", "conflict", "exam_registration"],
    "weekly_digest": {"enabled": True, "weekday": 6, "time": "18:00"},
    "quiet_hours": {"from": "22:00", "to": "07:00"},
    "channels": {"discord": True, "web_push": False},
}


def default_settings() -> dict:
    return deepcopy(DEFAULT_REMINDER_SETTINGS)


def _hm(value: str) -> time:
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def _at(day: datetime, value: str) -> datetime:
    return datetime.combine(day.date(), _hm(value), tzinfo=day.tzinfo)


def _in_quiet(t: datetime, start: time, end: time) -> bool:
    if start <= end:
        return start <= t.time() < end
    return t.time() >= start or t.time() < end


def _shift_out_of_quiet(t: datetime, deadline: datetime, quiet: dict | None) -> datetime:
    """Move a reminder out of quiet hours: to their end, or just before they start if the end
    would already be past the deadline."""
    if not quiet:
        return t
    start, end = _hm(quiet["from"]), _hm(quiet["to"])
    if not _in_quiet(t, start, end):
        return t
    after = datetime.combine(t.date(), end, tzinfo=t.tzinfo)
    if after <= t:
        after += timedelta(days=1)
    if after < deadline:
        return after
    before = datetime.combine(t.date(), start, tzinfo=t.tzinfo)
    if before > t:
        before -= timedelta(days=1)
    return before - timedelta(minutes=1)


def reminder_times(
    deadline: datetime, kind: str, course_code: str, settings: dict, now: datetime
) -> list[datetime]:
    rule = next((r for r in settings.get("rules", []) if r.get("kind") == kind), None)
    override = next(
        (
            o
            for o in settings.get("course_overrides", [])
            if o.get("course_code") == course_code and o.get("kind") == kind
        ),
        None,
    )
    if rule is None and override is None:
        return []
    offsets = (override or rule)["offsets_hours"]
    at_time = (rule or {}).get("at_time")
    day_of = (rule or {}).get("day_of_at_time") or at_time

    times: set[datetime] = set()
    for hours in offsets:
        if hours == 0:
            t = _at(deadline, day_of) if day_of else deadline - timedelta(hours=1)
            if t >= deadline:
                t = deadline - timedelta(hours=1)
        else:
            t = deadline - timedelta(hours=hours)
            if at_time and hours >= 24:
                t = _at(t, at_time)
        t = _shift_out_of_quiet(t, deadline, settings.get("quiet_hours"))
        if now < t < deadline:
            times.add(t)
    return sorted(times)
