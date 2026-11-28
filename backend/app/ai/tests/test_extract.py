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


KP_TEXT = (
    "Úloha 1 - Návrh hry\nÚloha 2 - Implementujeme jadro hry\n"
    "Odovzdanie 1: logika hry a JDBC\n1. termín, 6. týždeň, max 10 bodov\n"
    "Odovzdanie 2: JPA + REST\n2. termín, 9. týždeň, max 10 bodov"
)


def test_exercises_and_submission_in_same_week_are_merged():
    raw = [
        {"kind": "assignment", "title": "Úloha 1 - Návrh hry", "deadline_raw": "6. týždeň",
         "quote": "Úloha 1 - Návrh hry", "confidence": 0.7},
        {"kind": "assignment", "title": "Úloha 2 - Implementujeme jadro hry",
         "deadline_raw": "6. týždeň", "quote": "Úloha 2 - Implementujeme jadro hry",
         "confidence": 0.7},
        {"kind": "assignment", "title": "Odovzdanie 1: logika hry a JDBC",
         "deadline_raw": "1. termín, 6. týždeň, max 10 bodov", "points_max": 10,
         "quote": "1. termín, 6. týždeň, max 10 bodov", "confidence": 0.8},
        {"kind": "assignment", "title": "Odovzdanie 2: JPA + REST",
         "deadline_raw": "9. týždeň", "points_max": 10,
         "quote": "2. termín, 9. týždeň, max 10 bodov", "confidence": 0.8},
    ]  # fmt: skip
    items = extract_mod.build_items(raw, KP_TEXT, SOURCE, REF)
    assert [i.title for i in items] == [
        "Odovzdanie 1: logika hry a JDBC",
        "Odovzdanie 2: JPA + REST",
    ]
    first = items[0]
    assert first.points_max == 10 and first.deadline_relative
    assert "Úloha 1 - Návrh hry" in first.description and "Úloha 2" in first.description
    assert len(first.evidence) == 3 and all(e["quote_verified"] for e in first.evidence)


def test_bare_week_number_from_schedule_table():
    text = "5\n1. odovzdávka - Výskum, návrh a papierový prototyp"
    raw = [
        {"kind": "assignment", "title": "1. odovzdávka", "deadline_raw": "5",
         "deadline_relative": True, "quote": "1. odovzdávka - Výskum, návrh a papierový prototyp"},
        {"kind": "assignment", "title": "Iné", "deadline_raw": "5", "deadline_relative": False,
         "quote": "1. odovzdávka - Výskum, návrh a papierový prototyp"},
    ]  # fmt: skip
    week, plain = extract_mod.build_items(raw, text, SOURCE, REF)
    assert week.deadline_raw == "5. týždeň" and week.deadline_relative
    assert plain.deadline_raw == "5"  # not marked relative by the model -> left as is


def test_items_without_deadline_are_not_merged():
    raw = [
        {"kind": "assignment", "title": "Úloha 1 - Návrh hry", "quote": "Úloha 1 - Návrh hry"},
        {"kind": "assignment", "title": "Úloha 2 - Implementujeme jadro hry",
         "quote": "Úloha 2 - Implementujeme jadro hry"},
    ]  # fmt: skip
    assert len(extract_mod.build_items(raw, KP_TEXT, SOURCE, REF)) == 2


COURSES = [
    {"code": "UX", "name": "Používateľské rozhrania a používateľský zážitok"},
    {"code": "ISI", "name": "Inteligentné systémy v informatike"},
    {"code": "SMART-IoT", "name": "Internet vecí a chytré zariadenia"},
]


def test_resolve_course_variants():
    r = extract_mod.resolve_course
    assert r("ux", None, "", COURSES) == ("UX", COURSES[0]["name"])
    assert r(None, "Internet vecí a chytré zariadenia", "", COURSES)[0] == "SMART-IoT"
    assert r(None, "ISI – bonusové zadanie", "", COURSES)[0] == "ISI"
    text = "Predmet: UX – posun termínu\n\nOdovzdajte do piatka."
    assert r(None, None, text, COURSES)[0] == "UX"
    both = "UX aj ISI majú termín"
    assert r(None, None, both, COURSES) == (None, None)  # ambiguous -> no guess
    assert r("ZAP", "Programovanie", "ZAP", COURSES) == ("ZAP", "Programovanie")  # unknown stays
    assert r("UX", None, "", None) == ("UX", None)  # no course list -> unchanged
    bproj = COURSES + [{"code": "BProj", "name": "Bakalársky projekt"}]
    assert r(None, None, "osnova", bproj, title="Osnova bakalárskej práce")[0] == "BProj"
    assert r(None, None, "x", bproj, title="Úloha")[0] is None  # no shared stem -> no guess


