"""Moodle, mail, MAIS and timetable from a fake simulator -> tasks, with a conflict between a
teacher's mail and Moodle and a relative mail deadline resolved from the timetable."""

from contextlib import closing
from datetime import datetime

import pytest

from app.core import clock
from app.scrapers.portals import simulator as portals
from app.services.sync import run_sync
from app.storage.db import connect
from app.storage.repositories import sources as sources_repo
from tests.services.test_sync import item

WED = datetime(2026, 12, 2, 23, 59, tzinfo=clock.TZ)
ASSIGNMENT = {
    "id": 2302,
    "name": "Zadanie – časť 2: Prototyp",
    "duedate": int(WED.timestamp()),
    "grade": 15,
    "intro": "<p>Interaktívny prototyp.</p>",
}
MAIL = {
    "id": "msg-001",
    "from_name": "doc. Vzorový",
    "subject": "UX – posun termínu časť 2",
    "date": "2026-11-27T10:00:00+01:00",
    "body": "Časť 2 zadania odovzdajte do piatku 4.12. 23:59.",
    "system": "teacher",
}
TERM = {
    "id": 4,
    "course_code": "MSP",
    "kind": "riadny",
    "date": "2027-01-11T08:00:00+01:00",
    "room": "BN 3.14",
    "capacity": 30,
    "registered": 28,
    "registration_close": "2027-01-08T12:00:00+01:00",
    "registration_state": "open",
    "is_registered": False,
    "note": "Ústna skúška.",
}


class FakeSimulator:
    def __init__(self):
        self.down = False
        self.submitted = False

    def __call__(self, settings, path, **params):
        if self.down:
            raise portals.PortalError("simulator unreachable: ConnectError")
        if path.startswith("/moodle"):
            if params["wsfunction"] == "mod_assign_get_assignments":
                return {"courses": [{"shortname": "UX", "assignments": [ASSIGNMENT]}]}
            if params["wsfunction"] == "gradereport_user_get_grade_items":
                items = [
                    {"itemtype": "mod", "graderaw": 4.0, "grademax": 10.0},
                    {"itemtype": "mod", "graderaw": None, "grademax": 15.0},
                    {"itemtype": "course", "graderaw": 4.0, "grademax": 50.0},
                ]
                return {"usergrades": [{"gradeitems": items}]}
            status = "submitted" if self.submitted else "new"
            return {"lastattempt": {"submission": {"status": status}}}
        if path == "/mais/api/enrollments":
            return [
                {
                    "course_code": "MSP",
                    "credits": 5,
                    "pass_rules": "min. 25 z 50",
                    "points_needed": 25,
                    "points_max": 50,
                    "moodle_course_id": 202,
                }
            ]
        if path == "/mail/api/messages":
            return [MAIL]
        if path == "/mais/api/exam-terms":
            later = {**TERM, "id": 5, "registration_close": "2027-01-20T12:00:00+01:00"}
            return [later, TERM]
        if path == "/timetable.json":
            return {
                "slots": [
                    {"type": "lab", "course_code": "SMART-IoT", "weekday": 1, "start": "13:00"}
                ]
            }
        raise AssertionError(path)


def test_a_repeated_date_is_credited_to_moodle(monkeypatch, sim, settings):
    def two_mails(text, source, reference):
        moved = mail_extractor(text, source, reference)[0]
        repeat = {**moved, "deadline": "2026-12-02T23:59:00+01:00", "title": "Zadanie časť 2"}
        repeat["evidence"] = [{**moved["evidence"][0], "quote": "do piatku 4.12. 23:59"}]
        return [repeat, moved]

    run_sync(settings, extractor=two_mails)
    values = by_kind(settings)["assignment"]["conflict"]["values"]
    assert [v["source_id"] for v in values] == ["src_moodle", "src_mail"]


def mail_extractor(text, source, reference):
    assert source["type"] == "mail" and source["published_at"] == MAIL["date"]
    assert reference.isoformat() == "2026-11-27", "relative dates count from the mail's date"
    found = item("Zadanie časť 2", "do piatku 4.12. 23:59", "do piatku 4.12. 23:59", 15, source)
    found.update(deadline="2026-12-04T23:59:00+01:00", deadline_relative=False)
    found["evidence"][0]["source_type"] = "mail"
    return [found]


@pytest.fixture
def sim(monkeypatch, settings, db):
    fake = FakeSimulator()
    monkeypatch.setattr(portals, "_get", fake)
    sources_repo.ensure_portals(db, settings.sim_public_url)
    return fake


