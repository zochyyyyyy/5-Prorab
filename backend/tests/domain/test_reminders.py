from app.core.clock import parse
from app.domain.reminders import default_settings, reminder_times

NOW = parse("2026-11-29T20:00:00+01:00")


def iso(times):
    return [t.isoformat() for t in times]


def test_assignment_defaults():
    deadline = parse("2026-12-03T23:59:00+01:00")  # Thursday
    assert iso(reminder_times(deadline, "assignment", "UX", default_settings(), NOW)) == [
        "2026-11-30T18:00:00+01:00",  # 72 h before, moved to 18:00
        "2026-12-02T18:00:00+01:00",  # 24 h before
        "2026-12-03T08:00:00+01:00",  # on the day, day_of_at_time
    ]


def test_course_override_replaces_offsets():
    deadline = parse("2026-12-10T23:59:00+01:00")
    times = reminder_times(deadline, "assignment", "KP", default_settings(), NOW)
    assert iso(times) == ["2026-12-03T18:00:00+01:00", "2026-12-09T18:00:00+01:00"]


def test_past_reminders_are_dropped():
    deadline = parse("2026-11-30T23:59:00+01:00")
    times = reminder_times(deadline, "assignment", "UX", default_settings(), NOW)
    assert iso(times) == ["2026-11-30T08:00:00+01:00"]


def test_quiet_hours_move_reminder():
    settings = default_settings()
    settings["rules"] = [{"kind": "test", "offsets_hours": [2]}]
    deadline = parse("2026-12-03T00:30:00+01:00")  # 2 h before = 22:30, inside 22:00–07:00
    times = reminder_times(deadline, "test", "UX", settings, NOW)
    assert iso(times) == ["2026-12-02T21:59:00+01:00"], "end of quiet hours is past the deadline"

    deadline = parse("2026-12-03T10:00:00+01:00")  # 2 h before = 08:00, outside quiet hours
    assert iso(reminder_times(deadline, "test", "UX", settings, NOW)) == [
        "2026-12-03T08:00:00+01:00"
    ]

    deadline = parse("2026-12-03T08:00:00+01:00")  # 06:00 is quiet, 07:00 is still before deadline
    assert iso(reminder_times(deadline, "test", "UX", settings, NOW)) == [
        "2026-12-03T07:00:00+01:00"
    ]


def test_unknown_kind_has_no_reminders():
    deadline = parse("2026-12-03T23:59:00+01:00")
    assert reminder_times(deadline, "other", "UX", default_settings(), NOW) == []
