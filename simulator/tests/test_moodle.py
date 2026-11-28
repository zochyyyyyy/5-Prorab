from datetime import datetime, timedelta

import pytest

from app.clock import TZ
from app.moodle import FUNCTIONS, parse_params
from tests.conftest import WS_URL, ws

INVALID_TOKEN = {
    "exception": "moodle_exception",
    "errorcode": "invalidtoken",
    "message": "Invalid token - token not found",
}


def test_parse_params_php_arrays() -> None:
    parsed = parse_params(
        [
            ("courseids[0]", "201"),
            ("courseids[1]", "203"),
            ("ids[]", "a"),
            ("ids[]", "b"),
            ("options[0][name]", "x"),
            ("options[0][value]", "1"),
            ("plain", "v"),
        ]
    )
    assert parsed["courseids"] == ["201", "203"]
    assert parsed["ids"] == ["a", "b"]
    assert parsed["options"] == [{"name": "x", "value": "1"}]
    assert parsed["plain"] == "v"


@pytest.mark.parametrize("method", ["get", "post"])
def test_invalid_token_is_moodle_style_http_200(client, method: str) -> None:
    assert ws(client, "core_webservice_get_site_info", method=method, token="wrong") == (
        INVALID_TOKEN
    )
    response = client.get(WS_URL, params={"wsfunction": "core_webservice_get_site_info"})
    assert response.status_code == 200 and response.json() == INVALID_TOKEN


