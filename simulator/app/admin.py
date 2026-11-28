"""Live-demo control panel: HTML at /admin/ and JSON API under /admin/api/."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from . import clock
from .clock import parse_iso
from .fmt import datetime_sk, dmy, iso, points_sk
from .pages import page
from .state import NotFound, SimState

router = APIRouter(prefix="/admin", tags=["admin"])

System = Literal["teams", "moodle", "mais", "teacher", "faculty", "other"]


class AssignmentPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    due_iso: str | None = Field(None, description="ISO datetime; naive = Europe/Bratislava")
    name: str | None = Field(None, min_length=1, max_length=200)
    status: Literal["new", "submitted"] | None = None
    grade: float | None = Field(None, description="Points; null clears the grade")


class ExamTermPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    registered: int | None = Field(None, ge=0)
    capacity: int | None = Field(None, ge=1)
    is_registered: bool | None = None


class MailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_name: str = Field(min_length=1, max_length=200)
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field("", max_length=20000)
    system: System = "teacher"
    from_email: str | None = Field(None, max_length=200)
    to: str | None = Field(None, max_length=200)


def _state(request: Request) -> SimState:
    return request.app.state.sim


@router.get("/", include_in_schema=False)
async def admin_page() -> FileResponse:
    return page("admin.html")


@router.get("/api/state")
async def get_state(request: Request) -> dict[str, Any]:
    state = _state(request)
    with state.lock:
        now = state.now()
        courses = []
        for c in state.courses.values():
            info = state.course_public(c)
            info["points_earned"] = state.course_points(c["code"])
            info["slots"] = c["slots"]
            courses.append(info)
        return {
            "simulation": True,
            "now": iso(now),
            "base_monday": state.base_monday.isoformat(),
            "semester": state.semester.to_dict(now.date(), state.base_monday),
            "student": {**state.student, "name": state.student_name},
            "courses": courses,
            "assignments": [
                state.assignment_admin(a)
                for a in sorted(state.assignments.values(), key=lambda a: (a["due"], a["id"]))
            ],
            "exam_terms": [
                state.exam_term_public(t)
                for t in sorted(state.exam_terms.values(), key=lambda t: (t["date"], t["id"]))
            ],
            "messages": [
                state.message_public(m, include_note=True) for m in state.sorted_messages()
            ],
            "events": list(reversed(state.events)),
            "scenarios": scenario_list(state),
        }


@router.get("/api/events")
async def get_events(
    request: Request, since_id: int = Query(0, ge=0, description="Only events with id > since_id")
) -> list[dict[str, Any]]:
    state = _state(request)
    with state.lock:
        return [e for e in state.events if e["id"] > since_id]


@router.patch("/api/assignments/{assignment_id}")
async def patch_assignment(
    request: Request, assignment_id: int, patch: AssignmentPatch
) -> dict[str, Any]:
    state = _state(request)
    due = None
    if patch.due_iso is not None:
        try:
            due = parse_iso(patch.due_iso)
        except ValueError as exc:
            raise HTTPException(422, f"Invalid due_iso {patch.due_iso!r}") from exc
    with state.lock:
        try:
            a, changes = state.update_assignment(
                assignment_id,
                due=due,
                name=patch.name,
                status=patch.status,
                grade=patch.grade,
                set_grade="grade" in patch.model_fields_set,
            )
        except NotFound as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if changes:
            course = state.courses[a["course_code"]]
            state.add_event(
                "assignment.updated",
                f"Moodle ({course['code']}): „{a['name']}“ – {'; '.join(changes)}",
                source="moodle",
                ref={"assignment_id": a["id"], "course_code": a["course_code"]},
            )
        return state.assignment_admin(a)


@router.patch("/api/exam-terms/{term_id}")
async def patch_exam_term(request: Request, term_id: int, patch: ExamTermPatch) -> dict[str, Any]:
    state = _state(request)
    with state.lock:
        try:
            t, changes = state.update_exam_term(
                term_id,
                registered=patch.registered,
                capacity=patch.capacity,
                is_registered=patch.is_registered,
            )
        except NotFound as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if changes:
            state.add_event(
                "exam_term.updated",
                f"MAIS: termín {t['course_code']} {dmy(t['date'])} – {'; '.join(changes)}",
                source="mais",
                ref={"exam_term_id": t["id"], "course_code": t["course_code"]},
            )
        return state.exam_term_public(t)


@router.post("/api/mail", status_code=201)
async def post_mail(request: Request, mail: MailIn) -> dict[str, Any]:
    state = _state(request)
    with state.lock:
        m = state.add_mail(
            from_name=mail.from_name,
            subject=mail.subject,
            body=mail.body,
            system=mail.system,
            from_email=mail.from_email,
            to=mail.to,
        )
        _mail_event(state, m)
        return state.message_public(m)


@router.get("/api/scenarios")
async def get_scenarios(request: Request) -> list[dict[str, Any]]:
    return scenario_list(_state(request))


@router.post("/api/scenarios/{name}")
async def run_scenario(request: Request, name: str) -> dict[str, Any]:
    state = _state(request)
    runner = SCENARIOS.get(name)
    if runner is None or name not in state.scenarios:
        raise HTTPException(404, f"Unknown scenario {name!r}; known: {', '.join(SCENARIOS)}")
    with state.lock:
        result = runner(state, state.scenarios[name])
        result["scenario"] = name
        if result["applied"]:
            state.add_event(
                "scenario.applied",
                f"Scenár „{state.scenarios[name].get('title', name)}“ spustený.",
                source="admin",
                ref={"scenario": name},
            )
        return result


@router.post("/api/reset")
async def reset(request: Request) -> dict[str, Any]:
    state = _state(request)
    state.reset()
    return {
        "status": "reset",
        "base_monday": state.base_monday.isoformat(),
        "events": state.events,
    }


# ------------------------------------------------------------ time machine
class ClockIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    now: str = Field(description="ISO datetime the simulated world should be at from now on")


def _clock_status(state: SimState) -> dict[str, Any]:
    return {
        "now": iso(state.now()),
        "offset_seconds": int(clock.offset().total_seconds()),
        "frozen": clock.frozen(),
        "base_monday": state.base_monday.isoformat(),
    }


@router.get("/api/clock")
async def get_clock(request: Request) -> dict[str, Any]:
    return _clock_status(_state(request))


@router.put("/api/clock")
async def set_clock(request: Request, body: ClockIn) -> dict[str, Any]:
    """Move the simulated world to another moment (time keeps running from there). The state is
    rebuilt from the seed, because every seed date is relative to the current week."""
    if clock.frozen():
        raise HTTPException(409, "SIM_NOW freezes the clock; unset it to time-travel")
    try:
        moment = parse_iso(body.now)
    except ValueError as exc:
        raise HTTPException(422, f"now: {exc}") from exc
    clock.travel_to(moment)
    state = _state(request)
    state.reset()
    return _clock_status(state)


@router.delete("/api/clock")
async def reset_clock(request: Request) -> dict[str, Any]:
    clock.travel_to(None)
    state = _state(request)
    state.reset()
    return _clock_status(state)


# ------------------------------------------------------------ scenarios
def scenario_list(state: SimState) -> list[dict[str, Any]]:
    return [
        {"name": name, "title": cfg.get("title", name), "description": cfg.get("description", "")}
        for name, cfg in state.scenarios.items()
        if name in SCENARIOS
    ]


def _mail_event(state: SimState, m: dict[str, Any]) -> None:
    state.add_event(
        "mail.received",
        f"Pošta ({m['system']}): nový e-mail „{m['subject']}“ od {m['from_name']}",
        source="mail",
        ref={"message_id": m["id"]},
    )


def _send_template(state: SimState, tpl: dict[str, Any] | None, extra: dict[str, str]) -> dict:
    if not tpl:
        return {}
    m = state.add_mail(
        from_name=state.render(tpl["from_name"], extra),
        from_email=state.render(tpl.get("from_email", ""), extra) or None,
        subject=state.render(tpl["subject"], extra),
        body=state.render(tpl["body"], extra),
        system=tpl.get("system", "teacher"),
    )
    _mail_event(state, m)
    return state.message_public(m)


def _move_deadline(state: SimState, cfg: dict[str, Any]) -> dict[str, Any]:
    a = state.get_assignment(cfg["assignment_id"])
    if a.get("scenario_moved"):
        # A double click in the live demo must not move the deadline twice.
        return {
            "applied": False,
            "message": f"Termín „{a['name']}“ už bol posunutý (použi Reset).",
            "assignment": state.assignment_admin(a),
        }
    days = int(cfg.get("days", 2))
    old_due = a["due"]
    a, changes = state.update_assignment(a["id"], due=old_due + timedelta(days=days))
    a["scenario_moved"] = True
    course = state.courses[a["course_code"]]
    state.add_event(
        "assignment.updated",
        f"Moodle ({course['code']}): učiteľ posunul termín „{a['name']}“ o {days} dni – "
        f"{'; '.join(changes)}",
        source="moodle",
        ref={"assignment_id": a["id"], "course_code": a["course_code"]},
    )
    mail = _send_template(
        state, cfg.get("mail"), {"old_due": datetime_sk(old_due), "days": str(days)}
    )
    return {
        "applied": True,
        "message": f"Termín „{a['name']}“ posunutý na {datetime_sk(a['due'])}.",
        "assignment": state.assignment_admin(a),
        "mail": mail or None,
    }


def _new_assignment(state: SimState, cfg: dict[str, Any]) -> dict[str, Any]:
    a = state.get_assignment(cfg["assignment_id"])
    if a["published"]:
        return {
            "applied": False,
            "message": f"Zadanie „{a['name']}“ je už v Moodle zverejnené (použi Reset).",
            "assignment": state.assignment_admin(a),
        }
    a["published"] = True
    a["timemodified"] = state.now()
    course = state.courses[a["course_code"]]
    state.add_event(
        "assignment.created",
        f"Moodle ({course['code']}): nové zadanie „{a['name']}“, termín {datetime_sk(a['due'])}",
        source="moodle",
        ref={"assignment_id": a["id"], "course_code": a["course_code"]},
    )
    mail = _send_template(state, cfg.get("mail"), {})
    return {
        "applied": True,
        "message": f"Zadanie „{a['name']}“ zverejnené v Moodle.",
        "assignment": state.assignment_admin(a),
        "mail": mail or None,
    }


def _exam_filling_up(state: SimState, cfg: dict[str, Any]) -> dict[str, Any]:
    t = state.get_exam_term(cfg["exam_term_id"])
    target = max(t["capacity"] - 1, 0)
    if t["registered"] >= target:
        return {
            "applied": False,
            "message": f"Termín je už obsadený na {t['registered']}/{t['capacity']} (použi Reset).",
            "exam_term": state.exam_term_public(t),
        }
    t, changes = state.update_exam_term(t["id"], registered=target)
    state.add_event(
        "exam_term.updated",
        f"MAIS: termín {t['course_code']} {dmy(t['date'])} sa zapĺňa – {'; '.join(changes)}, "
        f"ostáva {t['capacity'] - t['registered']} voľné miesto",
        source="mais",
        ref={"exam_term_id": t["id"], "course_code": t["course_code"]},
    )
    return {
        "applied": True,
        "message": f"Termín {t['course_code']} {dmy(t['date'])}: "
        f"{t['registered']}/{t['capacity']}.",
        "exam_term": state.exam_term_public(t),
    }


def _grade_published(state: SimState, cfg: dict[str, Any]) -> dict[str, Any]:
    a = state.get_assignment(cfg["assignment_id"])
    if a["grade"] is not None:
        return {
            "applied": False,
            "message": f"Zadanie „{a['name']}“ je už ohodnotené (použi Reset).",
            "assignment": state.assignment_admin(a),
        }
    feedback = cfg.get("feedback", "")
    a, _ = state.update_assignment(
        a["id"],
        status="submitted" if a["status"] != "submitted" else None,
        grade=float(cfg["grade"]),
        set_grade=True,
        feedback=feedback,
    )
    course = state.courses[a["course_code"]]
    state.add_event(
        "assignment.graded",
        f"Moodle ({course['code']}): ohodnotené „{a['name']}“ – "
        f"{points_sk(a['grade'])}/{points_sk(a['max_points'])} b.",
        source="moodle",
        ref={"assignment_id": a["id"], "course_code": a["course_code"]},
    )
    mail = _send_template(state, cfg.get("mail"), {"feedback": feedback})
    return {
        "applied": True,
        "message": f"Hodnotenie „{a['name']}“: {points_sk(a['grade'])} b. zverejnené.",
        "assignment": state.assignment_admin(a),
        "mail": mail or None,
    }


SCENARIOS = {
    "move-deadline": _move_deadline,
    "new-assignment": _new_assignment,
    "exam-filling-up": _exam_filling_up,
    "grade-published": _grade_published,
}
