from pydantic import BaseModel, Field, field_validator, model_validator

from app.api.schemas.common import require_offset
from app.api.schemas.sync import SyncResult


class ClockStatus(BaseModel):
    now: str
    real_now: str
    offset_seconds: int
    frozen: bool
    current_week: int | None  # calendar week of the semester (Mon-Sun); None outside it
    weeks: int


class ClockChange(ClockStatus):
    simulator: str
    sync: SyncResult | None


class ClockSet(BaseModel):
    """Either a teaching week (its Monday 08:00) or an exact moment."""

    week: int | None = Field(default=None, ge=1, le=20)
    now: str | None = None

    @field_validator("now")
    @classmethod
    def _now_has_offset(cls, v: str | None) -> str | None:
        return require_offset(v)

    @model_validator(mode="after")
    def _exactly_one(self) -> "ClockSet":
        if (self.week is None) == (self.now is None):
            raise ValueError("send either week or now")
        return self
