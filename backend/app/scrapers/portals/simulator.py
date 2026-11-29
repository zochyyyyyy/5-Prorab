"""Portal data -> documents for the sync.

Moodle assignments and MAIS exam terms are structured, so their items are built here (exact
dates, no AI). Mails are free text: they go to the AI extractor like course pages. The
timetable gives the lab times that turn "do budúceho cvičenia" into a date.
"""

import html
import re
from dataclasses import dataclass
from datetime import datetime, time

import httpx

from app.core import clock
from app.core.config import Settings
from app.domain.deadlines import LabSlot

TIMEOUT_S = 10
MOODLE_USER = 100001  # the simulated student whose portals a user connects
PORTAL_TYPES = ("moodle", "mail", "mais", "timetable")
SOURCES = {
    "moodle": ("src_moodle", "Moodle (SIMULATION)", "/moodle/"),
    "mail": ("src_mail", "School mail (SIMULATION)", "/mail/"),
    "mais": ("src_mais", "MAIS (SIMULATION)", "/mais/"),
    "timetable": ("src_timetable", "Timetable (SIMULATION)", "/timetable.ics"),
}


PORTAL_SOURCE_IDS = {sid for sid, _, _ in SOURCES.values()}


# one keep-alive connection: on Windows every new "localhost" connection first waits ~2 s on IPv6
_client = httpx.Client(timeout=TIMEOUT_S)


class PortalError(RuntimeError):
    pass


@dataclass
class PortalDoc:
    url: str
    title: str
    text: str
    items: list[dict] | None  # None: free text for the AI extractor
    published_at: str | None = None  # mail date: relative deadlines count from it


def _get(settings: Settings, path: str, **params: object) -> object:
    try:
        r = _client.get(settings.sim_base_url.rstrip("/") + path, params=params)
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise PortalError(f"simulator unreachable: {type(exc).__name__}") from exc


def _moodle(settings: Settings, function: str, **params: object) -> object:
    data = _get(
        settings,
        "/moodle/webservice/rest/server.php",
        wstoken=settings.sim_moodle_token,
        moodlewsrestformat="json",
        wsfunction=function,
        **params,
    )
    if isinstance(data, dict) and data.get("exception"):
        raise PortalError(f"moodle: {data.get('errorcode')}: {data.get('message')}")
    return data


def _plain(markup: str) -> str:
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", markup or "", flags=re.IGNORECASE)
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def _human(moment: datetime) -> str:
    return moment.strftime("%d.%m.%Y %H:%M")


def _evidence(settings: Settings, source: str, url: str, title: str, quote: str) -> dict:
    return {
        "source_id": SOURCES[source][0],
        "source_type": source,
        "url": url,
        "title": title,
        "quote": quote,
        "quote_verified": True,
        "fetched_at": clock.iso(clock.now()),
    }


def _item(**fields: object) -> dict:
    return {
        "deliverable": None,
        "description": None,
        "deadline_relative": False,
        "deadline_resolved_by": "explicit",
        "confidence": 0.95,
        "flags": [],
        "quote_match": "exact",
        **fields,
    }


def moodle_docs(settings: Settings) -> list[PortalDoc]:
    public = settings.sim_public_url.rstrip("/")
    data = _moodle(settings, "mod_assign_get_assignments")
    docs = []
    for course in data.get("courses", []) if isinstance(data, dict) else []:
        code = course.get("shortname") or ""
        for a in course.get("assignments", []):
            due = datetime.fromtimestamp(int(a["duedate"]), clock.TZ) if a.get("duedate") else None
            status = _moodle(settings, "mod_assign_get_submission_status", assignid=a["id"])
            submission = (status.get("lastattempt") or {}).get("submission") or {}
            submitted = submission.get("status") == "submitted"
            url = f"{public}/moodle/#assign-{a['id']}"
            due_line = f"Termín odovzdania: {_human(due)}" if due else "Termín odovzdania: neurčený"
            text = "\n".join(
                [a["name"], due_line, f"Max. body: {a.get('grade')}", _plain(a.get("intro", ""))]
            )
            item = _item(
                kind="assignment",
                title=a["name"],
                course_code=code,
                description=_plain(a.get("intro", ""))[:500] or None,
                deadline=clock.iso(due) if due else None,
                deadline_raw=due_line,
                deadline_resolved_by="explicit" if due else "none",
                submit_where="Moodle",
                points_max=float(a["grade"]) if a.get("grade") else None,
                submission_status="submitted" if submitted else "not_submitted",
                evidence=[_evidence(settings, "moodle", url, a["name"], due_line)],
            )
            docs.append(PortalDoc(url, f"{code}: {a['name']}", text, [item]))
    return docs


