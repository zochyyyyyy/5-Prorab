from app.core import clock
from app.domain.deadlines import EXACT, Resolution
from app.domain.merge import Candidate, merge_group


def cand(source_id: str, deadline: str, **item) -> Candidate:
    return Candidate(
        source_id=source_id,
        document_url=f"http://sim/{source_id}",
        course_code="UX",
        item={"title": "Zadanie – časť 2", "kind": "assignment", "confidence": 0.9, **item},
        resolution=Resolution(clock.parse(deadline), "explicit", EXACT, 1.0),
    )


def test_conflict_names_moodle_for_the_shared_date():
    # The teacher's mail repeats the original date and gives a new one; Moodle has the original.
    mail_old = cand("src_mail", "2026-12-02T23:59:00+01:00")
    mail_new = cand("src_mail", "2026-12-04T23:59:00+01:00")
    moodle = cand("src_moodle", "2026-12-02T23:59:00+01:00", points_max=15)

    task = merge_group([mail_old, mail_new, moodle], "UX")

    assert task["conflict"]["values"] == [
        {"value": "2026-12-02T23:59:00+01:00", "source_id": "src_moodle"},
        {"value": "2026-12-04T23:59:00+01:00", "source_id": "src_mail"},
    ]
    assert task["deadline"] == "2026-12-02T23:59:00+01:00"
