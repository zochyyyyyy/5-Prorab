from app.domain.reminders import DEFAULT_REMINDER_SETTINGS
from app.storage.db import dumps
from tests.helpers import insert_task


def test_ux_source_is_seeded(client):
    sources = client.get("/api/sources").json()["sources"]
    assert [s["id"] for s in sources] == ["src_ux"]
    ux = sources[0]
    assert ux["type"] == "course_page" and ux["real"] is True
    assert ux["url"] == "https://kurzy.kpi.fei.tuke.sk/ux/index.html"


def test_add_and_delete_source(client):
    r = client.post(
        "/api/sources",
        json={"type": "course_page", "name": "KP", "url": "https://kurzy.kpi.fei.tuke.sk/kp/"},
    )
    assert r.status_code == 201
    sid = r.json()["id"]
    assert sid == "src_kp"
    assert client.delete(f"/api/sources/{sid}").status_code == 204
    assert client.delete(f"/api/sources/{sid}").json()["code"] == "not_found"


def test_add_source_rejects_other_types_and_bad_urls(client):
    r = client.post("/api/sources", json={"type": "moodle", "name": "M", "url": "https://m.sk"})
    assert (r.status_code, r.json()["code"]) == (422, "unsupported_source")
    r = client.post("/api/sources", json={"type": "course_page", "name": "X", "url": "ftp://x"})
    assert (r.status_code, r.json()["code"]) == (422, "validation_error")


def test_tasks_shape_sort_and_filters(client, db):
    insert_task(db, "tsk_b", title="B", deadline="2026-12-10T23:59:00+01:00")
    insert_task(db, "tsk_a", title="A", deadline="2026-12-03T23:59:00+01:00")
    insert_task(db, "tsk_n", title="N", deadline=None, deadline_resolved_by="none")
    tasks = client.get("/api/tasks").json()["tasks"]
    assert [t["id"] for t in tasks] == ["tsk_a", "tsk_b", "tsk_n"]
    a = tasks[0]
    assert a["status"] == "proposed" and a["description"] == "" and a["submit_where"] == ""
    assert a["reminders"], "assignment rules give reminders before the deadline"

    in_week = client.get("/api/tasks", params={"from": "2026-11-30", "to": "2026-12-06"}).json()
    assert [t["id"] for t in in_week["tasks"]] == ["tsk_a"]
    bad = client.get("/api/tasks", params={"status": "nope"})
    assert bad.json()["code"] == "validation_error"


def test_get_task_404(client):
    r = client.get("/api/tasks/tsk_missing")
    assert (r.status_code, r.json()["code"]) == (404, "not_found")


def test_patch_task(client, db):
    insert_task(db)
    r = client.patch(
        "/api/tasks/tsk_1",
        json={"status": "confirmed", "deadline": "2026-12-04T12:00:00+01:00", "title": "Moje"},
    )
    t = r.json()
    assert t["status"] == "confirmed" and t["title"] == "Moje"
    assert (t["deadline"], t["deadline_resolved_by"]) == ("2026-12-04T12:00:00+01:00", "user")

    t = client.patch("/api/tasks/tsk_1", json={"deadline": None}).json()
    assert (t["deadline"], t["deadline_resolved_by"]) == ("2026-12-03T23:59:00+01:00", "timetable")
    assert t["status"] == "confirmed", "a partial PATCH keeps the other fields"

    r = client.patch("/api/tasks/tsk_1", json={"deadline": "2026-12-04T12:00"})
    assert (r.status_code, r.json()["code"]) == (422, "validation_error")


def test_resolve_conflict(client, db):
    conflict = {
        "field": "deadline",
        "values": [
            {"value": "2026-12-02T23:59:00+01:00", "source_id": "src_ux"},
            {"value": "2026-12-04T23:59:00+01:00", "source_id": "src_mail"},
        ],
    }
    insert_task(db, flags=["conflict"], conflict=conflict, deadline="2026-12-02T23:59:00+01:00")
    insert_task(db, "tsk_plain")

    assert client.post(
        "/api/tasks/tsk_plain/resolve-conflict", json={"source_id": "src_ux"}
    ).json()["code"] == ("no_conflict")
    bad = client.post("/api/tasks/tsk_1/resolve-conflict", json={"source_id": "src_x"})
    assert bad.json()["code"] == "invalid_source"

    t = client.post("/api/tasks/tsk_1/resolve-conflict", json={"source_id": "src_mail"}).json()
    assert t["conflict"] is None and "conflict" not in t["flags"]
    assert (t["deadline"], t["deadline_resolved_by"]) == ("2026-12-04T23:59:00+01:00", "user")


