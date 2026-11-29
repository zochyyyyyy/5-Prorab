from typing import Literal

from pydantic import BaseModel


class ExamTerm(BaseModel):
    id: str
    date: str
    room: str
    capacity: int
    registered: int
    registration_open: bool
    registration_closes: str
    is_registered: bool


class Course(BaseModel):
    code: str
    name: str
    credits: int | None
    url: str
    points_current: float | None
    points_max_so_far: float | None
    points_needed: float | None
    points_max: float | None
    pass_rules_text: str
    pass_status: Literal["on_track", "at_risk", "failed", "passed", "unknown"]
    points_still_needed: float | None
    open_tasks: int
    next_deadline: str | None
    exam_terms: list[ExamTerm]


class CourseList(BaseModel):
    courses: list[Course]
