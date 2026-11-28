import json
from datetime import date
from types import SimpleNamespace

import pytest

from app.ai import extract as extract_mod

REF = date(2026, 11, 28)
SOURCE = {
    "id": "src_zap",
    "type": "course_page",
    "url": "https://kurzy.example/zap",
    "title": "ZAP – oznamy",
    "fetched_at": "2026-11-28T15:00:00+01:00",
}
TEXT = (
    "Programovanie (ZAP) – oznamy\n"
    "Zadanie 3 odovzdajte do 5.12. o 23:59 cez Moodle. Hodnotí sa 10 bodmi.\n"
    "Protokol z merania odovzdajte do ďalšieho cvičenia.\n"
    "Prednáška 7 bude o stromoch."
)
MODEL_ITEMS = [
    {
        "kind": "assignment",
        "title": "Zadanie 3",
        "course_code": "ZAP",
        "deadline": "2026-12-05T23:59",
        "deadline_raw": "5.12. o 23:59",
        "deadline_relative": False,
        "deliverable": "kód",
        "submit_where": "Moodle",
        "points": "10",
        "quote": "Zadanie 3 odovzdajte do 5.12. o 23:59 cez Moodle.",
        "confidence": 0.9,
    },
    {
        "kind": "zadanie",
        "title": "Protokol z merania",
        "deadline": None,
        "deadline_raw": "do ďalšieho cvičenia",
        "deadline_relative": False,
        "quote": "Protokol z merania odovzdajte do ďalšieho cvičenia.",
        "confidence": 0.8,
    },
    {  # hallucinated: quote not in the text
        "kind": "exam",
        "title": "Skúška",
        "deadline": "2027-01-20",
        "quote": "Skúška bude 20.1.2027.",
        "confidence": 0.9,
    },
    {"kind": "lecture", "title": "Prednáška 7"},  # not an obligation kind -> dropped
    {"kind": "assignment", "title": "zadanie 3", "deadline": "2026-12-05T23:59"},  # duplicate
]


def test_build_items_verifies_and_scores():
    items = extract_mod.build_items(MODEL_ITEMS, TEXT, SOURCE, REF)
    assert [i.title for i in items] == ["Zadanie 3", "Protokol z merania", "Skúška"]

    a, protocol, exam = items
    assert a.quote_match == "exact" and a.flags == []
    assert a.course_code == "ZAP"
    assert a.deadline == "2026-12-05T23:59:00+01:00" and a.deadline_resolved_by == "explicit"
    assert a.points_max == 10.0 and a.confidence == 0.9
    (ev,) = a.evidence
    assert ev["source_id"] == "src_zap" and ev["source_type"] == "course_page"
    assert ev["quote_verified"] is True and ev["quote"].startswith("Zadanie 3")
    assert ev["url"] == SOURCE["url"] and ev["fetched_at"] == SOURCE["fetched_at"]

    assert protocol.kind == "assignment"  # alias "zadanie"
    assert protocol.deadline is None and protocol.deadline_relative
    assert protocol.deadline_resolved_by == "none"
    assert protocol.flags == [] and protocol.confidence == 0.72

    assert exam.quote_match == "missing"
    assert exam.evidence[0]["quote_verified"] is False
    assert exam.flags == ["uncertain"] and exam.confidence < 0.5


def test_contract_shape():
    (item,) = extract_mod.build_items(MODEL_ITEMS[:1], TEXT, SOURCE, REF)
    task_fields = {
        "kind", "title", "course_code", "course_name", "description", "deadline",
        "deadline_raw", "deadline_resolved_by", "deliverable", "submit_where", "points_max",
        "confidence", "flags", "evidence",
    }  # fmt: skip
    assert task_fields <= set(item.to_dict())
    evidence_fields = {
        "source_id", "source_type", "url", "title", "quote", "quote_verified", "fetched_at",
    }  # fmt: skip
    assert set(item.evidence[0]) == evidence_fields


def test_missing_deadline_is_uncertain():
    raw = [
        {
            "kind": "project",
            "title": "Projekt",
            "quote": "Prednáška 7 bude o stromoch.",
            "confidence": 0.8,
        }
    ]
    (item,) = extract_mod.build_items(raw, TEXT, SOURCE, REF)
    assert item.deadline is None and item.deadline_resolved_by == "none"
    assert item.confidence == 0.56
    assert item.flags == ["uncertain"]  # below the 0.6 review threshold


class FakeClient:
    def __init__(self, content: str):
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self._content = content

    def _create(self, **_kwargs):
        self.calls += 1
        msg = SimpleNamespace(content=self._content)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


@pytest.fixture
def fake(monkeypatch, tmp_path):
    client = FakeClient(json.dumps({"items": MODEL_ITEMS}, ensure_ascii=False))
    monkeypatch.setenv("AI_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(extract_mod, "get_client", lambda: client)
    monkeypatch.setattr(extract_mod, "get_model", lambda: "test-model")
    return client


def test_extract_uses_cache(fake):
    first = extract_mod.extract(TEXT, SOURCE, REF)
    second = extract_mod.extract(TEXT, SOURCE, REF)
    assert fake.calls == 1
    assert [i.to_dict() for i in first] == [i.to_dict() for i in second]
    assert len(first) == 3


def test_extract_bad_json_returns_empty(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(extract_mod, "get_client", lambda: FakeClient("sorry, no json"))
    monkeypatch.setattr(extract_mod, "get_model", lambda: "test-model")
    assert extract_mod.extract(TEXT, SOURCE, REF) == []


def test_extract_empty_text_skips_model(fake):
    assert extract_mod.extract("   ", SOURCE, REF) == []
    assert fake.calls == 0
