"""Moodle Web Services REST simulation (`/moodle/webservice/rest/server.php`).

Response shapes follow real Moodle (4.x) so the backend can later point at a real instance.
Errors are HTTP 200 with a Moodle exception object, exactly like Moodle does.
"""

from __future__ import annotations

import html
import os
import re
from collections.abc import Callable
from datetime import datetime, time, timedelta
from typing import Any
from urllib.parse import parse_qsl

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from .clock import TZ
from .fmt import datetime_sk, num_sk, unix
from .pages import page
from .state import SimState

router = APIRouter(prefix="/moodle", tags=["moodle"])

MOODLE_VERSION = "2024042200"
MOODLE_RELEASE = "4.4 (Build: 20240422) – SIMULATION"
DEFAULT_TOKEN = "demo-moodle-token"

Handler = Callable[[SimState, dict[str, Any], str], Any]
FUNCTIONS: dict[str, Handler] = {}


class MoodleError(Exception):
    def __init__(
        self,
        errorcode: str,
        message: str,
        exception: str = "moodle_exception",
        debuginfo: str | None = None,
    ) -> None:
        super().__init__(message)
        self.payload: dict[str, Any] = {
            "exception": exception,
            "errorcode": errorcode,
            "message": message,
        }
        if debuginfo:
            self.payload["debuginfo"] = debuginfo


def invalid_parameter(debuginfo: str) -> MoodleError:
    return MoodleError(
        "invalidparameter",
        "Invalid parameter value detected",
        exception="invalid_parameter_exception",
        debuginfo=debuginfo,
    )


def missing_record(table: str) -> MoodleError:
    return MoodleError(
        "invalidrecord",
        f"Can't find data record in database table {table}.",
        exception="dml_missing_record_exception",
    )


def wsfunction(name: str) -> Callable[[Handler], Handler]:
    def register(fn: Handler) -> Handler:
        FUNCTIONS[name] = fn
        return fn

    return register


# ---------------------------------------------------------------- params
_KEY = re.compile(r"^([^\[\]]+)((?:\[[^\[\]]*\])*)$")
_INDEX = re.compile(r"\[([^\[\]]*)\]")


