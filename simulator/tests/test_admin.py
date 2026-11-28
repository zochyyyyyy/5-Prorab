from datetime import timedelta

from app.clock import parse_iso
from tests.conftest import ws


def _moodle_due(client, aid: int) -> int:
    body = ws(client, "mod_assign_get_assignments")
    return next(a["duedate"] for c in body["courses"] for a in c["assignments"] if a["id"] == aid)


def test_patch_assignment_visible_in_moodle_and_events(client) -> None:
    before = _moodle_due(client, 2302)
    response = client.patch(
        "/admin/api/assignments/2302",
        json={"due_iso": "2026-12-04T23:59", "name": "Zadanie – časť 2 (upravené)"},
    )
    assert response.status_code == 200
    assert response.json()["due"] == "2026-12-04T23:59:00+01:00"
    after = _moodle_due(client, 2302)
    assert after - before == 2 * 24 * 3600
    events = client.get("/admin/api/events").json()
    last = events[-1]
    assert last["kind"] == "assignment.updated"
    assert last["ref"]["assignment_id"] == 2302
    assert {"id", "at", "kind", "description"} <= set(last)


def test_patch_status_and_grade(client) -> None:
    client.patch("/admin/api/assignments/2103", json={"status": "submitted", "grade": 9})
    status = ws(client, "mod_assign_get_submission_status", assignid=2103)
    assert status["lastattempt"]["submission"]["status"] == "submitted"
    assert status["feedback"]["grade"]["grade"] == "9.00000"
    client.patch("/admin/api/assignments/2103", json={"grade": None})
    assert "feedback" not in ws(client, "mod_assign_get_submission_status", assignid=2103)


def test_patch_validation_errors_use_error_shape(client) -> None:
    bad = client.patch("/admin/api/assignments/2302", json={"due_iso": "zajtra"})
    assert bad.status_code == 422 and "error" in bad.json()
    missing = client.patch("/admin/api/assignments/9999", json={"name": "x"})
    assert missing.status_code == 404 and "error" in missing.json()
    extra = client.patch("/admin/api/assignments/2302", json={"color": "red"})
    assert extra.status_code == 422 and "error" in extra.json()
    too_many = client.patch("/admin/api/assignments/2302", json={"grade": 99})
    assert too_many.status_code == 422


def test_patch_exam_term_visible_in_mais(client) -> None:
    response = client.patch("/admin/api/exam-terms/6", json={"registered": 39, "capacity": 40})
    assert response.status_code == 200
    term = client.get("/mais/api/exam-terms/6").json()
    assert term["registered"] == 39 and term["free"] == 1
    assert client.get("/admin/api/events").json()[-1]["kind"] == "exam_term.updated"
    bad = client.patch("/admin/api/exam-terms/6", json={"registered": 41})
    assert bad.status_code == 422 and "error" in bad.json()


def test_post_mail_shows_up_first(client) -> None:
    response = client.post(
        "/admin/api/mail",
        json={
            "from_name": "Ing. Test",
            "subject": "Zmena miestnosti",
            "body": "Ahoj",
            "system": "teams",
        },
    )
    assert response.status_code == 201
    created = response.json()
    messages = client.get("/mail/api/messages").json()
    assert messages[0]["id"] == created["id"]
    assert messages[0]["system"] == "teams"
    assert client.get("/admin/api/events").json()[-1]["kind"] == "mail.received"
    bad = client.post("/admin/api/mail", json={"from_name": "x", "subject": "y", "system": "fax"})
    assert bad.status_code == 422


def test_scenario_move_deadline(client) -> None:
    old = _moodle_due(client, 2203)
    count = len(client.get("/mail/api/messages").json())
    result = client.post("/admin/api/scenarios/move-deadline").json()
    assert result["applied"] is True
    assert _moodle_due(client, 2203) - old == 2 * 24 * 3600
    messages = client.get("/mail/api/messages").json()
    assert len(messages) == count + 1
    assert "posun termínu" in messages[0]["subject"] and "Pôvodný termín" in messages[0]["body"]
    kinds = [e["kind"] for e in client.get("/admin/api/events").json()]
    assert {"assignment.updated", "mail.received", "scenario.applied"} <= set(kinds)