def mail_docs(settings: Settings) -> list[PortalDoc]:
    from app.ai.extract import mail_text

    public = settings.sim_public_url.rstrip("/")
    messages = _get(settings, "/mail/api/messages", limit=200)
    docs = []
    for m in messages if isinstance(messages, list) else []:
        url = f"{public}/mail/#{m['id']}"
        docs.append(PortalDoc(url, m.get("subject") or m["id"], mail_text(m), None, m.get("date")))
    return docs


def mais_docs(settings: Settings) -> list[PortalDoc]:
    """One "register for the exam" task per course: the deadline is the earliest registration
    close of its open terms, the terms are listed in the text."""
    public = settings.sim_public_url.rstrip("/")
    terms = _get(settings, "/mais/api/exam-terms")
    by_course: dict[str, list[dict]] = {}
    for term in terms if isinstance(terms, list) else []:
        by_course.setdefault(term["course_code"], []).append(term)
    docs = []
    for code, course_terms in sorted(by_course.items()):
        if any(t.get("is_registered") for t in course_terms):
            continue
        open_terms = sorted(
            (t for t in course_terms if t.get("registration_state") != "closed"),
            key=lambda t: t["registration_close"],
        )
        if not open_terms:
            continue
        lines = [
            f"Termín {_human(clock.parse(t['date']))}, {t.get('room', '')},"
            f" obsadené {t.get('registered')}/{t.get('capacity')},"
            f" prihlasovanie do {_human(clock.parse(t['registration_close']))}."
            for t in open_terms
        ]
        url = f"{public}/mais/#exams-{code}"
        item = _item(
            kind="exam_registration",
            title=f"Prihlásiť sa na skúšku {code}",
            course_code=code,
            description=" ".join(lines),
            deadline=clock.iso(clock.parse(open_terms[0]["registration_close"])),
            deadline_raw=lines[0],
            submit_where="MAIS",
            points_max=None,
            confidence=0.9,
            evidence=[_evidence(settings, "mais", url, f"Skúšky {code}", lines[0])],
        )
        docs.append(PortalDoc(url, f"{code}: skúšky", " ".join(lines), [item]))
    return docs


def timetable_labs(settings: Settings) -> dict[str, LabSlot]:
    """course code -> the student's lab (first one of the week)."""
    data = _get(settings, "/timetable.json")
    labs: dict[str, LabSlot] = {}
    for slot in data.get("slots", []) if isinstance(data, dict) else []:
        if slot.get("type") != "lab" or slot.get("course_code") in labs:
            continue
        hours, minutes = (int(x) for x in slot["start"].split(":"))
        labs[slot["course_code"]] = LabSlot(int(slot["weekday"]), time(hours, minutes))
    return labs


def timetable_docs(settings: Settings) -> list[PortalDoc]:
    return []  # the timetable adds no tasks, only lab times (timetable_labs)


def enrolled_courses(settings: Settings) -> list[str]:
    enrollments = _get(settings, "/mais/api/enrollments")
    return [e["course_code"] for e in enrollments if isinstance(enrollments, list)]


def course_records(settings: Settings) -> dict[str, dict]:
    """Per course: pass rules from MAIS, points from the Moodle gradebook, open exam terms."""
    enrollments = _get(settings, "/mais/api/enrollments")
    terms = _get(settings, "/mais/api/exam-terms")
    records: dict[str, dict] = {}
    for e in enrollments if isinstance(enrollments, list) else []:
        current = graded_max = 0.0
        if e.get("moodle_course_id"):
            report = _moodle(
                settings,
                "gradereport_user_get_grade_items",
                courseid=e["moodle_course_id"],
                userid=MOODLE_USER,
            )
            for user in report.get("usergrades", []) if isinstance(report, dict) else []:
                for g in user.get("gradeitems", []):
                    if g.get("itemtype") != "course" and g.get("graderaw") is not None:
                        current += float(g["graderaw"])
                        graded_max += float(g.get("grademax") or 0)
        records[e["course_code"]] = {
            "credits": int(e.get("credits") or 0),
            "points_current": current,
            "points_max_so_far": graded_max,
            "points_needed": float(e.get("points_needed") or 0),
            "points_max": float(e.get("points_max") or 0),
            "pass_rules_text": e.get("pass_rules") or "",
            "exam_terms": [
                {
                    "id": f"ext_{t['id']}",
                    "date": t["date"],
                    "room": t.get("room") or "",
                    "capacity": int(t.get("capacity") or 0),
                    "registered": int(t.get("registered") or 0),
                    "registration_open": t.get("registration_state") == "open",
                    "registration_closes": t["registration_close"],
                    "is_registered": bool(t.get("is_registered")),
                }
                for t in (terms if isinstance(terms, list) else [])
                if t.get("course_code") == e["course_code"]
            ],
        }
    return records


FETCHERS = {
    "moodle": moodle_docs,
    "mail": mail_docs,
    "mais": mais_docs,
    "timetable": timetable_docs,
}
