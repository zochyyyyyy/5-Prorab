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
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime

from app.ai import cache, prompts
from app.ai.client import (
    AIUnavailable,
    get_client,
    get_extract_effort,
    get_extract_model,
    get_fallback_model,
)
from app.ai.deadlines import TZ, is_relative, parse_deadline
from app.ai.jsonparse import parse_json_object
from app.ai.quotes import normalize, verify_quote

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
EXTRACT_TIMEOUT_S = 60
EXTRACT_RETRIES = 2
# after every model failed, skip PERUN for this long so a sync with many sources fails fast
PERUN_COOLDOWN_S = 60.0
_down_until = 0.0
_down_reason = ""
SEMESTER_WEEKS = 14
UNCERTAIN_BELOW = 0.6  # CONTRACT.md: confidence < 0.6 => flag "uncertain" (UI: verify)
_WEEK_RE = re.compile(r"(\d{1,2})\.\s*t[yý][zž]d|\bweek\s+(\d{1,2})\b", re.IGNORECASE)
_SUBMISSION_RE = re.compile(r"odovzd|term[ií]n|submission|deadline", re.IGNORECASE)
_MATCH_RANK = {"exact": 3, "normalized": 2, "partial": 1, "missing": 0}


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
    # when the source itself was written (mail date); relative deadlines count from here
    source_date: str | None = None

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


def _courses_block(courses: list[dict] | None) -> str:
    if not courses:
        return "(unknown)"
    return "\n".join(f"{c['code']} = {c.get('name') or ''}".rstrip() for c in courses)


def _stems(text: str) -> set[str]:
    """First 6 letters of each word with 6+ letters (Slovak inflection: bakalársky/bakalárskej)."""
    return {w[:6] for w in re.findall(r"[a-z]{6,}", normalize(text))}


def resolve_course(
    code: str | None,
    name: str | None,
    text: str,
    courses: list[dict] | None,
    title: str | None = None,
) -> tuple[str | None, str | None]:
    """Map the model's course guess (or the text itself) to one of the student's known courses.

    Deterministic, so a course is never invented: model code -> model name -> code inside the
    model's strings -> the only course the source text mentions -> the only course whose name
    shares a word stem with the item title. Unknown courses stay as given.
    """
    if not courses:
        return code, name
    by_code = {c["code"].lower(): c for c in courses}

    def pick(c: dict) -> tuple[str, str | None]:
        return c["code"], c.get("name")

    if code and code.strip().lower() in by_code:
        return pick(by_code[code.strip().lower()])
    nn = normalize(name or "")
    for c in courses:
        cn = normalize(c.get("name") or "")
        if nn and cn and len(nn) >= 4 and (nn in cn or cn in nn):
            return pick(c)
    for guess in (code, name):
        for c in courses:
            if guess and re.search(rf"(?<![\w-]){re.escape(c['code'])}(?![\w-])", guess):
                return pick(c)

    nt = normalize(text)
    mentioned = [
        c
        for c in courses
        if re.search(rf"(?<![\w-]){re.escape(c['code'])}(?![\w-])", text)
        or (c.get("name") and normalize(c["name"]) in nt)
    ]
    if len(mentioned) == 1:
        return pick(mentioned[0])
    title_stems = _stems(title or "")
    by_stem = [c for c in courses if title_stems & _stems(c.get("name") or "")]
    if len(by_stem) == 1:
        return pick(by_stem[0])
    return code, name


def _complete_with(client, model: str, messages: list[dict]) -> str:
    """One JSON-mode completion; optional params a model rejects are dropped and retried."""
    kwargs = {"model": model, "messages": messages, "temperature": 0.1}
    optional = {"response_format": {"type": "json_object"}}
    effort = get_extract_effort()
    if effort:
        optional["reasoning_effort"] = effort
    while True:
        try:
            resp = client.chat.completions.create(**kwargs, **optional)
            return resp.choices[0].message.content or ""
        except Exception as exc:
            rejected = next((name for name in optional if name in str(exc)), None)
            if rejected is None:
                raise
            log.warning("%s rejected by %s, retrying without it", rejected, model)
            optional.pop(rejected)


