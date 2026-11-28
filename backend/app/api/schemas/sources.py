from typing import Literal

from pydantic import BaseModel, Field

from app.api.schemas.common import SourceType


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
