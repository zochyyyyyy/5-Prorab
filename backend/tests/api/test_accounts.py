import pytest

from tests.helpers import insert_task


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/tasks"),
        ("get", "/api/changes"),
        ("get", "/api/courses"),
        ("get", "/api/settings/reminders"),
        ("post", "/api/sync"),
        ("get", "/api/subscriptions"),
    ],
)
def test_needs_a_session(anonymous, method, path):
    r = getattr(anonymous, method)(path)
    assert (r.status_code, r.json()["code"]) == (401, "unauthorized")


def test_health_and_clock_are_open(anonymous):
    assert anonymous.get("/api/health").status_code == 200
    assert anonymous.get("/api/clock").status_code == 200


def test_register_login_logout(anonymous):
    r = anonymous.post("/api/auth/register", json={"email": "Eva@Tuke.sk", "password": "pass1"})
    assert r.status_code == 201
    me = r.json()
    assert me["email"] == "Eva@Tuke.sk" and me["is_admin"] is False
    assert me["courses"] == ["UX"], "new students follow every course that has a source"
    assert anonymous.get("/api/auth/me").json()["id"] == me["id"]

    assert anonymous.post("/api/auth/logout").status_code == 204
    assert anonymous.get("/api/auth/me").status_code == 401

    again = anonymous.post("/api/auth/login", json={"email": "eva@tuke.sk", "password": "pass1"})
    assert again.status_code == 200, "email is case-insensitive"


def test_bearer_token_works_too(anonymous):
    anonymous.post("/api/auth/login", json={"email": "admin", "password": "admin"})
    token = anonymous.cookies.get("easyschool_session")
    anonymous.cookies.clear()
    r = anonymous.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.json()["is_admin"] is True


@pytest.mark.parametrize(
    "body,status,code",
    [
        ({"email": "no-at-sign", "password": "secret"}, 422, "validation_error"),
        ({"email": "a@b.sk", "password": "123"}, 422, "validation_error"),
    ],
)
def test_bad_registrations(anonymous, body, status, code):
    r = anonymous.post("/api/auth/register", json=body)
    assert (r.status_code, r.json()["code"]) == (status, code)


def test_email_taken(anonymous):
    body = {"email": "eva@tuke.sk", "password": "secret"}
    anonymous.post("/api/auth/register", json=body)
    r = anonymous.post("/api/auth/register", json={**body, "email": "EVA@tuke.sk"})
    assert (r.status_code, r.json()["code"]) == (409, "email_taken")


def test_wrong_password(anonymous):
    r = anonymous.post("/api/auth/login", json={"email": "admin", "password": "nope"})
    assert (r.status_code, r.json()["code"]) == (401, "invalid_credentials")


def test_signup_can_be_closed(settings, anonymous):
    settings.allow_signup = False
    r = anonymous.post("/api/auth/register", json={"email": "a@b.sk", "password": "secret"})
    assert (r.status_code, r.json()["code"]) == (403, "signup_closed")


def test_subscriptions_filter_tasks_and_courses(make_student, db):
    insert_task(db)
    eva = make_student("eva@tuke.sk")
    subs = eva.get("/api/subscriptions").json()["courses"]
    ux = next(c for c in subs if c["code"] == "UX")
    assert ux["has_source"] and ux["subscribed"]
    assert len(eva.get("/api/tasks").json()["tasks"]) == 1

    r = eva.put("/api/subscriptions", json={"courses": []})
    assert not any(c["subscribed"] for c in r.json()["courses"])
    assert eva.get("/api/tasks").json()["tasks"] == []
    assert eva.get("/api/tasks/tsk_1").status_code == 404
    assert eva.get("/api/courses").json()["courses"] == []


def test_unknown_course_is_refused(client):
    r = client.put("/api/subscriptions", json={"courses": ["NOPE"]})
    assert (r.status_code, r.json()["code"]) == (422, "unknown_course")


def test_decisions_are_per_student(client, make_student, db):
    insert_task(db)
    eva = make_student("eva@tuke.sk")
    eva.patch("/api/tasks/tsk_1", json={"status": "done", "deadline": "2026-12-10T10:00:00+01:00"})
    assert eva.get("/api/tasks/tsk_1").json()["status"] == "done"
    admin_view = client.get("/api/tasks/tsk_1").json()
    assert admin_view["status"] == "proposed", "another student's decision does not leak"
    assert admin_view["deadline_resolved_by"] != "user"


def test_reminder_settings_are_per_student(client, make_student):
    eva = make_student("eva@tuke.sk")
    body = client.get("/api/settings/reminders").json()
    body["weekly_digest"]["enabled"] = False
    assert eva.put("/api/settings/reminders", json=body).status_code == 200
    assert client.get("/api/settings/reminders").json()["weekly_digest"]["enabled"] is True


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("put", "/api/clock", {"week": 6}),
        ("delete", "/api/clock", None),
        (
            "post",
            "/api/sources",
            {"type": "course_page", "name": "X", "url": "https://kurzy.kpi.fei.tuke.sk/x/"},
        ),
        ("delete", "/api/sources/src_ux", None),
    ],
)
def test_admin_only(make_student, method, path, body):
    eva = make_student("eva@tuke.sk")
    kwargs = {"json": body} if body is not None else {}
    r = getattr(eva, method)(path, **kwargs)
    assert (r.status_code, r.json()["code"]) == (403, "forbidden")


def test_portals_are_personal(client, make_student, db, monkeypatch):
    from app.scrapers.portals import simulator as portals
    from app.storage.repositories import sources as sources_repo

    monkeypatch.setattr(portals, "enrolled_courses", lambda settings: ["UX", "ISI"])

    sources_repo.ensure_portals(db, "http://localhost:8100")
    insert_task(db, "tsk_page")
    insert_task(db, "tsk_moodle", title="Moodle only")
    db.execute("UPDATE tasks SET source_ids = '[\"src_moodle\"]' WHERE id = 'tsk_moodle'")
    eva = make_student("eva@tuke.sk")
    assert eva.get("/api/auth/me").json()["portals_connected"] is False
    assert [t["id"] for t in eva.get("/api/tasks").json()["tasks"]] == ["tsk_page"]

    me = eva.put("/api/portals").json()
    assert me["portals_connected"] is True and me["courses"] == ["ISI", "UX"], "MAIS enrollments"
    assert len(eva.get("/api/tasks").json()["tasks"]) == 2
    assert eva.delete("/api/portals").json()["portals_connected"] is False
