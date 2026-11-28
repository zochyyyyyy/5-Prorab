from datetime import date, datetime

import pytest

from app import clock
from app.clock import TZ


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        ("2026-11-23T08:00:00", date(2026, 11, 23)),  # Monday
        ("2026-11-25T12:00:00", date(2026, 11, 23)),  # Wednesday
        ("2026-11-27T23:59:00", date(2026, 11, 23)),  # Friday
        ("2026-11-28T10:00:00", date(2026, 11, 30)),  # Saturday -> next Monday
        ("2026-11-29T20:00:00", date(2026, 11, 30)),  # Sunday evening -> next Monday
        ("2026-11-29T23:30:00+00:00", date(2026, 11, 30)),  # UTC Sunday = Monday 00:30 local
    ],
)
def test_base_monday_weekend_rule(moment: str, expected: date) -> None:
    assert clock.base_monday_for(clock.parse_iso(moment)) == expected


def test_parse_iso_naive_is_bratislava_and_z_is_converted() -> None:
    naive = clock.parse_iso("2026-11-29T20:00:00")
    assert naive.tzinfo is not None and naive.utcoffset().total_seconds() == 3600
    utc = clock.parse_iso("2026-07-01T10:00:00Z")
    assert utc.hour == 12  # CEST
    assert utc.tzinfo == TZ


def test_sim_now_overrides_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIM_NOW", "2026-12-02T09:15:00")
    assert clock.now() == datetime(2026, 12, 2, 9, 15, tzinfo=TZ)
    monkeypatch.setenv("SIM_NOW", "not-a-date")
    with pytest.raises(ValueError, match="SIM_NOW"):
        clock.now()
    monkeypatch.delenv("SIM_NOW")
    assert abs((clock.now() - datetime.now(TZ)).total_seconds()) < 5


def test_health_reports_now_and_base_monday(make_client) -> None:
    body = make_client("2026-11-25T12:00:00").get("/health").json()
    assert body["status"] == "ok"
    assert body["base_monday"] == "2026-11-23"
    assert body["now"] == "2026-11-25T12:00:00+01:00"
    assert body["semester_week"] == 10


def test_health_without_sim_now_uses_real_clock(make_client) -> None:
    body = make_client(None).get("/health").json()
    assert body["status"] == "ok"
    assert abs((clock.parse_iso(body["now"]) - datetime.now(TZ)).total_seconds()) < 60


def test_semester_is_the_real_kpi_calendar(make_client) -> None:
    body = make_client("2026-11-28T12:00:00").get("/semester").json()
    assert {k: body[k] for k in ("name", "teaching_start", "teaching_end", "exam_start")} == {
        "name": "ZS 2026/2027",
        "teaching_start": "2026-09-21",
        "teaching_end": "2026-12-18",
        "exam_start": "2027-01-04",
    }
    assert body["exam_end"] == "2027-02-12"
    assert body["source"] == "https://schedule.kpi.fei.tuke.sk/"
    assert body["is_real"] is True and body["source_type"] == "real"
    assert body["current_week"] == 10  # 28 Nov 2026 is week 10
    assert body["base_week"] == 11
    week12 = next(w for w in body["teaching_weeks"] if w["week"] == 12)
    assert week12 == {
        "week": 12,
        "start": "2026-12-07",
        "end": "2026-12-13",
        "teaching_end": "2026-12-11",
    }


def test_semester_shifts_outside_teaching_period(make_client) -> None:
    client = make_client("2027-03-10T10:00:00")
    body = client.get("/semester").json()
    assert body["is_real"] is False and body["source_type"] == "simulated"
    assert body["base_week"] == 11  # story week preserved
    assert body["shift_weeks"] != 0
    # exam terms still fall inside the (shifted) exam window
    terms = client.get("/mais/api/exam-terms").json()
    for t in terms:
        assert body["exam_start"] <= t["date"][:10] <= body["exam_end"]


def test_relative_dates_respect_dst(client) -> None:
    state = client.get("/admin/api/state").json()
    by_id = {a["id"]: a for a in state["assignments"]}
    assert by_id[2101]["due"] == "2026-10-21T23:59:00+02:00"  # still summer time
    assert by_id[2103]["due"] == "2026-12-06T23:59:00+01:00"
