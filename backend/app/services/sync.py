"""Sync: what the sources say -> tasks, changes and source statuses. One sync at a time.

    crawled pages + portal documents (Moodle, mail, MAIS) -> AI extraction (only for free text
    that changed) -> deadlines resolved from the semester calendar and the timetable -> same
    obligation matched across sources -> merged -> compared with the stored task -> changes

A source that fails keeps its previous results, and tasks disappear only after their healthy
sources stopped mentioning them twice in a row.
"""

import hashlib
import logging
import sqlite3
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from app.core import clock
from app.core.config import Settings
from app.core.constants import EXTRACT_WORKERS, MISSING_SYNCS_BEFORE_REMOVAL
from app.domain.deadlines import LabSlot, resolve
from app.domain.diff import diff_task
from app.domain.matching import assign_identities
from app.domain.merge import Candidate, actionable, merge_group
from app.domain.semester import Semester
from app.notifications import after_sync as _notify
from app.scrapers.course_site.navigation import is_weekly_lab
from app.scrapers.portals import simulator as portals
from app.services import tasks as task_views
from app.storage.db import connect, loads, transaction
from app.storage.repositories import changes as changes_repo
from app.storage.repositories import documents as documents_repo
from app.storage.repositories import extractions as extractions_repo
from app.storage.repositories import kv
from app.storage.repositories import sources as sources_repo
from app.storage.repositories import syncs as syncs_repo
from app.storage.repositories import tasks as tasks_repo
from app.storage.repositories import user_tasks as user_tasks_repo

log = logging.getLogger(__name__)
PORTAL_COURSES_KEY = "portal_courses"
RULES_KEY = "course_rules:{}"  # credit rules read from a public course page

Extractor = Callable[[str, dict, date], list[dict]]


class SyncInProgress(RuntimeError):
    pass


class UnknownSource(KeyError):
    pass


_lock = threading.Lock()


def default_extractor(text: str, source: dict, reference: date) -> list[dict]:
    from app.ai.extract import extract

    return [item.to_dict() for item in extract(text, source, reference)]


def task_id_for(identity: str) -> str:
    return "tsk_" + hashlib.sha1(identity.encode("utf-8")).hexdigest()[:10]


def run_sync(
    settings: Settings, source_ids: list[str] | None = None, extractor: Extractor | None = None
) -> dict:
    if not _lock.acquire(blocking=False):
        raise SyncInProgress
    try:
        conn = connect(settings.database_path)
        try:
            return _run(conn, settings, source_ids or [], extractor or default_extractor)
        finally:
            conn.close()
    finally:
        _lock.release()


# ---------------------------------------------------------------- one source -> candidates


def _course_names(settings: Settings) -> dict[str, str]:
    courses = (settings.profile.get("courses") or []) + (
        settings.profile.get("extra_real_course_pages") or []
    )
    return {c["code"]: c.get("name") or c["code"] for c in courses if c.get("code")}


def _extract_changed(
    conn: sqlite3.Connection,
    source: sqlite3.Row,
    docs: list[sqlite3.Row],
    extractor: Extractor,
    names: dict[str, str],
) -> list[str]:
    """Run the extractor for pages whose text changed since their last extraction."""
    todo = []
    for doc in docs:
        prev = extractions_repo.get(conn, source["id"], doc["url"])
        if prev is None or prev["content_hash"] != doc["content_hash"]:
            todo.append(doc)
    if not todo:
        return []

    code = source["course_code"]
    known = [{"code": c, "name": n} for c, n in names.items()]

    def one(doc: sqlite3.Row) -> list[dict]:
        meta = {
            "id": source["id"],
            "type": source["type"],
            "url": doc["url"],
            "title": doc["title"],
            "fetched_at": doc["fetched_at"],
            "published_at": _written_at(source, doc),
            "course_code": code,
            "course_name": names.get(code or "", ""),
            "courses": known,
        }
        return extractor(doc["text"], meta, clock.parse(_written_at(source, doc)).date())

    errors = []
    with ThreadPoolExecutor(max_workers=EXTRACT_WORKERS) as pool:
        futures = [(doc, pool.submit(one, doc)) for doc in todo]
        for doc, future in futures:
            try:
                items = future.result()
            except Exception as exc:
                reason = _ai_error(exc)
                log.warning("extraction failed for %s: %s", doc["url"], reason)
                errors.append(reason)
                continue
            extractions_repo.save(conn, source["id"], doc["url"], doc["content_hash"], items)
    return errors


