"""Request/response models, 1:1 with CONTRACT.md v2. Unknown text fields are "" (never null)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

SourceType = Literal["course_page", "moodle", "mais", "mail", "timetable"]
TaskKind = Literal["assignment", "test", "exam", "exam_registration", "project", "other"]
TaskStatus = Literal["proposed", "confirmed", "dismissed", "done"]
Flag = Literal["new", "changed", "conflict", "uncertain"]
ChangeKind = Literal["created", "deadline_changed", "updated", "removed", "conflict"]

HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


def _require_offset(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("must be an ISO 8601 datetime") from exc
    if dt.tzinfo is None:
        raise ValueError("must include a UTC offset, e.g. 2026-12-03T23:59:00+01:00")
    return value


class Source(BaseModel):
    id: str
    type: SourceType
    name: str
    real: bool
    url: str
    status: Literal["ok", "error", "stale"]
    last_synced_at: str | None
    error: str | None


class SourceList(BaseModel):
    sources: list[Source]


class SourceCreate(BaseModel):
    type: SourceType
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(pattern=r"^https?://", max_length=500)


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
        return _require_offset(v)


class ResolveConflict(BaseModel):
    source_id: str


class Change(BaseModel):
    id: str
    task_id: str
    course_code: str
    kind: ChangeKind
    field: str
    old_value: str | None
    new_value: str | None
    source_id: str
    detected_at: str
    seen: bool


class ChangeList(BaseModel):
    changes: list[Change]


class SeenRequest(BaseModel):
    ids: list[str]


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


class ReminderRule(BaseModel):
    kind: TaskKind
    offsets_hours: list[int] = Field(max_length=10)
    at_time: str = Field(pattern=HHMM)
    day_of_at_time: str | None = Field(default=None, pattern=HHMM)

    @field_validator("offsets_hours")
    @classmethod
    def _non_negative(cls, v: list[int]) -> list[int]:
        if any(h < 0 or h > 24 * 60 for h in v):
            raise ValueError("offsets must be between 0 and 1440 hours")
        return v


class CourseOverride(BaseModel):
    course_code: str
    kind: TaskKind
    offsets_hours: list[int] = Field(max_length=10)


class WeeklyDigest(BaseModel):
    enabled: bool
    weekday: int = Field(ge=0, le=6)
    time: str = Field(pattern=HHMM)


class QuietHours(BaseModel):
    from_: str = Field(alias="from", pattern=HHMM)
    to: str = Field(pattern=HHMM)

    model_config = {"populate_by_name": True}


class Channels(BaseModel):
    discord: bool
    web_push: bool


class ReminderSettings(BaseModel):
    rules: list[ReminderRule]
    course_overrides: list[CourseOverride]
    instant: list[Literal["deadline_changed", "created", "conflict", "exam_registration"]]
    weekly_digest: WeeklyDigest
    quiet_hours: QuietHours
    channels: Channels


class SyncRequest(BaseModel):
    source_ids: list[str] = Field(default_factory=list)


class SyncSourceResult(BaseModel):
    source_id: str
    status: Literal["ok", "error"]
    items: int
    error: str | None


class SyncResult(BaseModel):
    started_at: str
    duration_ms: int
    sources: list[SyncSourceResult]
    tasks_total: int
    new: int
    changed: int
    conflicts: int
    uncertain: int


class NotifyTest(BaseModel):
    channel: Literal["discord"]


class NotifyResult(BaseModel):
    sent: bool


class ReceiptItem(BaseModel):
    label: str
    value: float
    unit: str
    kind: Literal["measured", "estimated", "simulated"]


class Receipt(BaseModel):
    items: list[ReceiptItem]
