"""Everything the sources said about one obligation -> one task.

- Text fields come from the most informative statement (most specific deadline, has points,
  verified quote, highest confidence).
- The deadline comes from the most specific statements only. If those disagree, the task gets
  a conflict with every value, and the earliest value stays the deadline until the student
  decides (being early is cheaper than being late).
- Every quote is kept as evidence.
"""

from dataclasses import dataclass

from app.core import clock
from app.domain.deadlines import Resolution
from app.domain.matching import ordinal

UNCERTAIN_BELOW = 0.6  # CONTRACT.md
AGREE_BONUS = 0.05
DATED_KINDS = {"exam", "test", "exam_registration"}  # known obligations even before a date


@dataclass(frozen=True)
class Candidate:
    source_id: str
    document_url: str
    course_code: str
    item: dict  # app.ai.extract.Item as dict
    resolution: Resolution
    document_title: str = ""

    @property
    def context(self) -> list[str]:
        """Texts where the submission number may appear when the item title lacks it; the page
        title last ("1. odovzdávka - …" on the submission's own page)."""
        quotes = [e.get("quote") or "" for e in self.item.get("evidence") or []]
        return [self.item.get("description") or "", *quotes, self.document_title]


def actionable(cand: Candidate) -> bool:
    """A course page item the student can act on: it has a date (or a rule for one), points, or
    is an exam/test. Weekly lab exercises ("Úloha 2.1") have none of these and are dropped."""
    item = cand.item
    return (
        cand.resolution.deadline is not None
        or item.get("points_max") is not None
        or item.get("kind") in DATED_KINDS
    )


def _authority(source_id: str) -> int:
    """Who a date is credited to when several sources state it: the portal that holds the
    assignment, then the course page, then mail (which often only repeats a date)."""
    if source_id in ("src_moodle", "src_mais"):
        return 0
    return 2 if source_id == "src_mail" else 1


def _verified(c: Candidate) -> bool:
    return any(e.get("quote_verified") for e in c.item.get("evidence") or [])


def _rank(c: Candidate) -> tuple:
    return (
        c.resolution.specificity,
        c.item.get("points_max") is not None,
        _verified(c),
        float(c.item.get("confidence") or 0),
        len(c.item.get("description") or ""),
    )


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _evidence(cands: list[Candidate]) -> list[dict]:
    out, seen = [], set()
    for c in cands:
        for e in c.item.get("evidence") or []:
            key = (e.get("url"), e.get("quote"))
            if key in seen or not e.get("quote"):
                continue
            seen.add(key)
            out.append(
                {
                    "source_id": e.get("source_id") or c.source_id,
                    "source_type": e.get("source_type") or "course_page",
                    "url": e.get("url") or c.document_url,
                    "title": _text(e.get("title")),
                    "quote": _text(e.get("quote")),
                    "quote_verified": bool(e.get("quote_verified")),
                    "fetched_at": e.get("fetched_at") or "",
                }
            )
    return out


def merge_group(cands: list[Candidate], course_name: str) -> dict:
    ranked = sorted(cands, key=_rank, reverse=True)
    best = ranked[0]

    def first(field: str) -> object:
        return next(
            (c.item.get(field) for c in ranked if c.item.get(field) not in (None, "")), None
        )

    dated = [c for c in cands if c.resolution.deadline is not None]
    top = max((c.resolution.specificity for c in dated), default=0)
    at_top = sorted(
        (c for c in dated if c.resolution.specificity == top),
        key=lambda c: (c.resolution.deadline, _authority(c.source_id)),
    )
    values: list[dict] = []
    for c in at_top:
        iso = clock.iso(c.resolution.deadline)
        if iso not in {v["value"] for v in values}:
            values.append({"value": iso, "source_id": c.source_id})
    chosen = at_top[0] if at_top else best
    deadline = values[0]["value"] if values else None
    conflict = {"field": "deadline", "values": values} if len(values) > 1 else None

    base = max(
        float(c.item.get("confidence") or 0) * c.resolution.factor for c in (at_top or cands)
    )
    agreeing = {c.document_url for c in at_top if clock.iso(c.resolution.deadline) == deadline}
    confidence = min(0.99, base + AGREE_BONUS * max(0, len(agreeing) - 1))
    if conflict:
        confidence = min(confidence, 0.7)
    if deadline is None:
        confidence = min(confidence, 0.5)
    confidence = round(confidence, 2)

    exact_quote = any(c.item.get("quote_match") == "exact" or _verified(c) for c in cands)
    flags = (["conflict"] if conflict else []) + (
        ["uncertain"] if confidence < UNCERTAIN_BELOW or not exact_quote else []
    )
    points = best.item.get("points_max")
    return {
        "course_code": best.course_code,
        "course_name": course_name,
        "kind": best.item.get("kind") or "other",
        "title": _text(
            next(
                (c.item.get("title") for c in ranked if ordinal(c.item.get("title") or "")),
                best.item.get("title"),
            )  # a title with its number ("2. odovzdávka …") reads best
        ),
        "description": _text(first("description")),
        "deadline": deadline,
        "deadline_raw": _text(chosen.item.get("deadline_raw")),
        "deadline_resolved_by": chosen.resolution.resolved_by if deadline else "none",
        "deliverable": _text(first("deliverable")),
        "submit_where": _text(first("submit_where")),
        "points_max": points if points is not None else first("points_max"),
        "submission_status": first("submission_status") or "unknown",
        "confidence": confidence,
        "flags": flags,
        "conflict": conflict,
        "evidence": _evidence(ranked),
    }
