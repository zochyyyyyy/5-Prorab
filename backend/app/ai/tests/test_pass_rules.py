import json
from types import SimpleNamespace

from app.ai import extract as extract_mod
from app.ai import pass_rules as pr

KP = (
    "Podmienky pre získanie zápočtu\n"
    "Získanie aspoň 21 zo 40 možných bodov za cvičenia.\n"
    "1. termín (6. týždeň), max 10 bodov.\n2. termín (9. týždeň), max 10 bodov.\n"
    "3. termín (13. týždeň), max 10 bodov.\nAktivita a prístup k riešeniu úloh max 10 bodov.\n"
    "Podmienkou získania zápočtu je odovzdanie zadania."
)
GOOD = {
    "points_needed": 21,
    "points_max": 40,
    "components": [
        {"name": "1. termín", "points_max": 10},
        {"name": "2. termín", "points_max": 10},
        {"name": "3. termín", "points_max": 10},
        {"name": "Aktivita", "points_max": 10},
    ],
    "other_conditions": ["odovzdanie zadania"],
    "pass_rules_text": "Zápočet: aspoň 21 zo 40 bodov.",
    "quote": "Získanie aspoň 21 zo 40 možných bodov za cvičenia.",
    "confidence": 0.9,
}


def test_regex_finds_needed_and_max():
    assert pr.regex_rules(KP)[:2] == (21.0, 40.0)
    assert pr.regex_rules("Podmienka zápočtu: min. 25 bodov z 50.")[:2] == (25.0, 50.0)
    assert pr.regex_rules("Získať aspoň 21 z možných 40 bodov za zápočet.")[:2] == (21.0, 40.0)
    assert pr.regex_rules("Prednášky sú nepovinné.") is None


def test_good_model_rules_pass_all_checks():
    rules = pr.build_rules(GOOD, KP)
    assert (rules.points_needed, rules.points_max) == (21, 40)
    assert rules.quote_verified and rules.flags == [] and rules.confidence == 0.9
    assert rules.other_conditions == ["odovzdanie zadania"] and rules.method == "model"


def test_wrong_numbers_or_invented_quote_are_uncertain():
    wrong = GOOD | {"points_needed": 25}
    assert pr.build_rules(wrong, KP).flags == ["uncertain"]  # 25 not in quote, regex says 21
    invented = GOOD | {"quote": "Zápočet je za 21 bodov zo 40."}
    rules = pr.build_rules(invented, KP)
    assert not rules.quote_verified and rules.flags == ["uncertain"]
    bad_sum = GOOD | {"components": [{"name": "Zadanie", "points_max": 30}]}
    assert pr.build_rules(bad_sum, KP).flags == ["uncertain"]


def test_regex_fallback_when_model_gives_nothing():
    rules = pr.build_rules(None, KP)
    assert (rules.points_needed, rules.points_max, rules.method) == (21.0, 40.0, "regex")
    assert rules.quote == "Získanie aspoň 21 zo 40 možných bodov za cvičenia."
    assert pr.build_rules(None, "Bez pravidiel.") is None


class FakeClient:
    def __init__(self, content):
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self._content = content

    def with_options(self, **_):
        return self

    def _create(self, **_kwargs):
        self.calls += 1
        if isinstance(self._content, Exception):
            raise self._content
        msg = SimpleNamespace(content=self._content)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def _patch(monkeypatch, tmp_path, client):
    monkeypatch.setenv("AI_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(extract_mod, "get_client", lambda: client)
    for mod in (extract_mod, pr):
        monkeypatch.setattr(mod, "get_extract_model", lambda: "test-model")
        monkeypatch.setattr(mod, "get_extract_effort", lambda: "low")


def test_extract_pass_rules_uses_cache(monkeypatch, tmp_path):
    client = FakeClient(json.dumps({"rules": GOOD}, ensure_ascii=False))
    _patch(monkeypatch, tmp_path, client)
    first = pr.extract_pass_rules(KP, "KP")
    second = pr.extract_pass_rules(KP, "KP")
    assert client.calls == 1 and first.to_dict() == second.to_dict()
    assert first.points_needed == 21


def test_extract_pass_rules_falls_back_to_regex_when_perun_fails(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, FakeClient(RuntimeError("503 overloaded")))
    rules = pr.extract_pass_rules(KP, "KP")
    assert rules.method == "regex" and rules.points_needed == 21.0


def test_no_rules_on_page(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, FakeClient('{"rules": null}'))
    assert pr.extract_pass_rules("Harmonogram prednášok.", "UX") is None