def test_custom_token_from_env(client, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIM_MOODLE_TOKEN", "secret-123")
    assert ws(client, "core_webservice_get_site_info") == INVALID_TOKEN
    assert ws(client, "core_webservice_get_site_info", token="secret-123")["userid"] == 100001


def test_unknown_function(client) -> None:
    body = ws(client, "core_does_not_exist")
    assert body["exception"] == "dml_missing_record_exception"
    assert body["errorcode"] == "invalidrecord"


def test_site_info(client) -> None:
    body = ws(client, "core_webservice_get_site_info")
    assert body["sitename"] == "TUKE Moodle SIMULATION"
    assert body["userid"] == 100001
    assert body["fullname"] == "Jana Študentová"
    assert {f["name"] for f in body["functions"]} == set(FUNCTIONS)


def test_users_courses(client) -> None:
    courses = ws(client, "core_enrol_get_users_courses", userid=100001)
    assert len(courses) == 5
    for c in courses:
        assert {"id", "shortname", "fullname", "visible"} <= set(c)
    assert {c["shortname"] for c in courses} == {"ISI", "MSP", "UX", "SMART-IoT", "BProj"}
    assert ws(client, "core_enrol_get_users_courses", userid=1) == []
    missing = ws(client, "core_enrol_get_users_courses")
    assert missing["errorcode"] == "invalidparameter"


@pytest.mark.parametrize("method", ["get", "post"])
def test_get_assignments_shape(client, method: str) -> None:
    body = ws(
        client,
        "mod_assign_get_assignments",
        method=method,
        **{"courseids[0]": "203", "courseids[1]": "999"},
    )
    assert set(body) == {"courses", "warnings"}
    assert [c["id"] for c in body["courses"]] == [203]
    course = body["courses"][0]
    assert {"id", "fullname", "shortname", "assignments"} <= set(course)
    a = course["assignments"][0]
    keys = {"id", "cmid", "course", "name", "intro", "duedate"}
    keys |= {"allowsubmissionsfromdate", "cutoffdate", "grade"}
    assert keys <= set(a)
    assert isinstance(a["duedate"], int) and a["course"] == 203
    assert a["intro"].startswith("<p>")
    assert body["warnings"][0]["itemid"] == 999


def test_get_assignments_all_courses_hides_unpublished(client) -> None:
    body = ws(client, "mod_assign_get_assignments")
    assert len(body["courses"]) == 5
    ids = {a["id"] for c in body["courses"] for a in c["assignments"]}
    assert 2105 not in ids  # announced only by mail
    assert {2101, 2302, 2203, 2403, 2502} <= ids


def test_submission_status(client) -> None:
    new = ws(client, "mod_assign_get_submission_status", assignid=2103)
    assert new["lastattempt"]["submission"]["status"] == "new"
    assert "feedback" not in new
    graded = ws(client, "mod_assign_get_submission_status", assignid=2101)
    assert graded["lastattempt"]["submission"]["status"] == "submitted"
    assert graded["lastattempt"]["submission"]["timemodified"] > 0
    assert graded["feedback"]["grade"]["grade"] == "4.00000"
    assert graded["feedback"]["plugins"][0]["type"] == "comments"
    ungraded = ws(client, "mod_assign_get_submission_status", assignid=2202)
    assert ungraded["lastattempt"]["submission"]["status"] == "submitted"
    assert "feedback" not in ungraded
    assert ws(client, "mod_assign_get_submission_status", assignid=2105)["errorcode"] == (
        "invalidrecord"
    )
    assert ws(client, "mod_assign_get_submission_status")["errorcode"] == "invalidparameter"


def test_calendar_action_events(client) -> None:
    monday = datetime(2026, 11, 30, tzinfo=TZ)
    body = ws(
        client,
        "core_calendar_get_action_events_by_timesort",
        timesortfrom=int(monday.timestamp()),
        timesortto=int((monday + timedelta(days=7)).timestamp()),
        limitnum=20,
    )
    events = body["events"]
    assert [e["instance"] for e in events] == [2403, 2302, 2203, 2502, 2103]
    e = events[0]
    keys = {"id", "name", "eventtype", "timesort", "course", "url", "instance"}
    assert keys <= set(e)
    assert e["eventtype"] == "due" and e["modulename"] == "assign"
    assert {"id", "fullname"} <= set(e["course"])
    assert body["firstid"] == events[0]["id"] and body["lastid"] == events[-1]["id"]
    limited = ws(
        client,
        "core_calendar_get_action_events_by_timesort",
        timesortfrom=int(monday.timestamp()),
        limitnum=2,
    )
    assert len(limited["events"]) == 2
    after = ws(
        client,
        "core_calendar_get_action_events_by_timesort",
        timesortfrom=int(monday.timestamp()),
        aftereventid=limited["lastid"],
        limitnum=1,
    )
    assert after["events"][0]["instance"] == 2203


def test_calendar_skips_submitted(client) -> None:
    body = ws(client, "core_calendar_get_action_events_by_timesort", timesortfrom=0)
    instances = {e["instance"] for e in body["events"]}
    assert 2202 not in instances and 2101 not in instances
    overdue = next(e for e in body["events"] if e["instance"] == 2102)
    assert overdue["overdue"] is True


def test_grade_items(client) -> None:
    body = ws(client, "gradereport_user_get_grade_items", courseid=201, userid=100001)
    usergrade = body["usergrades"][0]
    assert usergrade["courseid"] == 201 and usergrade["userid"] == 100001
    items = usergrade["gradeitems"]
    for item in items:
        assert {"id", "itemname", "graderaw", "grademax", "percentageformatted"} <= set(item)
    by_name = {i["itemname"]: i for i in items}
    assert by_name["Zadanie 1 – Prehľadávanie stavového priestoru"]["graderaw"] == 4.0
    assert by_name["Zadanie 1 – Prehľadávanie stavového priestoru"]["percentageformatted"] == (
        "40,00 %"
    )
    assert by_name["Priebežný test"]["itemtype"] == "manual"
    total = items[-1]
    assert total["itemtype"] == "course" and total["graderaw"] == 9.0 and total["grademax"] == 50
    assert ws(client, "gradereport_user_get_grade_items", courseid=999)["errorcode"] == (
        "invalidrecord"
    )