def complete_json(messages: list[dict]) -> str:
    """JSON-mode chat completion with the extraction model, then the fallback model.

    Short timeout + few retries per model: one slow source must not stall a sync. Raises
    AIConfigError when PERUN is not configured and AIUnavailable when no model answered –
    callers report that as an error of the one source, never of the whole sync.
    """
    global _down_until, _down_reason
    client = get_client().with_options(timeout=EXTRACT_TIMEOUT_S, max_retries=EXTRACT_RETRIES)
    if time.monotonic() < _down_until:  # PERUN just failed: fail fast instead of ~30 s/source
        raise AIUnavailable(f"PERUN unavailable (cooling down after: {_down_reason})")
    models = [get_extract_model()]
    fallback = get_fallback_model()
    if fallback and fallback not in models:
        models.append(fallback)
    last: Exception | None = None
    for model in models:
        try:
            return _complete_with(client, model, messages)
        except Exception as exc:  # 429 / 503 / timeout / connection
            log.warning("PERUN model %s failed: %s: %s", model, type(exc).__name__, exc)
            last = exc
    _down_until = time.monotonic() + PERUN_COOLDOWN_S
    _down_reason = f"{type(last).__name__}: {last}"
    raise AIUnavailable(f"PERUN unavailable ({', '.join(models)}): {last}") from last


