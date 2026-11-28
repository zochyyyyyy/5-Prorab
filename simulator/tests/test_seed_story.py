"""The seed must tell the demo story on any run day."""

from datetime import timedelta

import pytest

from app.clock import parse_iso

EXPECTED_COURSES = {
    "ISI": "Inteligentné systémy v informatike",
    "MSP": "Manažment softvérových projektov",
    "UX": "Používateľské rozhrania a používateľský zážitok",
    "SMART-IoT": "Internet vecí a chytré zariadenia",
    "BProj": "Bakalársky projekt",
}


def test_courses_are_the_real_kpi_subjects(client) -> None:
    enrollments = client.get("/mais/api/enrollments").json()
    assert {e["course_code"]: e["course_name"] for e in enrollments} == EXPECTED_COURSES
    ux = next(e for e in enrollments if e["course_code"] == "UX")
    assert "21 zo 40" in ux["pass_rules"] and "troch priebežných častiach" in ux["pass_rules"]
    assert "60 bodov" in ux["pass_rules"]


@pytest.mark.parametrize(
    "now",
    [
        "2026-11-23T00:30:00",
        "2026-11-24T07:00:00",
        "2026-11-25T12:00:00",
        "2026-11-26T18:00:00",
        "2026-11-27T23:30:00",
        "2026-11-28T00:30:00",
        "2026-11-29T23:30:00",
        "2027-04-14T09:00:00",
    ],
)
def test_seed_mails_are_in_the_past_on_every_day(make_client, now: str) -> None:
    client = make_client(now)
    messages = client.get("/mail/api/messages").json()
    assert 25 <= len(messages) <= 30
    current = parse_iso(now)
    assert all(parse_iso(m["date"]) <= current for m in messages)


def test_mails_cover_all_systems_and_have_no_raw_placeholders(client) -> None:
    messages = client.get("/mail/api/messages").json()
    assert {m["system"] for m in messages} == {
        "teams",
        "moodle",
        "mais",
        "teacher",
        "faculty",
        "other",
    }
    for m in messages:
        for field in ("from_name", "from_email", "subject", "body", "to"):
            assert "{{" not in m[field] and "}}" not in m[field], (m["id"], field)
        assert m["from_email"].endswith("tuke-sim.sk")


def test_this_week_has_four_to_six_deadlines(client) -> None:
    state = client.get("/admin/api/state").json()
    monday = parse_iso(state["base_monday"])
    week_end = monday + timedelta(days=7)
    due = [
        a
        for a in state["assignments"]
        if a["published"] and monday <= parse_iso(a["due"]) < week_end
    ]
    assert 4 <= len(due) <= 6
    assert len({a["course_code"] for a in due}) >= 4


def test_one_course_is_close_to_failing(client) -> None:
    state = client.get("/admin/api/state").json()
    now = parse_iso(state["now"])
    at_risk = []
    for c in state["courses"]:
        open_points = sum(
            a["max_points"]
            for a in state["assignments"]
            if a["course_code"] == c["code"]
            and a["published"]
            and a["grade"] is None
            and parse_iso(a["due"]) > now
        )
        missing = c["points_needed"] - c["points_earned"]
        if open_points and missing / open_points >= 0.75:
            at_risk.append(c["code"])
    assert at_risk == ["ISI"]


def test_one_exam_term_is_almost_full(client) -> None:
    terms = client.get("/mais/api/exam-terms").json()
    almost_full = [t for t in terms if 0 < t["free"] <= 2 and not t["is_registered"]]
    assert almost_full and almost_full[0]["registered"] == 28 and almost_full[0]["capacity"] == 30


def test_exam_terms_inside_real_exam_period(client) -> None:
    semester = client.get("/semester").json()
    terms = client.get("/mais/api/exam-terms").json()
    assert len(terms) >= 8
    per_course: dict[str, int] = {}
    for t in terms:
        assert semester["exam_start"] <= t["date"][:10] <= semester["exam_end"]
        assert t["registration_open"] < t["registration_close"] < t["date"]
        per_course[t["course_code"]] = per_course.get(t["course_code"], 0) + 1
    assert all(2 <= n <= 3 for n in per_course.values())


def test_conflict_mail_disagrees_with_moodle(client) -> None:
    mail = client.get("/mail/api/messages/msg-001").json()
    state = client.get("/admin/api/state").json()
    moodle_due = next(a for a in state["assignments"] if a["id"] == 2302)
    assert moodle_due["name"] in mail["body"]
    assert parse_iso(moodle_due["due"]).weekday() == 2  # Moodle: Wednesday
    assert "piatka" in mail["body"]  # mail: Friday


def test_special_mail_cases_present(client) -> None:
    bodies = {m["id"]: m["body"] for m in client.get("/mail/api/messages").json()}
    assert "Do budúceho cvičenia" in bodies["msg-002"]
    assert "upresním neskôr" in bodies["msg-004"]
    assert "do Moodle v priebehu víkendu" in bodies["msg-005"]
    assert "termíny skúšok" in bodies["msg-006"]
    assert "do konca 13. týždňa" in bodies["msg-029"]
    state = client.get("/admin/api/state").json()
    announced = next(a for a in state["assignments"] if a["id"] == 2105)
    assert announced["published"] is False
    ux3 = next(a for a in state["assignments"] if a["id"] == 2303)
    assert "do konca 12. týždňa" in ux3["intro"]
    assert ux3["due"].startswith("2026-12-13T23:59")  # Sunday of semester week 12