def parse_params(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """Decode PHP-style params: courseids[0]=1&courseids[1]=2 -> {"courseids": ["1", "2"]}."""
    root: dict[str, Any] = {}
    for key, value in pairs:
        match = _KEY.match(key)
        if not match:
            root[key] = value
            continue
        parts = [match.group(1), *_INDEX.findall(match.group(2))]
        node = root
        for i, part in enumerate(parts):
            if part == "":
                part = str(len(node))
            if i == len(parts) - 1:
                node[part] = value
            else:
                if not isinstance(node.get(part), dict):
                    node[part] = {}
                node = node[part]
    return _listify(root)


def _listify(node: Any) -> Any:
    if isinstance(node, dict):
        converted = {k: _listify(v) for k, v in node.items()}
        if converted and all(k.isdigit() for k in converted):
            return [converted[k] for k in sorted(converted, key=int)]
        return converted
    return node


def _int(params: dict[str, Any], key: str, default: int | None = None, required: bool = False):
    value = params.get(key)
    if value is None or value == "":
        if required:
            raise invalid_parameter(f"Missing required key in single structure: {key}")
        return default
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise invalid_parameter(f"{key} => Invalid parameter value detected") from exc


def _int_list(params: dict[str, Any], key: str) -> list[int]:
    value = params.get(key, [])
    if isinstance(value, (str, int)):
        value = [value]
    if isinstance(value, dict):
        value = list(value.values())
    try:
        return [int(v) for v in value if v != ""]
    except (TypeError, ValueError) as exc:
        raise invalid_parameter(f"{key} => Invalid parameter value detected") from exc


# ------------------------------------------------------------- shapes
def _html(text: str) -> str:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    return "".join(f"<p>{html.escape(p)}</p>" for p in paragraphs)


def _view_url(site: str, cmid: int) -> str:
    return f"{site}/mod/assign/view.php?id={cmid}"


def _course_summary(state: SimState, course: dict[str, Any], site: str) -> dict[str, Any]:
    sem = state.semester
    start = datetime.combine(sem.teaching_start, time(0, 0), tzinfo=TZ)
    end = datetime.combine(sem.exam_end, time(23, 59), tzinfo=TZ)
    return {
        "id": course["moodle_course_id"],
        "fullname": course["name"],
        "shortname": course["code"],
        "idnumber": f"{course['code']}-{sem.academic_year}",
        "summary": _html(course["pass_rules"]),
        "summaryformat": 1,
        "startdate": unix(start),
        "enddate": unix(end),
        "visible": True,
        "showactivitydates": True,
        "showcompletionconditions": True,
        "fullnamedisplay": course["name"],
        "viewurl": f"{site}/course/view.php?id={course['moodle_course_id']}",
        "courseimage": "",
        "progress": None,
        "hasprogress": False,
        "isfavourite": False,
        "hidden": False,
        "showshortname": False,
        "coursecategory": "Informatika (SIMULATION)",
    }


def _assignment(a: dict[str, Any], course: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": a["id"],
        "cmid": a["cmid"],
        "course": course["moodle_course_id"],
        "name": a["name"],
        "nosubmissions": 0,
        "submissiondrafts": 0,
        "sendnotifications": 0,
        "sendlatenotifications": 0,
        "sendstudentnotifications": 1,
        "duedate": unix(a["due"]),
        "allowsubmissionsfromdate": unix(a["open_from"]),
        "grade": a["max_points"],
        "timemodified": unix(a["timemodified"]),
        "completionsubmit": 1,
        "cutoffdate": unix(a["cutoff"]),
        "gradingduedate": unix(a["due"] + timedelta(days=7)),
        "teamsubmission": 0,
        "requireallteammemberssubmit": 0,
        "teamsubmissiongroupingid": 0,
        "blindmarking": 0,
        "hidegrader": 0,
        "revealidentities": 0,
        "attemptreopenmethod": "none",
        "maxattempts": -1,
        "markingworkflow": 0,
        "markingallocation": 0,
        "requiresubmissionstatement": 0,
        "preventsubmissionnotingroup": 0,
        "configs": [],
        "intro": _html(a["intro"]),
        "introformat": 1,
        "introfiles": [],
        "introattachments": [],
        "timelimit": 0,
        "submissionattachments": 0,
    }


# ---------------------------------------------------------- functions
@wsfunction("core_webservice_get_site_info")
def get_site_info(state: SimState, params: dict[str, Any], site: str) -> dict[str, Any]:
    s = state.student
    return {
        "sitename": "TUKE Moodle SIMULATION",
        "username": s["username"],
        "firstname": s["first_name"],
        "lastname": s["last_name"],
        "fullname": state.student_name,
        "lang": "sk",
        "userid": s["moodle_userid"],
        "siteurl": site,
        "userpictureurl": f"{site}/theme/image.php/boost/core/1/u/f1",
        "functions": [{"name": name, "version": MOODLE_VERSION} for name in FUNCTIONS],
        "downloadfiles": 1,
        "uploadfiles": 1,
        "release": MOODLE_RELEASE,
        "version": MOODLE_VERSION,
        "mobilecssurl": "",
        "advancedfeatures": [],
        "usercanmanageownfiles": True,
        "userquota": 0,
        "usermaxuploadfilesize": 0,
        "userhomepage": 1,
        "siteid": 1,
        "sitecalendartype": "gregorian",
        "usercalendartype": "gregorian",
        "userissiteadmin": False,
        "theme": "boost",
    }


@wsfunction("core_enrol_get_users_courses")
def get_users_courses(state: SimState, params: dict[str, Any], site: str) -> list[dict]:
    userid = _int(params, "userid", required=True)
    if userid != state.student["moodle_userid"]:
        return []
    out = []
    for course in state.courses.values():
        summary = _course_summary(state, course, site)
        out.append(
            {
                "id": course["moodle_course_id"],
                "shortname": course["code"],
                "fullname": course["name"],
                "displayname": course["name"],
                "enrolledusercount": 84,
                "idnumber": summary["idnumber"],
                "visible": 1,
                "summary": summary["summary"],
                "summaryformat": 1,
                "format": "topics",
                "showgrades": True,
                "lang": "",
                "enablecompletion": True,
                "completionhascriteria": False,
                "completionusertracked": True,
                "category": 7,
                "progress": None,
                "completed": False,
                "startdate": summary["startdate"],
                "enddate": summary["enddate"],
                "marker": 0,
                "lastaccess": unix(state.now() - timedelta(hours=26)),
                "isfavourite": False,
                "hidden": False,
                "overviewfiles": [],
                "showactivitydates": True,
                "showcompletionconditions": True,
                "timemodified": unix(state.loaded_at),
            }
        )
    return out


@wsfunction("mod_assign_get_assignments")
def get_assignments(state: SimState, params: dict[str, Any], site: str) -> dict[str, Any]:
    requested = _int_list(params, "courseids")
    if requested:
        ids = requested
    else:
        ids = [c["moodle_course_id"] for c in state.courses.values()]
    courses, warnings = [], []
    for cid in ids:
        course = state.course_by_moodle_id(cid)
        if course is None:
            warnings.append(
                {
                    "item": "course",
                    "itemid": cid,
                    "warningcode": "1",
                    "message": "No access rights in module context",
                }
            )
            continue
        courses.append(
            {
                "id": course["moodle_course_id"],
                "fullname": course["name"],
                "shortname": course["code"],
                "timemodified": unix(state.loaded_at),
                "assignments": [
                    _assignment(a, course) for a in state.course_assignments(course["code"])
                ],
            }
        )
    return {"courses": courses, "warnings": warnings}


@wsfunction("mod_assign_get_submission_status")
def get_submission_status(state: SimState, params: dict[str, Any], site: str) -> dict[str, Any]:
    aid = _int(params, "assignid", required=True)
    a = state.assignments.get(aid)
    if a is None or not a["published"]:
        raise missing_record("assign")
    userid = state.student["moodle_userid"]
    now = state.now()
    graded = a["grade"] is not None
    can_edit = not graded and (a["cutoff"] is None or now <= a["cutoff"])
    touched = a["submitted_at"] or a["open_from"]
    submission = {
        "id": a["id"] * 10 + 1,
        "userid": userid,
        "attemptnumber": 0,
        "timecreated": unix(a["open_from"]),
        "timemodified": unix(touched),
        "timestarted": None,
        "status": a["status"],
        "groupid": 0,
        "assignment": a["id"],
        "latest": 1,
        "plugins": [
            {
                "type": "file",
                "name": "Odovzdanie súborov",
                "fileareas": [{"area": "submission_files", "files": []}],
            }
        ],
    }
    result: dict[str, Any] = {
        "lastattempt": {
            "submission": submission,
            "submissiongroupmemberswhoneedtosubmit": [],
            "submissionsenabled": True,
            "locked": False,
            "graded": graded,
            "canedit": can_edit,
            "caneditowner": can_edit,
            "cansubmit": can_edit and a["status"] != "submitted",
            "extensionduedate": None,
            "timelimit": 0,
            "blindmarking": False,
            "gradingstatus": "graded" if graded else "notgraded",
            "usergroups": [],
        },
        "warnings": [],
    }
    if graded:
        plugins = []
        if a["feedback"]:
            plugins.append(
                {
                    "type": "comments",
                    "name": "Spätná väzba – komentáre",
                    "editorfields": [
                        {
                            "name": "comments",
                            "description": "Spätná väzba – komentáre",
                            "text": _html(a["feedback"]),
                            "format": 1,
                        }
                    ],
                }
            )
        result["feedback"] = {
            "grade": {
                "id": a["id"] * 10 + 2,
                "assignment": a["id"],
                "userid": userid,
                "attemptnumber": 0,
                "timecreated": unix(a["graded_at"]),
                "timemodified": unix(a["graded_at"]),
                "grader": 2,
                "grade": f"{float(a['grade']):.5f}",
            },
            "gradefordisplay": f"{num_sk(a['grade'])} / {num_sk(a['max_points'])}",
            "gradeddate": unix(a["graded_at"]),
            "plugins": plugins,
        }
    return result


@wsfunction("core_calendar_get_action_events_by_timesort")
def get_action_events(state: SimState, params: dict[str, Any], site: str) -> dict[str, Any]:
    timesortfrom = _int(params, "timesortfrom", default=0)
    timesortto = _int(params, "timesortto", default=None)
    aftereventid = _int(params, "aftereventid", default=0)
    limitnum = max(1, min(_int(params, "limitnum", default=20), 50))
    now = state.now()
    candidates = []
    for a in state.assignments.values():
        # Like Moodle's timeline: only actionable items (not yet submitted, not graded).
        if not a["published"] or a["status"] == "submitted" or a["grade"] is not None:
            continue
        ts = unix(a["due"])
        if ts < timesortfrom or (timesortto is not None and ts > timesortto):
            continue
        candidates.append(a)
    candidates.sort(key=lambda a: (a["due"], a["id"]))
    events = []
    passed = aftereventid == 0
    for a in candidates:
        eid = 50000 + a["id"]
        if not passed:
            passed = eid == aftereventid
            continue
        events.append(_calendar_event(state, a, site, now))
    events = events[:limitnum]
    return {
        "events": events,
        "firstid": events[0]["id"] if events else 0,
        "lastid": events[-1]["id"] if events else 0,
    }


def _calendar_event(state: SimState, a: dict[str, Any], site: str, now: datetime) -> dict:
    course = state.courses[a["course_code"]]
    url = _view_url(site, a["cmid"])
    midnight = datetime.combine(a["due"].astimezone(TZ).date(), time(0, 0), tzinfo=TZ)
    return {
        "id": 50000 + a["id"],
        "name": f"Termín odovzdania: {a['name']}",
        "description": _html(a["intro"]),
        "descriptionformat": 1,
        "location": "",
        "categoryid": None,
        "groupid": None,
        "userid": state.student["moodle_userid"],
        "repeatid": None,
        "eventcount": None,
        "component": "mod_assign",
        "modulename": "assign",
        "activityname": a["name"],
        "activitystr": "Termín odovzdania",
        "instance": a["id"],
        "eventtype": "due",
        "timestart": unix(a["due"]),
        "timeduration": 0,
        "timesort": unix(a["due"]),
        "timeusermidnight": unix(midnight),
        "visible": 1,
        "timemodified": unix(a["timemodified"]),
        "overdue": a["due"] < now,
        "icon": {"key": "monologo", "component": "assign", "alttext": "Zadanie"},
        "course": _course_summary(state, course, site),
        "subscription": {"displayeventsource": False},
        "canedit": False,
        "candelete": False,
        "deleteurl": "",
        "editurl": "",
        "viewurl": url,
        "formattedtime": datetime_sk(a["due"]),
        "formattedlocation": "",
        "isactionevent": True,
        "iscourseevent": False,
        "iscategoryevent": False,
        "groupname": None,
        "normalisedeventtype": "course",
        "normalisedeventtypetext": "Udalosť kurzu",
        "action": {
            "name": "Odovzdať zadanie",
            "url": url,
            "itemcount": 1,
            "actionable": True,
            "showitemcount": False,
        },
        "purpose": "assessment",
        "url": url,
    }


@wsfunction("gradereport_user_get_grade_items")
def get_grade_items(state: SimState, params: dict[str, Any], site: str) -> dict[str, Any]:
    courseid = _int(params, "courseid", required=True)
    course = state.course_by_moodle_id(courseid)
    if course is None:
        raise missing_record("course")
    student = state.student
    userid = _int(params, "userid", default=0)
    if userid not in (0, student["moodle_userid"]):
        return {"usergrades": [], "warnings": []}
    total_max = float(course["points_max"])
    items = []
    for a in state.course_assignments(course["code"]):
        items.append(
            _grade_item(
                item_id=70000 + a["id"],
                name=a["name"],
                itemtype="mod",
                module="assign",
                instance=a["id"],
                cmid=a["cmid"],
                raw=a["grade"],
                grademax=float(a["max_points"]),
                total_max=total_max,
                submitted=a["submitted_at"],
                graded=a["graded_at"],
            )
        )
    for extra in course["extra_grade_items"]:
        items.append(
            _grade_item(
                item_id=70000 + extra["id"],
                name=extra["name"],
                itemtype="manual",
                module=None,
                instance=None,
                cmid=None,
                raw=extra["graderaw"],
                grademax=float(extra["grademax"]),
                total_max=total_max,
                submitted=None,
                graded=extra["graded_at"],
            )
        )
    earned = state.course_points(course["code"])
    total = _grade_item(
        item_id=90000 + course["moodle_course_id"],
        name=None,
        itemtype="course",
        module=None,
        instance=course["moodle_course_id"],
        cmid=None,
        raw=earned,
        grademax=total_max,
        total_max=total_max,
        submitted=None,
        graded=None,
    )
    items.append(total)
    return {
        "usergrades": [
            {
                "courseid": course["moodle_course_id"],
                "courseidnumber": f"{course['code']}-{state.semester.academic_year}",
                "userid": student["moodle_userid"],
                "userfullname": state.student_name,
                "useridnumber": student["id"],
                "maxdepth": 2,
                "gradeitems": items,
            }
        ],
        "warnings": [],
    }


def _grade_item(
    *,
    item_id: int,
    name: str | None,
    itemtype: str,
    module: str | None,
    instance: int | None,
    cmid: int | None,
    raw: float | None,
    grademax: float,
    total_max: float,
    submitted: datetime | None,
    graded: datetime | None,
) -> dict[str, Any]:
    has = raw is not None
    weight = grademax / total_max if total_max else 0.0
    return {
        "id": item_id,
        "itemname": name,
        "itemtype": itemtype,
        "itemmodule": module,
        "iteminstance": instance,
        "itemnumber": 0,
        "idnumber": "",
        "categoryid": 1 if itemtype != "course" else None,
        "outcomeid": None,
        "scaleid": None,
        "locked": False,
        "cmid": cmid,
        "weightraw": round(weight, 5) if itemtype != "course" else None,
        "weightformatted": f"{num_sk(weight * 100)} %" if itemtype != "course" else "",
        "graderaw": float(raw) if has else None,
        "gradedatesubmitted": unix(submitted) if submitted else None,
        "gradedategraded": unix(graded) if graded else None,
        "gradehiddenbydate": False,
        "gradeneedsupdate": False,
        "gradeishidden": False,
        "gradeislocked": False,
        "gradeisoverridden": False,
        "gradeformatted": num_sk(raw) if has else "-",
        "grademin": 0,
        "grademax": grademax,
        "rangeformatted": f"0,00–{num_sk(grademax)}",
        "percentageformatted": f"{num_sk(raw / grademax * 100)} %" if has and grademax else "-",
        "feedback": "",
        "feedbackformat": 0,
    }


# ------------------------------------------------------------- routes
async def _collect_params(request: Request) -> dict[str, Any]:
    pairs = list(request.query_params.multi_items())
    if request.method == "POST":
        ctype = request.headers.get("content-type", "")
        if "multipart/form-data" in ctype:
            form = await request.form()
            pairs += [(k, v) for k, v in form.multi_items() if isinstance(v, str)]
        else:
            body = (await request.body()).decode("utf-8", errors="replace")
            pairs += parse_qsl(body, keep_blank_values=True)
    return parse_params(pairs)


@router.api_route("/webservice/rest/server.php", methods=["GET", "POST"])
async def rest_server(request: Request) -> JSONResponse:
    state: SimState = request.app.state.sim
    params = await _collect_params(request)
    expected = os.environ.get("SIM_MOODLE_TOKEN", DEFAULT_TOKEN)
    try:
        if params.get("wstoken") != expected:
            raise MoodleError("invalidtoken", "Invalid token - token not found")
        fn = FUNCTIONS.get(str(params.get("wsfunction", "")))
        if fn is None:
            raise missing_record("external_functions")
        site = str(request.base_url).rstrip("/") + "/moodle"
        with state.lock:
            result = fn(state, params, site)
    except MoodleError as exc:
        return JSONResponse(exc.payload)
    return JSONResponse(result)


@router.get("/", include_in_schema=False)
async def moodle_page() -> FileResponse:
    return page("moodle.html")


@router.get("/mod/assign/view.php", include_in_schema=False)
async def assign_view(id: int = 0) -> RedirectResponse:
    return RedirectResponse(f"/moodle/?cmid={id}")


@router.get("/course/view.php", include_in_schema=False)
async def course_view(id: int = 0) -> RedirectResponse:
    return RedirectResponse(f"/moodle/?course={id}")
