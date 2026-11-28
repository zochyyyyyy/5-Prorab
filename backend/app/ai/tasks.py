"""Helpers that turn AI items into CONTRACT.md Tasks for the backend sync.

    task = to_task(item)                                   # Item -> Task dict (contract shape)
    task = resolve_relative(task, semester, occurrences)  # "6. týždeň", "do budúceho cvičenia"
    tasks = merge_across_sources(tasks)                    # same task from Moodle + mail -> one,
                                                           # different deadlines -> "conflict"

All three are deterministic (no PERUN calls) and work on plain Task dicts, so the backend can
also feed in tasks it mapped itself from Moodle-sim / MAIS-sim.

semester:    GET {SIM_BASE_URL}/semester  (needs "teaching_weeks" [{week, start}] or
             "teaching_start"; "teaching_end")
occurrences: GET {SIM_BASE_URL}/timetable.json?week=N -> week.occurrences, for the weeks around
             today ([{course_code, type, start, ...}], type "lecture" or a lab type)
"""

import hashlib
import re
from datetime import date, datetime, time, timedelta
from difflib import SequenceMatcher

from app.ai.deadlines import TZ
from app.ai.quotes import normalize

TASK_FIELDS = (
    "id", "course_code", "course_name", "kind", "title", "description", "deadline",
    "deadline_raw", "deadline_resolved_by", "deliverable", "submit_where", "points_max",
    "status", "submission_status", "confidence", "flags", "conflict", "evidence", "reminders",
    "updated_at",
)  # fmt: skip
_SAME_FAMILY = {"assignment": "work", "project": "work", "other": "work"}
_WEEK_RE = re.compile(r"(\d{1,2})\.\s*t[yý][zž]d", re.IGNORECASE)
_NEXT_LAB_RE = re.compile(
    r"(bud[uú]c|nasleduj|najbli[zž]|ďal[sš]|dal[sš])\S*\s+(cvi[cč]eni|labor|semin[aá]r)"
    r"|next\s+(lab|exercise|seminar|class)",
    re.IGNORECASE,
)
_SEMESTER_END_RE = re.compile(r"konca\s+semestra|end\s+of\s+(the\s+)?(semester|term)", re.I)
END_OF_DAY = time(23, 59)


# ---------------------------------------------------------------- Item -> Task
def task_id(course_code: str | None, kind: str, title: str) -> str:
    key = f"{(course_code or '').lower()}|{kind}|{normalize(title)}"
    return "tsk_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]


def to_task(item, now: datetime | None = None) -> dict:
    """An extract.Item (or its dict) -> a CONTRACT.md Task with status "proposed"."""
    d = item.to_dict() if hasattr(item, "to_dict") else dict(item)
    now = now or datetime.now(TZ)
    task = {
        "id": d.get("id") or task_id(d.get("course_code"), d["kind"], d["title"]),
        "course_code": d.get("course_code"),
        "course_name": d.get("course_name"),
        "kind": d["kind"],
        "title": d["title"],
        "description": d.get("description"),
        "deadline": d.get("deadline"),
        "deadline_raw": d.get("deadline_raw"),
        "deadline_resolved_by": d.get("deadline_resolved_by") or "none",
        "deliverable": d.get("deliverable"),
        "submit_where": d.get("submit_where"),
        "points_max": d.get("points_max"),
        "status": d.get("status") or "proposed",
        "submission_status": d.get("submission_status") or "unknown",
        "confidence": d.get("confidence", 0.5),
        "flags": list(d.get("flags") or []),
        "conflict": None,
        "evidence": list(d.get("evidence") or []),
        "reminders": list(d.get("reminders") or []),
        "updated_at": now.isoformat(timespec="seconds"),
    }
    # internal hints for resolve_relative(); the backend drops keys outside TASK_FIELDS
    task["_relative"] = bool(d.get("deadline_relative"))
    task["_source_date"] = d.get("source_date")
    return task


def public(task: dict) -> dict:
    """Only the CONTRACT.md Task fields (drops internal "_..." hints)."""
    return {k: task.get(k) for k in TASK_FIELDS}


# ---------------------------------------------------------------- relative deadlines
def _week_monday(week: int, semester: dict) -> date | None:
    for w in semester.get("teaching_weeks") or []:
        if int(w.get("week", -1)) == week and w.get("start"):
            return date.fromisoformat(w["start"])
    start = semester.get("teaching_start") or semester.get("week1_monday")
    if not start:
        return None
    return date.fromisoformat(start) + timedelta(weeks=week - 1)


def _iso(day: date, at: time = END_OF_DAY) -> str:
    return datetime.combine(day, at, tzinfo=TZ).isoformat()


def _parse(value: str | None) -> datetime | None:
    try:
        dt = datetime.fromisoformat(value) if value else None
    except ValueError:
        return None
    if dt and dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt


def _labs(task: dict, occurrences: list[dict]) -> list[dict]:
    code = (task.get("course_code") or "").lower()
    return sorted(
        (o for o in occurrences or [] if (o.get("course_code") or "").lower() == code
         and o.get("type") != "lecture" and _parse(o.get("start"))),
        key=lambda o: o["start"],
    )  # fmt: skip