def _ai_error(exc: Exception) -> str:
    from app.ai.client import AIConfigError

    if isinstance(exc, AIConfigError):
        return f"ai_unavailable: {exc}"
    return f"extraction failed: {type(exc).__name__}"


def _published(doc: sqlite3.Row, week: int | None) -> bool:
    """Lab pages appear week by week: with the clock at week N, labs of later weeks are not out
    yet (this is what makes the time machine show the semester as it was). Other pages, and
    any page outside the teaching period, always count."""
    if week is None or doc["week"] is None or not is_weekly_lab(doc["section"], doc["url"]):
        return True
    return doc["week"] <= week


def _written_at(source: sqlite3.Row, doc: sqlite3.Row) -> str:
    """When the text was written: a mail's date, otherwise when the page was fetched."""
    if source["type"] == "mail" and doc["last_modified"]:
        return doc["last_modified"]
    return doc["fetched_at"]


def _refresh_portal(
    conn: sqlite3.Connection, settings: Settings, source: sqlite3.Row
) -> str | None:
    """Fresh documents from a portal; structured items are stored as their extraction, so only
    free text (mails) goes to the AI. On error the previous documents stay."""
    try:
        docs = portals.FETCHERS[source["type"]](settings)
    except portals.PortalError as exc:
        return str(exc)
    now = clock.iso(clock.now())
    with transaction(conn):
        for d in docs:
            digest = hashlib.sha1(d.text.encode("utf-8")).hexdigest()
            documents_repo.save(
                conn,
                source["id"],
                url=d.url,
                title=d.title,
                text=d.text,
                content_hash=digest,
                links=[],
                relevant=True,
                depth=0,
                etag=None,
                last_modified=d.published_at,
                fetched_at=now,
                checked_at=now,
            )
            if d.items is not None:
                extractions_repo.save(conn, source["id"], d.url, digest, d.items)
        documents_repo.forget_unvisited(conn, source["id"], {d.url for d in docs})
        sources_repo.set_status(conn, source["id"], "ok", None, now)
    if source["type"] == "mais":
        try:
            kv.put(conn, PORTAL_COURSES_KEY, portals.course_records(settings))
        except portals.PortalError as exc:
            log.warning("MAIS course records unavailable: %s", exc)
    return None


def _course_rules(conn: sqlite3.Connection, source: sqlite3.Row, docs: list[sqlite3.Row]) -> None:
    """Credit rules ("aspoň 21 zo 40") from the course page that states them; the AI reads them
    again only when that page changed, the regex is the fallback."""
    from app.ai.pass_rules import extract_pass_rules, regex_rules

    code = source["course_code"]
    page = next(
        (d for d in sorted(docs, key=lambda d: (d["depth"], d["url"])) if regex_rules(d["text"])),
        None,
    )
    if not code or page is None:
        return
    key = RULES_KEY.format(code)
    stored = kv.get(conn, key)
    if isinstance(stored, dict) and stored.get("hash") == page["content_hash"]:
        return
    rules = extract_pass_rules(page["text"], code)
    if rules is None or rules.points_needed is None:
        return
    kv.put(
        conn,
        key,
        {
            "hash": page["content_hash"],
            "url": page["url"],
            "points_needed": rules.points_needed,
            "points_max": rules.points_max,
            "pass_rules_text": rules.pass_rules_text or "",
        },
    )


def _labs(conn: sqlite3.Connection, settings: Settings) -> tuple[dict[str, LabSlot], str | None]:
    """Lab times: the timetable portal, then STUDENT_LABS on top; also the timetable's error."""
    labs: dict[str, LabSlot] = {}
    error = None
    if any(r["type"] == "timetable" for r in sources_repo.rows(conn)):
        try:
            labs = portals.timetable_labs(settings)
        except portals.PortalError as exc:
            log.warning("timetable unavailable: %s", exc)
            error = str(exc)
    return {**labs, **settings.labs}, error