def by_kind(settings):
    from app.services import tasks as task_views

    with closing(connect(settings.database_path)) as conn:
        return {t["kind"]: t for t in task_views.list_tasks(conn)}


def test_portals_become_tasks(sim, settings):
    result = run_sync(settings, extractor=mail_extractor)
    statuses = {s["source_id"]: s["status"] for s in result["sources"]}
    assert all(statuses[s] == "ok" for s in ("src_moodle", "src_mail", "src_mais", "src_timetable"))
    with closing(connect(settings.database_path)) as conn:
        assert sources_repo.get(conn, "src_timetable")["last_synced_at"], "timetable was checked"

    tasks = by_kind(settings)
    ux = tasks["assignment"]
    assert ux["course_code"] == "UX" and ux["points_max"] == 15
    assert "conflict" in ux["flags"], "the teacher's mail moves the Moodle deadline"
    assert {v["source_id"] for v in ux["conflict"]["values"]} == {"src_moodle", "src_mail"}
    assert ux["deadline"] == "2026-12-02T23:59:00+01:00", "earliest date until the student decides"
    assert ux["submission_status"] == "not_submitted"

    exam = tasks["exam_registration"]
    assert exam["course_code"] == "MSP" and exam["deadline"] == "2027-01-08T12:00:00+01:00"
    assert exam["submit_where"] == "MAIS" and exam["flags"] == ["new"]
    assert exam["title"] == "Prihlásiť sa na skúšku MSP" and "28/30" in exam["description"]


def test_moodle_items_skip_the_ai_and_mails_are_extracted_once(sim, settings):
    calls = []

    def counting(text, source, reference):
        calls.append(source["type"])
        return mail_extractor(text, source, reference)

    run_sync(settings, extractor=counting)
    run_sync(settings, extractor=counting)
    assert calls == ["mail"]


def test_submission_status_follows_moodle(sim, settings):
    run_sync(settings, extractor=mail_extractor)
    sim.submitted = True
    run_sync(settings, extractor=mail_extractor)
    ux = by_kind(settings)["assignment"]
    assert (ux["submission_status"], ux["status"]) == ("submitted", "done")


def test_syncing_one_source_keeps_what_the_others_said(sim, settings):
    def change_count():
        with closing(connect(settings.database_path)) as conn:
            return conn.execute("SELECT COUNT(*) FROM changes").fetchone()[0]

    run_sync(settings, extractor=mail_extractor)
    before, changes = by_kind(settings)["assignment"], change_count()

    run_sync(settings, ["src_mail"], extractor=mail_extractor)
    ux = by_kind(settings)["assignment"]
    assert "conflict" in ux["flags"], "Moodle still disagrees with the mail"
    assert {v["source_id"] for v in ux["conflict"]["values"]} == {"src_moodle", "src_mail"}
    assert ux["deadline"] == before["deadline"]
    assert ux["submission_status"] == before["submission_status"]
    assert change_count() == changes, "nothing changed, so nothing is reported"


def test_simulator_down_keeps_previous_tasks(sim, settings):
    run_sync(settings, extractor=mail_extractor)
    sim.down = True
    for _ in range(3):
        result = run_sync(settings, extractor=mail_extractor)
    moodle = next(s for s in result["sources"] if s["source_id"] == "src_moodle")
    assert moodle["error"].startswith("simulator unreachable")
    assert "assignment" in by_kind(settings), "a source that fails keeps its previous results"


def test_timetable_gives_lab_times(sim, settings):
    labs = portals.timetable_labs(settings)
    assert (labs["SMART-IoT"].weekday, labs["SMART-IoT"].start.isoformat()) == (1, "13:00:00")


def test_course_points_from_mais_and_moodle(sim, settings):
    from app.services.sync import PORTAL_COURSES_KEY
    from app.storage.repositories import kv

    run_sync(settings, extractor=mail_extractor)
    with closing(connect(settings.database_path)) as conn:
        msp = kv.get(conn, PORTAL_COURSES_KEY)["MSP"]
    assert (msp["points_current"], msp["points_max_so_far"], msp["points_needed"]) == (4, 10, 25)
    assert [t["id"] for t in msp["exam_terms"]] == ["ext_5", "ext_4"]


@pytest.mark.parametrize(
    "current,so_far,status",
    [(30, 40, "passed"), (4, 10, "at_risk"), (8, 10, "on_track"), (5, 45, "failed")],
)
def test_pass_status(current, so_far, status):
    from app.domain.courses import pass_status

    assert pass_status(current, so_far, 25, 50) == status
