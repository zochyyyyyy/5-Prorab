import sqlite3

from app.storage.db import dumps


def evidence(**kw) -> dict:
    return {
        "source_id": "src_ux",
        "source_type": "course_page",
        "url": "https://kurzy.kpi.fei.tuke.sk/ux/assignments/bp.html",
        "title": "Zadanie",
        "quote": "2. odovzdávka do konca 9. týždňa",
        "quote_verified": True,
        "fetched_at": "2026-11-28T18:00:00+01:00",
        **kw,
    }


def insert_task(conn: sqlite3.Connection, task_id: str = "tsk_1", **data) -> str:
    base = {
        "course_code": "UX",
        "course_name": "Používateľské rozhrania a používateľský zážitok",
        "kind": "assignment",
        "title": "2. odovzdávka",
        "deadline": "2026-12-03T23:59:00+01:00",
        "deadline_raw": "9. týždeň",
        "deadline_resolved_by": "timetable",
        "confidence": 0.9,
        "flags": [],
        "conflict": None,
        "evidence": [evidence()],
    }
    base.update(data)
    conn.execute(
        "INSERT INTO tasks (id, identity, source_ids, data, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (
            task_id,
            f"UX:{task_id}",
            dumps(["src_ux"]),
            dumps(base),
            "2026-11-28T18:00:00+01:00",
            "2026-11-28T18:00:00+01:00",
        ),
    )
    return task_id