def _reference_day(doc: sqlite3.Row, semester: Semester, source: sqlite3.Row) -> date:
    """The day a page speaks from: "do budúceho cvičenia" on the week-7 lab page means lab 8,
    whenever the page is read."""
    if doc["week"] and is_weekly_lab(doc["section"], doc["url"]):
        return semester.monday(doc["week"])
    return clock.parse(_written_at(source, doc)).date()


def _candidates(
    conn: sqlite3.Connection,
    source: sqlite3.Row,
    docs: list[sqlite3.Row],
    labs: dict[str, LabSlot],
    semester: Semester,
) -> tuple[list[Candidate], bool]:
    """Candidates from the stored extractions; also whether every page has a fresh one."""
    out, fresh = [], True
    for doc in docs:
        ext = extractions_repo.get(conn, source["id"], doc["url"])
        if ext is None:
            fresh = False
            continue
        fresh = fresh and ext["content_hash"] == doc["content_hash"]
        reference = _reference_day(doc, semester, source)
        for item in loads(ext["items"], []):
            course = source["course_code"] or item.get("course_code") or ""
            quotes = [e.get("quote") or "" for e in item.get("evidence") or []]
            explicit = None if item.get("deadline_relative") else item.get("deadline")
            resolution = resolve(
                explicit,
                [item.get("deadline_raw") or "", *quotes, item.get("description") or ""],
                semester,
                reference,
                labs.get(course),
            )
            cand = Candidate(source["id"], doc["url"], course, item, resolution, doc["title"])
            if source["type"] != "course_page" or actionable(cand):
                out.append(cand)
    return out, fresh


def _stored_candidates(
    conn: sqlite3.Connection,
    skip: set[str],
    week: int | None,
    labs: dict[str, LabSlot],
    semester: Semester,
) -> list[Candidate]:
    """What the sources outside a partial sync said last time, from their stored extractions.

    A task can be shared by several sources (Moodle, mail, course page). Re-merging it from
    only the synced ones would drop the others' evidence and conflicts until the next full sync.
    """
    out: list[Candidate] = []
    for source in sources_repo.rows(conn):
        if source["id"] in skip or source["type"] == "timetable":
            continue
        docs = [d for d in documents_repo.relevant(conn, source["id"]) if _published(d, week)]
        out += _candidates(conn, source, docs, labs, semester)[0]
    return out


# ---------------------------------------------------------------- candidates -> tasks


def _apply(
    conn: sqlite3.Connection,
    candidates: list[Candidate],
    synced: set[str],
    healthy: set[str],
    names: dict[str, str],
    now: str,
) -> list[dict]:
    rows = tasks_repo.rows(conn, include_removed=True)
    by_identity = {r["identity"]: r for r in rows}
    titles = {r["identity"]: loads(r["data"], {}).get("title", "") for r in rows}
    stored_deadlines = {r["identity"]: loads(r["data"], {}).get("deadline") for r in rows}
    identities = assign_identities(
        [
            {
                "course": c.course_code,
                "kind": c.item.get("kind") or "other",
                "title": c.item.get("title") or "",
                "context": c.context,
                "deadline": clock.iso(c.resolution.deadline) if c.resolution.deadline else None,
            }
            for c in candidates
        ],
        titles,
        stored_deadlines,
    )
    groups: dict[str, list[Candidate]] = defaultdict(list)
    for ident, cand in zip(identities, candidates, strict=True):
        groups[ident].append(cand)

    changes: list[dict] = []
    for ident, cands in groups.items():
        data = merge_group(cands, names.get(cands[0].course_code, ""))
        sources = sorted({c.source_id for c in cands})
        row = by_identity.get(ident)
        if row is None:
            task_id = task_id_for(ident)
            tasks_repo.insert(conn, task_id, ident, data, sources, now)
            changes += diff_task(task_id, None, data, sources[0], now)
            continue
        old = loads(row["data"], {})
        if row["removed_at"]:
            found = diff_task(row["id"], None, data, sources[0], now)
        else:
            found = diff_task(row["id"], old, data, sources[0], now)
        visible = bool(found) or old != data
        tasks_repo.update_from_sources(conn, row["id"], data, sources, now if visible else None)
        changes += found

    for row in rows:
        if row["removed_at"] or row["identity"] in groups:
            continue
        owners = set(loads(row["source_ids"], []))
        if not owners or not owners <= synced or not owners <= healthy:
            continue
        missing = row["missing_syncs"] + 1
        if missing >= MISSING_SYNCS_BEFORE_REMOVAL:
            tasks_repo.mark_missing(conn, row["id"], missing, now)
            data = loads(row["data"], {})
            changes.append(
                {
                    "task_id": row["id"],
                    "course_code": data.get("course_code") or "",
                    "kind": "removed",
                    "field": "",
                    "old_value": data.get("title"),
                    "new_value": None,
                    "source_id": sorted(owners)[0],
                    "detected_at": now,
                }
            )
        else:
            tasks_repo.mark_missing(conn, row["id"], missing, None)

    for change in changes:
        changes_repo.add(conn, change)
    # only the student confirms what goes on their plan: changed facts go back to review
    changed: dict[str, set[str]] = defaultdict(set)
    for change in changes:
        if change["kind"] in task_views.CHANGED_KINDS:
            changed[change["task_id"]].add(change["field"])
    user_tasks_repo.reopen_confirmed(conn, changed, now)
    return changes


