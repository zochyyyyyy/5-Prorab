from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.api.schemas.common import Flag, SourceType, TaskKind, TaskStatus, require_offset


class Evidence(BaseModel):
    source_id: str
    source_type: SourceType
    url: str
    title: str
    quote: str
    quote_verified: bool
    fetched_at: str


class ConflictValue(BaseModel):
    value: str
    source_id: str


class Conflict(BaseModel):
    field: str
    values: list[ConflictValue]


class Task(BaseModel):
    id: str
    course_code: str
    course_name: str
    kind: TaskKind
    title: str
    description: str
    deadline: str | None
    deadline_raw: str
    deadline_resolved_by: Literal["explicit", "timetable", "user", "none"]
    deliverable: str
    submit_where: str
    points_max: float | None
    status: TaskStatus
    submission_status: Literal["submitted", "not_submitted", "unknown"]
    confidence: float = Field(ge=0, le=1)
    flags: list[Flag]
    conflict: Conflict | None
    evidence: list[Evidence]
    reminders: list[str]
    updated_at: str


class TaskList(BaseModel):
    tasks: list[Task]


class TaskPatch(BaseModel):
    """Any subset of the fields. `deadline: null` removes the user's own deadline again."""

    status: TaskStatus | None = None
    deadline: str | None = None
    title: str | None = Field(default=None, min_length=1, max_length=300)
    submit_where: str | None = Field(default=None, max_length=300)

    @field_validator("deadline")
    @classmethod
    def _deadline_has_offset(cls, v: str | None) -> str | None:
        return require_offset(v)


class ResolveConflict(BaseModel):
    source_id: str