def test_scenario_new_assignment(client) -> None:
    result = client.post("/admin/api/scenarios/new-assignment").json()
    assert result["applied"] is True
    body = ws(client, "mod_assign_get_assignments", **{"courseids[0]": "201"})
    assert 2105 in {a["id"] for a in body["courses"][0]["assignments"]}
    again = client.post("/admin/api/scenarios/new-assignment").json()
    assert again["applied"] is False


def test_scenario_exam_filling_up(client) -> None:
    result = client.post("/admin/api/scenarios/exam-filling-up").json()
    assert result["applied"] is True
    term = client.get("/mais/api/exam-terms/1").json()
    assert term["registered"] == term["capacity"] - 1


def test_scenario_grade_published(client) -> None:
    result = client.post("/admin/api/scenarios/grade-published").json()
    assert result["applied"] is True
    status = ws(client, "mod_assign_get_submission_status", assignid=2202)
    assert status["feedback"]["grade"]["grade"] == "11.00000"
    assert client.get("/mail/api/messages").json()[0]["subject"].startswith("Ohodnotené")


def test_unknown_scenario(client) -> None:
    response = client.post("/admin/api/scenarios/meteor-strike")
    assert response.status_code == 404 and "error" in response.json()


def test_reset_restores_seed(client) -> None:
    seed_due = _moodle_due(client, 2203)
    seed_count = len(client.get("/mail/api/messages").json())
    for name in ("move-deadline", "new-assignment", "exam-filling-up", "grade-published"):
        client.post(f"/admin/api/scenarios/{name}")
    client.patch("/admin/api/exam-terms/4", json={"capacity": 50})
    last_id = client.get("/admin/api/events").json()[-1]["id"]
    response = client.post("/admin/api/reset")
    assert response.status_code == 200
    assert _moodle_due(client, 2203) == seed_due
    assert len(client.get("/mail/api/messages").json()) == seed_count
    assert client.get("/mais/api/exam-terms/4").json()["capacity"] == 30
    assert client.get("/mais/api/exam-terms/1").json()["registered"] == 41
    body = ws(client, "mod_assign_get_assignments", **{"courseids[0]": "201"})
    assert 2105 not in {a["id"] for a in body["courses"][0]["assignments"]}
    events = client.get("/admin/api/events").json()
    assert len(events) == 1 and events[0]["kind"] == "state.reset" and events[0]["id"] > last_id
    # scenarios work again after reset
    assert client.post("/admin/api/scenarios/new-assignment").json()["applied"] is True


def test_events_since_id(client) -> None:
    first = client.get("/admin/api/events").json()
    client.post("/admin/api/scenarios/exam-filling-up")
    newer = client.get(f"/admin/api/events?since_id={first[-1]['id']}").json()
    assert newer and all(e["id"] > first[-1]["id"] for e in newer)


def test_state_endpoint(client) -> None:
    state = client.get("/admin/api/state").json()
    assert state["simulation"] is True
    assert state["base_monday"] == "2026-11-30"
    assert len(state["courses"]) == 5 and len(state["scenarios"]) == 4
    assert parse_iso(state["now"]) - parse_iso("2026-11-29T20:00:00") == timedelta(0)


def test_pages_render_with_simulation_badge(client) -> None:
    for path in ("/", "/admin/", "/mais/", "/mail/", "/moodle/"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert "SIMULATION" in response.text, path
    assert client.get("/admin", follow_redirects=False).status_code in (302, 307)
    assert client.get("/static/admin.js").status_code == 200


def test_move_deadline_scenario_is_idempotent(client) -> None:
    first = client.post("/admin/api/scenarios/move-deadline").json()
    assert first["applied"] is True
    due_after_first = first["assignment"]["due"]
    second = client.post("/admin/api/scenarios/move-deadline").json()
    assert second["applied"] is False
    assert second["assignment"]["due"] == due_after_first
    client.post("/admin/api/reset")
    again = client.post("/admin/api/scenarios/move-deadline").json()
    assert again["applied"] is True