def _run(
    conn: sqlite3.Connection, settings: Settings, source_ids: list[str], extractor: Extractor
) -> dict:
    started = clock.now()
    t0 = time.monotonic()
    known = {r["id"] for r in sources_repo.rows(conn)}
    unknown = [s for s in source_ids if s not in known]
    if unknown:
        raise UnknownSource(", ".join(unknown))

    semester = Semester.from_profile(settings.semester)
    week = semester.current_week(started)
    names = _course_names(settings)
    labs, labs_error = _labs(conn, settings)
    candidates: list[Candidate] = []
    results, synced, healthy = [], set(), set()
    for source in sources_repo.rows(conn, source_ids):
        synced.add(source["id"])
        if source["type"] == "timetable":
            status = "error" if labs_error else "ok"
            checked = None if labs_error else clock.iso(clock.now())
            sources_repo.set_status(conn, source["id"], status, labs_error, checked)
            results.append(
                {
                    "source_id": source["id"],
                    "status": status,
                    "items": len(labs),
                    "error": labs_error,
                }
            )
            continue
        portal_error = None
        if source["type"] in portals.PORTAL_TYPES:
            portal_error = _refresh_portal(conn, settings, source)
            if portal_error:
                sources_repo.set_status(conn, source["id"], "error", portal_error, None)
            source = sources_repo.rows(conn, [source["id"]])[0]
        docs = [d for d in documents_repo.relevant(conn, source["id"]) if _published(d, week)]
        errors = _extract_changed(conn, source, docs, extractor, names) if docs else []
        cands, fresh = _candidates(conn, source, docs, labs, semester)
        if source["type"] == "course_page" and docs:
            _course_rules(conn, source, docs)
        candidates += cands
        if portal_error:
            error = portal_error
        elif not docs:
            error = source["error"] or "no pages crawled yet"
        elif errors:
            error = "; ".join(dict.fromkeys(errors))
        else:
            error = None
        status = "error" if error and not cands else "ok"
        if docs and fresh and not errors and source["status"] == "ok":
            healthy.add(source["id"])
        if errors:
            sources_repo.set_status(
                conn, source["id"], "error" if not cands else "stale", error, None
            )
        results.append(
            {"source_id": source["id"], "status": status, "items": len(cands), "error": error}
        )
    if source_ids:
        candidates += _stored_candidates(conn, synced, week, labs, semester)

    now = clock.iso(clock.now())
    with transaction(conn):
        changes = _apply(conn, candidates, synced, healthy, names, now)

    tasks = task_views.list_tasks(conn)
    kinds = [c["kind"] for c in changes]
    result = {
        "started_at": clock.iso(started),
        "duration_ms": int((time.monotonic() - t0) * 1000),
        "sources": results,
        "tasks_total": len(tasks),
        "new": kinds.count("created"),
        "changed": kinds.count("deadline_changed") + kinds.count("updated"),
        "conflicts": sum("conflict" in t["flags"] for t in tasks),
        "uncertain": sum("uncertain" in t["flags"] for t in tasks),
    }
    syncs_repo.save(conn, result)
    _notify(settings, changes)
    log.info("sync: %s", {k: result[k] for k in ("tasks_total", "new", "changed", "conflicts")})
    return result
