import pytest

from app import notifications
from app.notifications.channels import discord
from tests.helpers import insert_task

HOOK = "https://discord.com/api/webhooks/123/abc-DEF_9"


@pytest.fixture
def sent(monkeypatch):
    out = []
    monkeypatch.setattr(discord, "send", lambda url, text, timeout=10: out.append((url, text)))
    return out


def test_connect_test_disconnect(client, sent):
    assert client.get("/api/notify/discord").json() == {"connected": False}
    r = client.post("/api/notify/test", json={"channel": "discord"})
    assert (r.status_code, r.json()["code"]) == (409, "channel_not_configured")

    assert client.put("/api/notify/discord", json={"webhook_url": HOOK}).json()["connected"]
    assert sent[-1][0] == HOOK and "connected" in sent[-1][1]
    assert client.post("/api/notify/test", json={"channel": "discord"}).json() == {"sent": True}
    assert client.delete("/api/notify/discord").json() == {"connected": False}


def test_only_discord_webhooks(client, sent):
    r = client.put("/api/notify/discord", json={"webhook_url": "http://169.254.169.254/x"})
    assert (r.status_code, r.json()["code"]) == (422, "invalid_webhook")
    assert sent == []


def test_one_message_per_user_with_their_courses(client, make_student, settings, db, sent):
    insert_task(db)
    client.put("/api/notify/discord", json={"webhook_url": HOOK})
    eva = make_student("eva@tuke.sk")
    eva.put("/api/subscriptions", json={"courses": []})
    eva.put("/api/notify/discord", json={"webhook_url": HOOK.replace("123", "456")})
    sent.clear()

    changes = [
        {
            "task_id": "tsk_1",
            "course_code": "UX",
            "kind": "deadline_changed",
            "source_id": "src_ux",
            "old_value": "2026-12-02T23:59:00+01:00",
            "new_value": "2026-12-04T23:59:00+01:00",
        },
        {"task_id": "tsk_1", "course_code": "UX", "kind": "created", "source_id": "src_moodle"},
    ]
    assert notifications.send_all(settings, changes) == 1, "Eva follows no course"
    url, text = sent[0]
    assert (
        url == HOOK and "Deadline moved" in text and "Wed 02.12. 23:59 → Fri 04.12. 23:59" in text
    )
    assert "New" in text, "admin has the portals connected, so Moodle changes count"


def test_example_reminder(client, db, sent):
    insert_task(db)  # UX 2. odovzdávka, due Thu 3 Dec 23:59
    r = client.post("/api/notify/example").json()
    assert r["sent"] is False and "in 4 days" in r["text"] and "**UX**" in r["text"]
    client.put("/api/notify/discord", json={"webhook_url": HOOK})
    assert client.post("/api/notify/example").json()["sent"] is True
    assert "reminder" in sent[-1][1]


def test_example_reminder_needs_a_deadline(client):
    r = client.post("/api/notify/example")
    assert (r.status_code, r.json()["code"]) == (409, "nothing_due")