def resolve_relative(
    task: dict,
    semester: dict | None = None,
    occurrences: list[dict] | None = None,
    now: datetime | None = None,
) -> dict:
    """Fill `deadline` of a relative deadline from the semester calendar / timetable.

    - "N. týždeň", "do konca N. týždňa": the course's lab in week N if the timetable has it,
      otherwise Sunday 23:59 of teaching week N (same rule as the simulator seed).
    - "do budúceho cvičenia", "next lab": the course's first lab after the source was written.
    - "do konca semestra": last teaching day 23:59.
    Sets deadline_resolved_by "timetable" and keeps deadline_raw as the evidence of the rule.
    Tasks with a deadline already, or that cannot be resolved, are returned unchanged.
    """
    if task.get("deadline") or not task.get("deadline_raw"):
        return task
    raw = task["deadline_raw"]
    semester = semester or {}
    labs = _labs(task, occurrences or [])
    resolved = None

    week = _WEEK_RE.search(raw)
    if week and semester:
        n = int(week.group(1))
        monday = _week_monday(n, semester)
        if monday:
            sunday = monday + timedelta(days=6)
            in_week = [o for o in labs if monday <= _parse(o["start"]).date() <= sunday]
            if in_week and "konca" not in raw.lower():
                resolved = in_week[0]["start"]
            else:
                resolved = _iso(monday + timedelta(days=6))
    elif _NEXT_LAB_RE.search(raw):
        after = _parse(task.get("_source_date")) or now or datetime.now(TZ)
        nxt = next((o for o in labs if _parse(o["start"]) > after), None)
        resolved = nxt["start"] if nxt else None
    elif _SEMESTER_END_RE.search(raw) and semester.get("teaching_end"):
        resolved = _iso(date.fromisoformat(semester["teaching_end"]))

    if resolved:
        task = task | {"deadline": resolved, "deadline_resolved_by": "timetable"}
    return task


# ---------------------------------------------------------------- merge across sources
# generic words that say nothing about WHICH task it is ("odovzdanie 2. časti zadania")
_STOP_STEMS = {"odov", "term", "prip", "ulo", "uloh", "the", "and", "pre", "pri", "pred"}


def _tokens(title: str) -> set[str]:
    """4-letter stems (Slovak inflection: časť/časti, zadanie/zadania) + numbers, minus filler."""
    words = re.findall(r"[a-z]+|\d+", normalize(title))
    stems = {w if w.isdigit() else w[:4] for w in words if w.isdigit() or len(w) > 2}
    return stems - _STOP_STEMS


def same_task(a: dict, b: dict) -> bool:
    """Same obligation reported by two sources? Same course, compatible kind, similar title."""
    if (a.get("course_code") or "").lower() != (b.get("course_code") or "").lower():
        return False
    if not a.get("course_code"):
        return False
    ka, kb = a["kind"], b["kind"]
    if ka != kb and not (_SAME_FAMILY.get(ka) and _SAME_FAMILY.get(ka) == _SAME_FAMILY.get(kb)):
        return False
    ta, tb = _tokens(a["title"]), _tokens(b["title"])
    na, nb = {t for t in ta if t.isdigit()}, {t for t in tb if t.isdigit()}
    if na and nb and not (na & nb):  # "Zadanie 2" vs "Zadanie 3"
        return False
    if not ta or not tb:
        return False
    overlap = len(ta & tb) / min(len(ta), len(tb))
    ratio = SequenceMatcher(None, normalize(a["title"]), normalize(b["title"])).ratio()
    return overlap >= 0.8 or ratio >= 0.8


def _source_rank(task: dict) -> tuple:
    types = [e.get("source_type") for e in task.get("evidence") or []]
    return ("moodle" in types, "mais" in types, task.get("confidence") or 0)


def merge_across_sources(tasks: list[dict]) -> list[dict]:
    """Group tasks that describe the same obligation; differing deadlines become a conflict.

    The merged task keeps the title of its most authoritative source (Moodle > MAIS > others),
    every evidence quote and the EARLIEST deadline (safe default until the student decides via
    POST /api/tasks/{id}/resolve-conflict). Sorted by deadline, null last (CONTRACT.md).
    """
    groups: list[list[dict]] = []
    for task in tasks:
        for group in groups:
            if any(same_task(task, other) for other in group):
                group.append(task)
                break
        else:
            groups.append([task])

    merged = []
    for group in groups:
        if len(group) == 1:
            merged.append(group[0])
            continue
        best = max(group, key=_source_rank)
        base = dict(best)
        evidence, seen = [], set()
        for t in group:
            for ev in t.get("evidence") or []:
                key = (ev.get("source_id"), ev.get("quote"))
                if key not in seen:
                    seen.add(key)
                    evidence.append(ev)
        values = []
        for t in group:
            if t.get("deadline") and t["deadline"] not in [v["value"] for v in values]:
                src = (t.get("evidence") or [{}])[0].get("source_id")
                values.append({"value": t["deadline"], "source_id": src})
        # "uncertain" follows the authoritative task only: a vague mail must not taint Moodle
        others = [f for t in group if t is not best for f in t.get("flags") or []]
        flags = list(
            dict.fromkeys([*base.get("flags", []), *(f for f in others if f != "uncertain")])
        )
        base.update(
            evidence=evidence,
            confidence=max(t.get("confidence") or 0 for t in group),
            points_max=base.get("points_max")
            or next((t["points_max"] for t in group if t.get("points_max")), None),
        )
        if values:
            earliest = min(values, key=lambda v: _parse(v["value"]))
            base["deadline"] = earliest["value"]
        if len(values) > 1:
            base["conflict"] = {"field": "deadline", "values": values}
            flags = [*flags, "conflict"] if "conflict" not in flags else flags
        base["flags"] = flags
        merged.append(base)

    def order(t: dict) -> tuple:
        dt = _parse(t.get("deadline"))
        return (dt is None, dt.timestamp() if dt else 0.0)

    return sorted(merged, key=order)
