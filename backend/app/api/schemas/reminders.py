from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.api.schemas.common import HHMM, TaskKind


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
