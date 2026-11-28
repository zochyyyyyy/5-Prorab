"""MAIS (study information system) simulation: JSON API + HTML page at /mais/."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from .fmt import dmy, points_sk
from .pages import page
from .state import NotFound, SimState

router = APIRouter(prefix="/mais", tags=["mais"])

GRADE_VALUES = {"A": 1.0, "B": 1.5, "C": 2.0, "D": 2.5, "E": 3.0, "FX": 4.0}


def _state(request: Request) -> SimState:
    return request.app.state.sim


@router.get("/", include_in_schema=False)
async def mais_page() -> FileResponse:
    return page("mais.html")


@router.get("/api/student")
async def student(request: Request) -> dict[str, Any]:
    state = _state(request)
    s = state.student
    return {
        "id": s["id"],
        "first_name": s["first_name"],
        "last_name": s["last_name"],
        "name": state.student_name,
        "email": s["email"],
        "university": s["university"],
        "faculty": s["faculty"],
        "faculty_short": s["faculty_short"],
        "department": s["department"],
        "study_program": s["study_program"],
        "degree": s["degree"],
        "study_form": s["study_form"],
        "year": s["year"],
        "academic_year": state.semester.academic_year,
        "semester": state.semester.name,
        "simulation": True,
    }


@router.get("/api/enrollments")
async def enrollments(request: Request) -> list[dict[str, Any]]:
    state = _state(request)
    return [
        {
            "course_code": c["code"],
            "course_name": c["name"],
            "credits": c["credits"],
            "type": "povinný",
            "semester": "ZS",
            "academic_year": state.semester.academic_year,
            "teacher": c["teacher"],
            "teacher_email": c["teacher_email"],
            "completion": c["completion"],
            "pass_rules": c["pass_rules"],
            "points_needed": c["points_needed"],
            "points_max": c["points_max"],
            "moodle_course_id": c["moodle_course_id"],
            "public_page": c["public_page"],
        }
        for c in state.courses.values()
    ]


@router.get("/api/exam-terms")
async def exam_terms(request: Request, course: str | None = None) -> list[dict[str, Any]]:
    state = _state(request)
    with state.lock:
        terms = sorted(state.exam_terms.values(), key=lambda t: (t["date"], t["id"]))
        return [
            state.exam_term_public(t)
            for t in terms
            if course is None or t["course_code"].lower() == course.lower()
        ]


@router.get("/api/exam-terms/{term_id}")
async def exam_term(request: Request, term_id: int) -> dict[str, Any]:
    state = _state(request)
    try:
        return state.exam_term_public(state.get_exam_term(term_id))
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/api/exam-terms/{term_id}/register")
async def register(request: Request, term_id: int) -> dict[str, Any]:
    return _set_registration(_state(request), term_id, True)


@router.post("/api/exam-terms/{term_id}/unregister")
async def unregister(request: Request, term_id: int) -> dict[str, Any]:
    return _set_registration(_state(request), term_id, False)


def _set_registration(state: SimState, term_id: int, register: bool) -> dict[str, Any]:
    with state.lock:
        try:
            term = state.get_exam_term(term_id)
        except NotFound as exc:
            raise HTTPException(404, str(exc)) from exc
        if term["is_registered"] == register:
            return state.exam_term_public(term)
        reg_state = state.registration_state(term)
        if reg_state != "open":
            raise HTTPException(409, f"Prihlasovanie na termín nie je otvorené ({reg_state}).")
        if register and term["registered"] >= term["capacity"]:
            raise HTTPException(409, "Termín je plne obsadený.")
        registered = term["registered"] + (1 if register else -1)
        term, _ = state.update_exam_term(
            term_id, registered=max(registered, 0), is_registered=register
        )
        course = state.courses[term["course_code"]]
        verb = "prihlásila na" if register else "odhlásila z"
        state.add_event(
            "exam_term.registration",
            f"MAIS: študentka sa {verb} termín {course['code']} "
            f"({dmy(term['date'])}) – {term['registered']}/{term['capacity']}",
            source="mais",
            ref={"exam_term_id": term_id},
        )
        return state.exam_term_public(term)


@router.get("/api/grades")
async def grades(request: Request) -> dict[str, Any]:
    state = _state(request)
    current = [
        {
            "course_code": c["code"],
            "course_name": c["name"],
            "credits": c["credits"],
            "completion": c["completion"],
            "credit_status": None,
            "grade": None,
            "note": "Hodnotenie zatiaľ nebolo zapísané (priebežné body sú v Moodle).",
        }
        for c in state.courses.values()
    ]
    graded = [h for h in state.grade_history if h["grade"] in GRADE_VALUES]
    passed = [h for h in graded if h["grade"] != "FX"]
    weight = sum(h["credits"] for h in graded)
    average = (
        round(sum(GRADE_VALUES[h["grade"]] * h["credits"] for h in graded) / weight, 2)
        if weight
        else None
    )
    return {
        "current": current,
        "history": state.grade_history,
        "weighted_average": average,
        "weighted_average_text": points_sk(average) if average is not None else None,
        "credits_earned": sum(h["credits"] for h in passed),
    }