def test_changes_and_flags(client, db):
    insert_task(db)
    db.execute(
        "INSERT INTO changes (task_id, course_code, kind, detected_at)"
        " VALUES ('tsk_1', 'UX', 'created', '2026-11-29T19:00:00+01:00')"
    )
    db.execute(
        "INSERT INTO changes (task_id, course_code, kind, field, old_value, new_value, source_id,"
        " detected_at) VALUES ('tsk_1', 'UX', 'deadline_changed', 'deadline', 'a', 'b', 'src_ux',"
        " '2026-11-29T19:30:00+01:00')"
    )
    changes = client.get("/api/changes").json()["changes"]
    assert [c["kind"] for c in changes] == ["deadline_changed", "created"]
    assert client.get("/api/tasks/tsk_1").json()["flags"] == ["new", "changed"]

    since = client.get("/api/changes", params={"since": "2026-11-29T19:15:00+01:00"}).json()
    assert len(since["changes"]) == 1

    assert (
        client.post("/api/changes/seen", json={"ids": [c["id"] for c in changes]}).status_code
        == 204
    )
    assert client.get("/api/changes", params={"unseen": True}).json()["changes"] == []
    assert client.get("/api/tasks/tsk_1").json()["flags"] == []


def test_reminder_settings_defaults_and_validation(client):
    assert client.get("/api/settings/reminders").json() == DEFAULT_REMINDER_SETTINGS
    changed = {**DEFAULT_REMINDER_SETTINGS, "quiet_hours": {"from": "23:00", "to": "06:30"}}
    r = client.put("/api/settings/reminders", json=changed)
    assert r.status_code == 200 and r.json()["quiet_hours"] == {"from": "23:00", "to": "06:30"}
    assert client.get("/api/settings/reminders").json()["quiet_hours"]["from"] == "23:00"

    bad = {
        **DEFAULT_REMINDER_SETTINGS,
        "weekly_digest": {"enabled": True, "weekday": 9, "time": "x"},
    }
    assert client.put("/api/settings/reminders", json=bad).json()["code"] == "validation_error"


def test_sync_endpoint_shape(client):
    r = client.post("/api/sync", json={})
    assert r.status_code == 200
    body = r.json()
    assert body["sources"][0]["source_id"] == "src_ux"
    assert client.post("/api/sync", json={"source_ids": ["src_x"]}).json()["code"] == "not_found"


def test_courses(client, db):
    insert_task(db)
    courses = client.get("/api/courses").json()["courses"]
    ux = courses[0]
    assert ux["code"] == "UX" and ux["open_tasks"] == 1
    assert ux["next_deadline"] == "2026-12-03T23:59:00+01:00"
    assert ux["pass_status"] == "unknown"


def test_calendar_contains_only_confirmed(client, db):
    insert_task(db, "tsk_c")
    insert_task(db, "tsk_p", title="Proposed only")
    client.patch("/api/tasks/tsk_c", json={"status": "confirmed"})
    assert client.get("/api/calendar.ics").text.count("BEGIN:VEVENT") == 2, "open tasks"
    r = client.get("/api/calendar.ics?status=confirmed")
    assert r.headers["content-type"].startswith("text/calendar")
    body = r.text
    assert body.count("BEGIN:VEVENT") == 1 and "tsk_c@prorab" in body
    assert "DTEND:20261203T225900Z" in body


def test_receipt_counts(client, db):
    insert_task(db)
    insert_task(db, "tsk_2")
    insert_task(db, "tsk_3")
    client.patch("/api/tasks/tsk_1", json={"status": "confirmed"})
    client.patch("/api/tasks/tsk_3", json={"status": "dismissed"})
    client.post("/api/sync", json={})
    labels = {i["label"]: i for i in client.get("/api/receipt").json()["items"]}
    # same rule as the calendar export: open (proposed/confirmed) tasks with a deadline
    assert labels["Calendar entries without retyping"]["value"] == 2
    assert labels["EasySchool sync"]["kind"] == "measured"


def test_notify_without_webhook(client):
    r = client.post("/api/notify/test", json={"channel": "discord"})
    assert (r.status_code, r.json()["code"]) == (409, "channel_not_configured")


def test_settings_survive_as_json(db):
    db.execute("INSERT INTO settings (key, value) VALUES ('x', ?)", (dumps({"a": 1}),))
    assert db.execute("SELECT value FROM settings WHERE key='x'").fetchone()[0] == '{"a":1}'
