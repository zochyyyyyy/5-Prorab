import base64
import socket
import socketserver
import threading
from email import message_from_bytes, policy

import pytest

from app import notifications
from app.notifications.channels import email
from tests.helpers import insert_task


class _SmtpHandler(socketserver.StreamRequestHandler):
    """Just enough SMTP (EHLO, AUTH PLAIN, MAIL, RCPT, DATA, QUIT) to catch what smtplib sends."""

    def handle(self):
        self.wfile.write(b"220 catcher ESMTP\r\n")
        while line := self.rfile.readline():
            command = line.decode().strip()
            verb = command.split(" ", 1)[0].upper()
            if verb == "EHLO":
                self.wfile.write(b"250-catcher\r\n250 AUTH PLAIN\r\n")
            elif verb == "AUTH":
                user, password = base64.b64decode(command.split()[2]).split(b"\0")[1:]
                ok = (user.decode(), password.decode()) == self.server.credentials
                self.wfile.write(b"235 ok\r\n" if ok else b"535 bad credentials\r\n")
            elif verb == "DATA":
                self.wfile.write(b"354 go on\r\n")
                data = b"".join(iter(self.rfile.readline, b".\r\n"))
                self.server.outbox.append(message_from_bytes(data, policy=policy.default))
                self.wfile.write(b"250 queued\r\n")
            elif verb == "QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            else:
                self.wfile.write(b"250 ok\r\n")


@pytest.fixture
def smtp_server(settings):
    """A real SMTP server on localhost; the real email.send talks to it over a socket."""
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _SmtpHandler)
    server.daemon_threads = True
    server.outbox = []
    server.credentials = ("bot@example.test", "app-password")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    settings.smtp_host, settings.smtp_port = server.server_address
    settings.smtp_starttls = False
    settings.smtp_user, settings.smtp_password = server.credentials
    settings.smtp_from = "EasySchool <bot@example.test>"
    yield server
    server.shutdown()
    server.server_close()


def test_real_smtp_delivery(make_student, smtp_server):
    eva = make_student("eva@tuke.sk")
    assert eva.put("/api/notify/email").json()["connected"] is True
    assert eva.post("/api/notify/test", json={"channel": "email"}).json() == {"sent": True}
    welcome, test = smtp_server.outbox
    assert welcome["To"] == "eva@tuke.sk" and welcome["From"] == "EasySchool <bot@example.test>"
    assert "are on" in welcome["Subject"] and "connected" in welcome.get_content()
    assert welcome["Date"] and welcome["Message-ID"].endswith("@example.test>")
    assert "test notification" in test["Subject"]


def test_smtp_wrong_password(make_student, settings, smtp_server):
    settings.smtp_password = "wrong"
    eva = make_student("eva@tuke.sk")
    r = eva.put("/api/notify/email")
    assert (r.status_code, r.json()["code"]) == (502, "notify_failed")
    assert "refused the login" in r.json()["error"]
    assert smtp_server.outbox == [] and eva.get("/api/notify/email").json()["connected"] is False


def test_example_reminder_reports_a_failed_email(make_student, settings, db, smtp_server):
    insert_task(db)
    eva = make_student("eva@tuke.sk")
    eva.put("/api/notify/email")
    settings.smtp_password = "revoked"
    r = eva.post("/api/notify/example")
    assert (r.status_code, r.json()["code"]) == (502, "notify_failed")
    assert r.json()["error"].startswith("email: the SMTP server refused the login")


def test_no_header_injection(settings, smtp_server):
    with pytest.raises(email.NotifyError, match="not valid"):
        email.send(settings, "eva@tuke.sk\r\nBcc: all@tuke.sk", "hi", "text")
    assert smtp_server.outbox == []


def test_smtp_server_down(make_student, settings):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    settings.smtp_host, settings.smtp_port, settings.smtp_starttls = "127.0.0.1", port, False
    settings.smtp_from, settings.smtp_timeout_s = "bot@example.test", 3
    r = make_student("eva@tuke.sk").put("/api/notify/email")
    assert (r.status_code, r.json()["code"]) == (502, "notify_failed")
    assert "could not be sent" in r.json()["error"]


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
