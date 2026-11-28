from datetime import datetime

from app.ai import tasks as t
from app.ai.deadlines import TZ
from app.ai.extract import Item

NOW = datetime(2026, 11, 29, 20, 0, tzinfo=TZ)
SEMESTER = {
    "teaching_start": "2026-09-21",
    "teaching_end": "2026-12-18",
    "teaching_weeks": [
        {"week": w, "start": f"2026-{m}"} for w, m in [(11, "11-30"), (12, "12-07")]
    ],
}
LABS = [
    {"course_code": "SMART-IoT", "type": "lab", "start": "2026-11-24T13:00:00+01:00"},
    {"course_code": "SMART-IoT", "type": "lecture", "start": "2026-11-30T09:00:00+01:00"},
    {"course_code": "SMART-IoT", "type": "lab", "start": "2026-12-01T13:00:00+01:00"},
    {"course_code": "UX", "type": "lab", "start": "2026-12-08T10:00:00+01:00"},
]


def ev(source_id, source_type, quote="q"):
    return {"source_id": source_id, "source_type": source_type, "url": None, "title": None,
            "quote": quote, "quote_verified": True, "fetched_at": None}  # fmt: skip


def task(title, deadline=None, raw=None, course="UX", kind="assignment", src=("src_mail", "mail"),
         **kw):  # fmt: skip
    base = {"id": t.task_id(course, kind, title), "course_code": course, "kind": kind,
            "title": title, "deadline": deadline, "deadline_raw": raw,
            "deadline_resolved_by": "explicit" if deadline else "none", "flags": [],
            "confidence": 0.9, "evidence": [ev(*src)], "points_max": None}  # fmt: skip
    return base | kw


def test_to_task_has_contract_fields():
    item = Item(
        kind="assignment",
        title="Zadanie 3",
        course_code="ISI",
        confidence=0.95,
        deadline="2026-12-06T23:59:00+01:00",
        deadline_resolved_by="explicit",
        evidence=[ev("src_mail", "mail")],
        source_date="2026-11-23T09:30:00+01:00",
    )
    task = t.to_task(item, now=NOW)
    assert set(t.TASK_FIELDS) <= set(task)
    assert task["status"] == "proposed" and task["submission_status"] == "unknown"
    assert task["conflict"] is None and task["id"] == t.task_id("ISI", "assignment", "Zadanie 3")
    assert task["_source_date"] == "2026-11-23T09:30:00+01:00"
    assert set(t.public(task)) == set(t.TASK_FIELDS)


def test_week_number_end_of_week_and_lab_in_week():
    end = t.resolve_relative(task("Osnova", raw="do konca 12. týždňa"), SEMESTER, LABS)
    assert end["deadline"] == "2026-12-13T23:59:00+01:00"
    assert end["deadline_resolved_by"] == "timetable"
    lab = t.resolve_relative(task("2. časť", raw="12. týždeň"), SEMESTER, LABS)
    assert lab["deadline"] == "2026-12-08T10:00:00+01:00"  # UX lab in week 12
    fallback = t.resolve_relative(task("X", raw="6. týždeň"), {"teaching_start": "2026-09-21"})
    assert fallback["deadline"] == "2026-11-01T23:59:00+01:00"  # Sunday of week 6


def test_next_lab_counts_from_the_mail_date():
    prep = task("Schéma DHT22", raw="Do budúceho cvičenia", course="SMART-IoT")
    prep["_source_date"] = "2026-11-24T14:52:00+01:00"  # after the Tuesday lab
    resolved = t.resolve_relative(prep, SEMESTER, LABS)
    assert resolved["deadline"] == "2026-12-01T13:00:00+01:00"  # next lab, not the lecture


def test_unresolvable_or_explicit_stay_unchanged():
    vague = task("Prezentácia", raw="termín upresním neskôr", course="MSP")
    assert t.resolve_relative(vague, SEMESTER, LABS) == vague
    explicit = task("Zadanie", deadline="2026-12-04T23:59:00+01:00", raw="piatok 4. 12.")
    assert t.resolve_relative(explicit, SEMESTER, LABS) == explicit


def test_moodle_and_teacher_mail_become_one_conflict_card():
    moodle = task("Zadanie – časť 2: Prototyp používateľského rozhrania",
                  deadline="2026-12-02T23:59:00+01:00", src=("src_moodle", "moodle"),
                  points_max=10)  # fmt: skip
    mail = task("Zadanie – časť 2: Prototyp používateľského rozhrania",
                deadline="2026-12-04T23:59:00+01:00", src=("src_mail", "mail"))  # fmt: skip
    teams = task("2. časť zadania", raw="piatok 23:59", src=("src_teams", "mail"))
    other = task("Zadanie – časť 3: Implementácia", deadline="2026-12-13T23:59:00+01:00",
                 src=("src_moodle", "moodle"))  # fmt: skip
    merged = t.merge_across_sources([mail, teams, moodle, other])
    assert len(merged) == 2
    card = merged[0]
    assert card["flags"] == ["conflict"] and card["deadline"] == "2026-12-02T23:59:00+01:00"
    assert card["conflict"] == {"field": "deadline", "values": [
        {"value": "2026-12-04T23:59:00+01:00", "source_id": "src_mail"},
        {"value": "2026-12-02T23:59:00+01:00", "source_id": "src_moodle"}]}  # fmt: skip
    assert {e["source_id"] for e in card["evidence"]} == {"src_mail", "src_teams", "src_moodle"}
    assert card["points_max"] == 10 and merged[1]["title"].startswith("Zadanie – časť 3")


def test_different_numbers_courses_or_kinds_are_not_merged():
    a = task("Zadanie 2 – Rozhodovacie stromy", course="ISI")
    assert not t.same_task(a, task("Zadanie 3 – Neurónová sieť", course="ISI"))
    assert not t.same_task(a, task("Zadanie 2 – Rozhodovacie stromy", course="MSP"))
    assert not t.same_task(task("Skúška", kind="exam"), task("Skúška", kind="assignment"))
    same = task("Schéma zapojenia senzora DHT22", course="SMART-IoT")
    assert t.same_task(same, task("Príprava – schéma zapojenia DHT22", course="SMART-IoT"))


def test_vague_mail_does_not_make_moodle_task_uncertain():
    moodle = task("Zadanie 2 – Rozhodovacie stromy", deadline="2026-11-11T23:59:00+01:00",
                  course="ISI", src=("src_moodle", "moodle"))  # fmt: skip
    mail = task("Zadanie 2 – Rozhodovacie stromy", course="ISI", flags=["uncertain", "new"])
    (merged,) = t.merge_across_sources([mail, moodle])
    assert merged["flags"] == ["new"]


def test_merge_sorts_by_deadline_null_last():
    out = t.merge_across_sources([
        task("C", course="MSP"), task("B", deadline="2026-12-05T10:00:00+01:00", course="ISI"),
        task("A", deadline="2026-12-01T13:00:00+01:00", course="BProj"),
    ])  # fmt: skip
    assert [x["title"] for x in out] == ["A", "B", "C"]
