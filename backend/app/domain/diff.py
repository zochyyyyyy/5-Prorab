"""What changed in one task between two syncs (CONTRACT.md Change)."""

from app.core import clock

WATCHED = ("title", "submit_where", "points_max", "deliverable")


def _same_instant(a: str | None, b: str | None) -> bool:
    if a is None or b is None:
        return a == b
    return clock.parse(a) == clock.parse(b)


def _text(value: object) -> str | None:
    return None if value is None else str(value)


def diff_task(task_id: str, old: dict | None, new: dict, source_id: str, now: str) -> list[dict]:
    base = {
        "task_id": task_id,
        "course_code": new.get("course_code") or "",
        "detected_at": now,
        "source_id": source_id,
    }
    if old is None:
        return [{**base, "kind": "created", "field": "", "old_value": None, "new_value": None}]
    changes = []
    if not _same_instant(old.get("deadline"), new.get("deadline")):
        changes.append(
            {
                **base,
                "kind": "deadline_changed",
                "field": "deadline",
                "old_value": old.get("deadline"),
                "new_value": new.get("deadline"),
            }
        )
    for field in WATCHED:
        if old.get(field) != new.get(field):
            changes.append(
                {
                    **base,
                    "kind": "updated",
                    "field": field,
                    "old_value": _text(old.get(field)),
                    "new_value": _text(new.get(field)),
                }
            )
    if new.get("conflict") and not old.get("conflict"):
        changes.append(
            {**base, "kind": "conflict", "field": "deadline", "old_value": None, "new_value": None}
        )
    return changes