def _call_model(text: str, source: dict, reference: date) -> str:
    messages = [
        {"role": "system", "content": prompts.EXTRACT_SYSTEM},
        {
            "role": "user",
            "content": prompts.EXTRACT_USER.format(
                reference_date=reference.isoformat(),
                source_type=source.get("type") or "unknown",
                course=source.get("course_code") or "unknown",
                courses=_courses_block(source.get("courses")),
                text=text[:MAX_TEXT_CHARS],
            ),
        },
    ]
    return complete_json(messages)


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
        bare = re.fullmatch(r"(\d{1,2})\.?", deadline_raw or "")
        if relative and bare and 1 <= int(bare.group(1)) <= SEMESTER_WEEKS:
            # schedule tables list the week as a bare number ("5" next to "1. odovzdávka")
            deadline_raw = f"{int(bare.group(1))}. týždeň"
        deadline = parse_deadline(_s(raw.get("deadline")), reference)
        if deadline is None and deadline_raw and not relative:
            deadline = parse_deadline(deadline_raw, reference)
        if deadline is None:
            # relative: the backend still resolves it from the timetable; unknown: big penalty
            confidence *= 0.9 if relative else 0.7

        confidence = round(confidence, 2)
        # CONTRACT.md: unknown deadline => "uncertain"; so are low confidence and unverified quotes
        uncertain = (
            confidence < UNCERTAIN_BELOW
            or check.match != "exact"
            or (deadline is None and not relative)
        )
        flags = ["uncertain"] if uncertain else []
        course_code, course_name = resolve_course(
            _s(raw.get("course_code")) or source.get("course_code"),
            _s(raw.get("course_name")) or source.get("course_name"),
            text,
            source.get("courses"),
            title=title,
        )
        known = {c["code"].lower() for c in source.get("courses") or []}
        if known and (course_code or "").lower() not in known:
            if kind == "other":
                continue  # not about any of the student's courses (library, survey…)
            if "uncertain" not in flags:
                flags.append("uncertain")  # e.g. Erasmus: let the student decide

        key = (kind, title.lower(), deadline)
        if key in seen:
            continue
        seen.add(key)

        items.append(
            Item(
                kind=kind,
                title=title,
                course_code=course_code,
                course_name=course_name,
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
                source_date=source.get("published_at"),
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
    return merge_same_deadline(items)


def _deadline_key(item: Item) -> str | None:
    if item.deadline:
        return item.deadline
    m = _WEEK_RE.search(item.deadline_raw or "")
    return f"week:{int(m.group(1) or m.group(2))}" if m else None


def _rank(item: Item) -> tuple:
    """Which item of a group represents it: has points, looks like a submission, is surest."""
    return (
        item.points_max is not None,
        bool(_SUBMISSION_RE.search(item.title)),
        _MATCH_RANK[item.quote_match],
        item.confidence,
        -len(item.title),
    )


def merge_same_deadline(items: list[Item]) -> list[Item]:
    """One source, same course + kind + deadline (date or semester week) => one obligation.

    Models sometimes list every lab exercise next to the submission that collects them
    ("Úloha 1..4" + "Odovzdanie 1", all in week 6). Those become one item whose description
    names the merged titles and whose evidence keeps every quote.
    """
    groups: dict[tuple, list[Item]] = {}
    order: list[tuple] = []
    for i, it in enumerate(items):
        dk = _deadline_key(it)
        key = ((it.course_code or "").lower(), it.kind, dk) if dk else ("_single", i)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(it)

    merged: list[Item] = []
    for key in order:
        group = groups[key]
        if len(group) == 1:
            merged.append(group[0])
            continue
        best = max(group, key=_rank)
        others = [it.title for it in group if it is not best]
        includes = "Zahŕňa: " + "; ".join(others)
        best.description = f"{best.description} {includes}" if best.description else includes
        if best.points_max is None:
            best.points_max = next((it.points_max for it in group if it.points_max), None)
        seen_quotes = {e["quote"] for e in best.evidence}
        for it in group:
            for ev in it.evidence:
                if ev["quote"] not in seen_quotes:
                    best.evidence.append(ev)
                    seen_quotes.add(ev["quote"])
        best.confidence = max(it.confidence for it in group)
        best.quote_match = max((it.quote_match for it in group), key=_MATCH_RANK.__getitem__)
        uncertain = best.confidence < UNCERTAIN_BELOW or best.quote_match != "exact"
        best.flags = ["uncertain"] if uncertain else []
        merged.append(best)
    return merged


def extract(text: str, source: dict, reference: date | None = None) -> list[Item]:
    """Extract obligations from one source text.

    source: {"id": "src_kp", "type": "course_page" | "mail" | ..., "url": str, "title": str,
             "fetched_at": ISO str, "course_code": optional hint, "course_name": optional,
             "courses": optional [{"code": "UX", "name": "..."}] – the student's courses, used
             to map every item to a known course_code}
    Never invents data: every item carries its quote and whether code verified it.
    """
    if not text or not text.strip():
        return []
    reference = reference or datetime.now(TZ).date()
    key = cache.make_key(
        prompts.EXTRACT_VERSION,
        get_extract_model(),
        get_extract_effort() or "",
        reference.isoformat(),
        source.get("type") or "",
        source.get("course_code") or "",
        _courses_block(source.get("courses")),
        text,
    )
    raw_items = cache.get(key)
    if raw_items is None:
        data = parse_json_object(_call_model(text, source, reference))
        if data is None:
            log.warning("extract: model did not return valid JSON for %s", source.get("url"))
            return []
        raw_items = data.get("items") or []
        if not isinstance(raw_items, list):
            raw_items = []
        cache.put(key, raw_items)
    return build_items(raw_items, text, source, reference)


def extract_course_page(
    url: str,
    course_code: str | None = None,
    course_name: str | None = None,
    source_id: str | None = None,
    courses: list[dict] | None = None,
    reference: date | None = None,
) -> list[Item]:
    """extract() for one REAL public course page: fetch politely, HTML -> text, extract.

    Falls back to the cached/committed snapshot when the page cannot be fetched (then the
    evidence fetched_at is the snapshot time). Use app.ai.pages.fetch_page() directly if the
    backend needs the Source status ("ok" / "stale").
    """
    from app.ai.pages import fetch_page

    page = fetch_page(url)
    source = {
        "id": source_id or f"src_{(course_code or 'page').lower()}",
        "type": "course_page",
        "url": url,
        "title": page.title,
        "fetched_at": page.fetched_at,
        "course_code": course_code,
        "course_name": course_name,
        "courses": courses,
    }
    return extract(page.text, source, reference)


def mail_text(message: dict) -> str:
    """Text the model sees for one mail: header lines (sender, subject, date) + plain body."""
    header = [
        f"Od: {message.get('from_name') or message.get('from_email') or ''}".rstrip(),
        f"Predmet: {message.get('subject') or ''}".rstrip(),
        f"Dátum: {message.get('date') or ''}".rstrip(),
    ]
    return "\n".join(header) + "\n\n" + (message.get("body") or "")


def extract_mail(
    message: dict,
    reference: date | None = None,
    source_id: str = "src_mail",
    mail_base_url: str | None = None,
    courses: list[dict] | None = None,
) -> list[Item]:
    """extract() for one mailbox message in the simulator shape
    {id, from_name, from_email, subject, date, body, system}.

    Evidence url is "<mail_base_url>/mail/#<id>" (CONTRACT.md example), title is the subject.
    courses: the student's courses [{"code", "name"}] (from MAIS enrollments) for course mapping.
    """
    url = f"{mail_base_url.rstrip('/')}/mail/#{message.get('id')}" if mail_base_url else None
    source = {
        "id": source_id,
        "type": "mail",
        "url": url,
        "title": message.get("subject"),
        "fetched_at": datetime.now(TZ).isoformat(timespec="seconds"),
        "published_at": message.get("date"),
        "courses": courses,
    }
    return extract(mail_text(message), source, reference)


def extract_mails(
    messages: list[dict],
    reference: date | None = None,
    source_id: str = "src_mail",
    mail_base_url: str | None = None,
    courses: list[dict] | None = None,
) -> dict:
    """extract_mail() for a whole mailbox that never fails the sync because of PERUN.

    Returns {"items": [Item], "errors": [{"id", "error"}]}: a mail whose extraction failed
    (PERUN down for every model) is reported in errors and skipped; the others still count.
    AIConfigError (no key) is raised – that is a setup problem, not a per-mail error.
    """
    items: list[Item] = []
    errors: list[dict] = []
    for message in messages:
        try:
            items += extract_mail(message, reference, source_id, mail_base_url, courses)
        except AIUnavailable as exc:
            errors.append({"id": message.get("id"), "error": str(exc)})
    return {"items": items, "errors": errors}
