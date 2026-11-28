"""extract(text, source) -> list[Item]: school obligations from one unstructured source.

Interface for the backend connectors (course pages, mails). Structured API sources (Moodle-sim,
MAIS-sim) are mapped deterministically by the backend and do not go through here.

Pipeline: cache lookup -> PERUN JSON extraction -> normalize -> quote check in code ->
deadline parse / relative-deadline detection -> confidence + flags -> de-duplicate.

Item fields follow the Task / Evidence objects in CONTRACT.md (v2). The backend adds id, status,
submission_status, conflict, reminders and updated_at, and resolves relative deadlines from the
timetable (deadline_relative=True, deadline_resolved_by="none" -> "timetable").
"""

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import date, datetime

from app.ai import cache, prompts
from app.ai.client import get_client, get_model
from app.ai.deadlines import TZ, is_relative, parse_deadline
from app.ai.quotes import verify_quote
from app.ai.service import _parse_json

log = logging.getLogger(__name__)

KINDS = {"assignment", "test", "exam", "exam_registration", "project", "other"}
_KIND_ALIASES = {
    "homework": "assignment",
    "zadanie": "assignment",
    "uloha": "assignment",
    "úloha": "assignment",
    "quiz": "test",
    "pisomka": "test",
    "písomka": "test",
    "credit": "test",
    "zapocet": "test",
    "zápočet": "test",
    "skuska": "exam",
    "skúška": "exam",
    "registration": "exam_registration",
    "projekt": "project",
}
MAX_TEXT_CHARS = 60_000
UNCERTAIN_BELOW = 0.6  # CONTRACT.md: confidence < 0.6 => flag "uncertain" (UI: verify)


@dataclass
class Item:
    kind: str  # assignment | test | exam | exam_registration | project | other
    title: str
    course_code: str | None = None
    course_name: str | None = None
    description: str | None = None
    deadline: str | None = None  # ISO 8601 with offset, Europe/Bratislava
    deadline_raw: str | None = None
    deadline_resolved_by: str = "none"  # explicit | none (backend: timetable | user)
    deadline_relative: bool = False  # True -> backend resolves it from the timetable
    deliverable: str | None = None
    submit_where: str | None = None
    points_max: float | None = None
    confidence: float = 0.5
    flags: list[str] = field(default_factory=list)  # "uncertain" only; backend adds the rest
    quote_match: str = "missing"  # exact | normalized | partial | missing (debug / eval)
    evidence: list[dict] = field(default_factory=list)  # CONTRACT.md Evidence objects

    def to_dict(self) -> dict:
        return asdict(self)


def _s(v) -> str | None:
    if v is None:
        return None
    v = v.strip() if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return v or None


def _kind(v) -> str | None:
    k = (_s(v) or "").lower().replace(" ", "_").replace("-", "_")
    k = _KIND_ALIASES.get(k, k)
    return k if k in KINDS else None


def _points(v) -> float | None:
    try:
        p = float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return p if 0 <= p <= 1000 else None


def _conf(v) -> float:
    try:
        return min(1.0, max(0.0, float(v)))
    except (TypeError, ValueError):
        return 0.5


def _call_model(text: str, source: dict, reference: date) -> str:
    client = get_client()
    messages = [
        {"role": "system", "content": prompts.EXTRACT_SYSTEM},
        {
            "role": "user",
            "content": prompts.EXTRACT_USER.format(
                reference_date=reference.isoformat(),
                source_type=source.get("type") or "unknown",
                course=source.get("course_code") or "unknown",
                text=text[:MAX_TEXT_CHARS],
            ),
        },
    ]
    kwargs = {"model": get_model(), "messages": messages, "temperature": 0.1}
    try:
        resp = client.chat.completions.create(**kwargs, response_format={"type": "json_object"})
    except Exception as exc:  # some providers reject response_format -> retry without it
        if "response_format" not in str(exc):
            raise
        log.warning("response_format rejected, retrying without it")
        resp = client.chat.completions.create(**kwargs)
    return resp.choices[0].message.content or ""


def build_items(raw_items: list, text: str, source: dict, reference: date) -> list[Item]:
    """Turn raw model items into verified Items. Pure function (no I/O), unit-tested."""
    items: list[Item] = []
    seen: set[tuple] = set()
    for raw in raw_items or []:
        if not isinstance(raw, dict):
            continue
        kind, title = _kind(raw.get("kind")), _s(raw.get("title"))
        if not kind or not title:
            continue

        quote = _s(raw.get("quote"))
        check = verify_quote(quote, text)
        confidence = _conf(raw.get("confidence")) * check.factor

        deadline_raw = _s(raw.get("deadline_raw"))
        relative = bool(raw.get("deadline_relative")) or is_relative(deadline_raw)
        deadline = parse_deadline(_s(raw.get("deadline")), reference)
        if deadline is None and deadline_raw and not relative:
            deadline = parse_deadline(deadline_raw, reference)
        if deadline is None:
            # relative: the backend still resolves it from the timetable; unknown: big penalty
            confidence *= 0.9 if relative else 0.7

        confidence = round(confidence, 2)
        flags = ["uncertain"] if confidence < UNCERTAIN_BELOW or check.match != "exact" else []

        key = (kind, title.lower(), deadline)
        if key in seen:
            continue
        seen.add(key)

        items.append(
            Item(
                kind=kind,
                title=title,
                course_code=_s(raw.get("course_code")) or source.get("course_code"),
                course_name=_s(raw.get("course_name")) or source.get("course_name"),
                description=_s(raw.get("description")),
                deadline=deadline,
                deadline_raw=deadline_raw,
                deadline_resolved_by="explicit" if deadline else "none",
                deadline_relative=relative,
                deliverable=_s(raw.get("deliverable")),
                submit_where=_s(raw.get("submit_where")),
                points_max=_points(raw.get("points_max", raw.get("points"))),
                confidence=confidence,
                flags=flags,
                quote_match=check.match,
                evidence=[
                    {
                        "source_id": source.get("id"),
                        "source_type": source.get("type"),
                        "url": source.get("url"),
                        "title": source.get("title"),
                        "quote": quote,
                        "quote_verified": check.match == "exact",
                        "fetched_at": source.get("fetched_at"),
                    }
                ],
            )
        )
    return items


def extract(text: str, source: dict, reference: date | None = None) -> list[Item]:
    """Extract obligations from one source text.

    source: {"id": "src_kp", "type": "course_page" | "mail" | ..., "url": str, "title": str,
             "fetched_at": ISO str, "course_code": optional hint, "course_name": optional}
    Never invents data: every item carries its quote and whether code verified it.
    """
    if not text or not text.strip():
        return []
    reference = reference or datetime.now(TZ).date()
    key = cache.make_key(
        prompts.EXTRACT_VERSION,
        get_model(),
        reference.isoformat(),
        source.get("type") or "",
        source.get("course_code") or "",
        text,
    )
    raw_items = cache.get(key)
    if raw_items is None:
        data = _parse_json(_call_model(text, source, reference))
        if data is None:
            log.warning("extract: model did not return valid JSON for %s", source.get("url"))
            return []
        raw_items = data.get("items") or []
        if not isinstance(raw_items, list):
            raw_items = []
        cache.put(key, raw_items)
    return build_items(raw_items, text, source, reference)
