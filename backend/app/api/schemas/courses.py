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
    credits: int
    url: str
    points_current: float
    points_max_so_far: float
    points_needed: float
    points_max: float
    pass_rules_text: str
    pass_status: Literal["on_track", "at_risk", "failed", "passed", "unknown"]
    points_still_needed: float
    open_tasks: int
    next_deadline: str | None
    exam_terms: list[ExamTerm]


class CourseList(BaseModel):
    courses: list[Course]
