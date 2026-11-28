"""PERUN outages must never fail a whole sync (CONTRACT.md: a failing source is reported)."""

import json
from types import SimpleNamespace

import pytest

from app.ai import extract as extract_mod
from app.ai import pages, refresh
from app.ai.client import AIUnavailable
from app.ai.tools import warmup

ITEMS = {
    "items": [
        {
            "kind": "assignment",
            "title": "Zadanie 3",
            "deadline": "2026-12-06T23:59",
            "quote": "Termín odovzdania zadania je nedeľa 6. 12. 2026 o 23:59.",
            "confidence": 0.9,
        }
    ]
}
MAIL = {
    "id": "msg-010",
    "from_name": "Ing. Eva Ukážková, PhD.",
    "subject": "ISI: Oznamy",
    "date": "2026-11-23T09:30:00+01:00",
    "body": "Termín odovzdania zadania je nedeľa 6. 12. 2026 o 23:59.",
}


class ModelClient:
    """Fake PERUN: models listed in `down` raise 503, others answer `content`."""

    def __init__(self, down: set[str], content: str = json.dumps(ITEMS)):
        self.down, self.content, self.models = down, content, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def with_options(self, **_):
        return self

    def _create(self, model, **_kwargs):
        self.models.append(model)
        if model in self.down:
            raise RuntimeError("Error code: 503 - overloaded")
        msg = SimpleNamespace(content=self.content)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


@pytest.fixture
def perun(monkeypatch, tmp_path):
    def setup(down: set[str]) -> ModelClient:
        client = ModelClient(down)
        monkeypatch.setenv("AI_CACHE_DIR", str(tmp_path))
        monkeypatch.setattr(extract_mod, "get_client", lambda: client)
        monkeypatch.setattr(extract_mod, "get_extract_model", lambda: "fast")
        monkeypatch.setattr(extract_mod, "get_fallback_model", lambda: "backup")
        return client

    return setup


def test_fallback_model_answers_when_primary_is_down(perun):
    client = perun({"fast"})
    items = extract_mod.extract_mail(MAIL)
    assert [i.title for i in items] == ["Zadanie 3"]
    assert client.models == ["fast", "backup"]


def test_both_models_down_raises_ai_unavailable(perun):
    perun({"fast", "backup"})
    with pytest.raises(AIUnavailable, match="fast, backup"):
        extract_mod.extract_mail(MAIL)


def test_after_an_outage_perun_is_skipped_for_a_while(perun, monkeypatch):
    client = perun({"fast", "backup"})
    with pytest.raises(AIUnavailable):
        extract_mod.extract_mail(MAIL)
    calls = len(client.models)
    client.down = set()  # even if PERUN is back, the cool-down skips it…
    with pytest.raises(AIUnavailable, match="cooling down"):
        extract_mod.extract_mail(MAIL | {"id": "msg-x", "body": "Iný text mailu bez termínu."})
    assert len(client.models) == calls  # …without any request
    monkeypatch.setattr(extract_mod, "_down_until", 0.0)  # …until it expires
    assert extract_mod.extract_mail(MAIL)[0].title == "Zadanie 3"


def test_extract_mails_reports_failed_mail_and_keeps_others(perun, monkeypatch):
    client = perun(set())
    real = extract_mod.extract_mail

    def flaky(message, *args, **kwargs):
        client.down = {"fast", "backup"} if message["id"] == "msg-bad" else set()
        return real(message, *args, **kwargs)

    monkeypatch.setattr(extract_mod, "extract_mail", flaky)
    bad = MAIL | {"id": "msg-bad", "body": "x" * 30}
    later = MAIL | {"id": "msg-later", "body": "Úplne iný text bez cache."}
    result = extract_mod.extract_mails([MAIL, bad, later])
    assert [i.title for i in result["items"]] == ["Zadanie 3"]  # the good mail still counts
    assert [e["id"] for e in result["errors"]] == ["msg-bad", "msg-later"]
    assert "503" in result["errors"][0]["error"]
    assert "cooling down" in result["errors"][1]["error"]  # failed fast, no new requests


def test_refresh_marks_page_error_when_perun_is_down(perun, monkeypatch, tmp_path):
    perun({"fast", "backup"})
    page = pages.Page("https://k/isi", MAIL["body"], "2026-11-29T20:00:00+01:00", "ok")
    check = pages.PageCheck(page, False, True, True, [], [])
    monkeypatch.setattr(pages, "check_page", lambda url, max_age_s: check)
    monkeypatch.setattr(refresh, "extract_pass_rules", lambda text, code: None)
    (r,) = refresh.refresh_course_pages([{"code": "ISI", "url": "https://k/isi"}])
    assert r["status"] == "error" and "PERUN unavailable" in r["error"] and r["items"] == []


def test_warmup_collects_counts_and_errors(monkeypatch):
    monkeypatch.setattr(
        warmup,
        "refresh_course_pages",
        lambda courses=None, max_age_s=900: [
            {"url": "u1", "status": "ok", "items": [1, 2], "error": None},
            {"url": "u2", "status": "error", "items": [], "error": "PERUN unavailable"},
        ],
    )
    responses = {
        "/mais/api/enrollments": [{"course_code": "ISI", "course_name": "Inteligentné"}],
        "/mail/api/messages": [MAIL, MAIL | {"id": "msg-2"}],
    }
    monkeypatch.setattr(warmup, "_get", lambda base, path: responses[path])
    seen = {}

    def fake_mails(messages, mail_base_url=None, courses=None):
        seen["courses"] = courses
        return {"items": ["a"], "errors": [{"id": "msg-2", "error": "down"}]}

    monkeypatch.setattr(warmup, "extract_mails", fake_mails)
    report = warmup.warm("http://sim:8100")
    assert (report["pages"], report["page_items"], report["mails"], report["mail_items"]) == (
        2,
        2,
        2,
        1,
    )
    assert [e["source"] for e in report["errors"]] == ["u2", "msg-2"]
    assert seen["courses"] == [{"code": "ISI", "name": "Inteligentné"}]
