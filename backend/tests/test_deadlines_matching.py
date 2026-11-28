from datetime import date, time

from app.config import DEFAULT_PROFILE, load_profile
from app.domain.deadlines import EXACT, RULE, WEEK_LABEL, LabSlot, parse_lab_slots, resolve
from app.domain.matching import assign_identities, identity, ordinal
from app.domain.semester import Semester

SEM = Semester.from_profile(load_profile(DEFAULT_PROFILE)["semester"])
REF = date(2026, 11, 28)
WED_0910 = LabSlot(2, time(9, 10))


def iso(res):
    return res.deadline.isoformat() if res.deadline else None


def test_semester_weeks():
    assert SEM.weeks == 13
    assert SEM.week_of(date(2026, 11, 27)) == 10
    assert SEM.monday(6) == date(2026, 10, 26)


def test_before_numbered_lab_without_and_with_timetable():
    res = resolve(None, ["Termín: pred začatím 6. cvičenia"], SEM, REF)
    assert (iso(res), res.specificity, res.factor) == ("2026-10-26T00:00:00+01:00", RULE, 0.6)
    res = resolve(None, ["pred začatím 13. cvičenia."], SEM, REF, WED_0910)
    assert iso(res) == "2026-12-16T09:10:00+01:00" and res.factor == 1.0


def test_next_lab_after_a_week_label():
    texts = ["5. týždeň", "Každú časť odovzdajte najneskôr pred začatím nasledujúceho cvičenia."]
    assert iso(resolve(None, texts, SEM, REF, WED_0910)) == "2026-10-28T09:10:00+01:00"


def test_end_of_week_semester_and_bare_week():
    assert iso(resolve(None, ["do konca 12. týždňa"], SEM, REF)) == "2026-12-13T23:59:00+01:00"
    assert iso(resolve(None, ["do konca semestra"], SEM, REF)) == "2026-12-18T23:59:00+01:00"
    res = resolve(None, ["9. týždeň"], SEM, REF)
    assert (iso(res), res.specificity) == ("2026-11-22T23:59:00+01:00", WEEK_LABEL)


def test_explicit_wins_and_nothing_is_none():
    res = resolve("2026-12-05T23:59:00+01:00", ["5. týždeň"], SEM, REF)
    assert (res.specificity, res.resolved_by) == (EXACT, "explicit")
    res = resolve(None, ["termín upresním neskôr"], SEM, REF)
    assert (res.deadline, res.resolved_by) == (None, "none")


def test_lab_slot_parsing():
    assert parse_lab_slots("UX=st 09:10, KP=Mon 11:00, bad, X=zz 1:00") == {
        "UX": WED_0910,
        "KP": LabSlot(0, time(11, 0)),
    }


def test_ordinals():
    assert ordinal("2. odovzdávka - Testovanie a digitálny prototyp") == 2
    assert ordinal("Zadanie časť 3") == 3
    assert ordinal("Odovzdanie finálneho projektu", "podľa pokynov tretej časti zadania") == 3
    assert ordinal("Úvod do UX") is None


def test_identity_groups_the_same_submission():
    a = identity("UX", "assignment", "1. odovzdávka - Výskum, návrh a papierový prototyp")
    b = identity("UX", "project", "Výskum, návrh a papierový prototyp (1. odovzdávka)")
    assert a == b == "UX|work|#1"
    assert identity("UX", "test", "1. písomka") != a


def test_titles_without_number_match_existing_tasks():
    existing = {"UX|work|zaverecna prezentacia projektu": "Záverečná prezentácia projektu"}
    items = [{"course": "UX", "kind": "assignment", "title": "Záverečná prezentácia projektu."}]
    assert assign_identities(items, existing) == ["UX|work|zaverecna prezentacia projektu"]
