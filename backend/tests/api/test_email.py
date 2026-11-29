import pytest

from app import notifications
from app.notifications.channels import email
from tests.helpers import insert_task


@pytest.fixture
def outbox(monkeypatch, settings):
    sent = []
    settings.smtp_host = "smtp.example.test"
    settings.smtp_from = "easyschool@example.test"
    monkeypatch.setattr(
        email, "send", lambda s, to, subject, text: sent.append((to, subject, text))
    )
    return sent


def test_email_goes_to_the_account_address(make_student, outbox):
    eva = make_student("eva@tuke.sk")
    status = eva.get("/api/notify/email").json()
    assert status == {"connected": False, "address": "eva@tuke.sk", "available": True}
    assert eva.put("/api/notify/email").json()["connected"] is True
    assert outbox[-1][0] == "eva@tuke.sk" and "are on" in outbox[-1][1]
    assert eva.post("/api/notify/test", json={"channel": "email"}).json() == {"sent": True}
    assert eva.delete("/api/notify/email").json()["connected"] is False


def test_email_needs_smtp(make_student):
    eva = make_student("eva@tuke.sk")
    assert eva.get("/api/notify/email").json()["available"] is False
    r = eva.put("/api/notify/email")
    assert (r.status_code, r.json()["code"]) == (502, "notify_failed")
    assert "SMTP_HOST" in r.json()["error"]


def test_admin_without_an_address(client, outbox):
    assert client.get("/api/notify/email").json()["available"] is False
    r = client.put("/api/notify/email")
    assert (r.status_code, r.json()["code"]) == (422, "no_email")


def test_changes_and_example_by_email(make_student, settings, db, outbox):
    insert_task(db)
    eva = make_student("eva@tuke.sk")
    eva.put("/api/notify/email")
    change = {"task_id": "tsk_1", "course_code": "UX", "kind": "created", "source_id": "src_ux"}
    assert notifications.send_all(settings, [change]) == 1
    to, subject, text = outbox[-1]
    assert to == "eva@tuke.sk" and "what changed" in subject and "New" in text

    r = eva.post("/api/notify/example").json()
    assert r["channels"] == ["email"] and "reminder" in outbox[-1][1]