def test_other_items_outside_student_courses_are_dropped():
    text = "Prihlášky na Erasmus+ posielajte do 18. 12. 2026 12:00."
    raw = [{"kind": "other", "title": "Erasmus+", "deadline": "2026-12-18T12:00", "quote": text}]
    with_courses = SOURCE | {"courses": COURSES}
    assert extract_mod.build_items(raw, text, with_courses, REF) == []
    assert len(extract_mod.build_items(raw, text, SOURCE, REF)) == 1  # no course list: kept
    as_assignment = [raw[0] | {"kind": "assignment"}]
    (item,) = extract_mod.build_items(as_assignment, text, with_courses, REF)
    assert item.course_code is None and item.flags == ["uncertain"]  # kept, student decides


def test_unknown_deadline_is_uncertain_even_with_high_confidence():
    text = "Presný termín prezentácie upresním neskôr."
    raw = [{"kind": "other", "title": "Prezentácia", "quote": text, "confidence": 1.0}]
    (item,) = extract_mod.build_items(raw, text, SOURCE, REF)
    assert item.deadline is None and item.confidence == 0.7
    assert item.flags == ["uncertain"]


class FakeClient:
    def __init__(self, content: str, reject: tuple[str, ...] = ()):
        self.calls = 0
        self.kwargs: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self._content = content
        self._reject = set(reject)

    def with_options(self, **_options):
        return self

    def _create(self, **kwargs):
        self.calls += 1
        self.kwargs.append(kwargs)
        for name in self._reject:
            if name in kwargs:
                raise ValueError(f"unsupported parameter: {name}")
        msg = SimpleNamespace(content=self._content)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def _patch(monkeypatch, tmp_path, client):
    monkeypatch.setenv("AI_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(extract_mod, "get_client", lambda: client)
    monkeypatch.setattr(extract_mod, "get_extract_model", lambda: "test-model")
    monkeypatch.setattr(extract_mod, "get_extract_effort", lambda: "low")
    return client


@pytest.fixture
def fake(monkeypatch, tmp_path):
    client = FakeClient(json.dumps({"items": MODEL_ITEMS}, ensure_ascii=False))
    return _patch(monkeypatch, tmp_path, client)


def test_extract_sends_json_mode_and_effort(fake):
    extract_mod.extract(TEXT, SOURCE, REF)
    sent = fake.kwargs[0]
    assert sent["model"] == "test-model" and sent["reasoning_effort"] == "low"
    assert sent["response_format"] == {"type": "json_object"}


def test_extract_drops_rejected_optional_params(monkeypatch, tmp_path):
    client = FakeClient(
        json.dumps({"items": MODEL_ITEMS}, ensure_ascii=False),
        reject=("reasoning_effort", "response_format"),
    )
    _patch(monkeypatch, tmp_path, client)
    assert len(extract_mod.extract(TEXT, SOURCE, REF)) == 3
    assert client.calls == 3
    assert "reasoning_effort" not in client.kwargs[-1]
    assert "response_format" not in client.kwargs[-1]


def test_extract_uses_cache(fake):
    first = extract_mod.extract(TEXT, SOURCE, REF)
    second = extract_mod.extract(TEXT, SOURCE, REF)
    assert fake.calls == 1
    assert [i.to_dict() for i in first] == [i.to_dict() for i in second]
    assert len(first) == 3


def test_extract_bad_json_returns_empty(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, FakeClient("sorry, no json"))
    assert extract_mod.extract(TEXT, SOURCE, REF) == []


def test_extract_empty_text_skips_model(fake):
    assert extract_mod.extract("   ", SOURCE, REF) == []
    assert fake.calls == 0
