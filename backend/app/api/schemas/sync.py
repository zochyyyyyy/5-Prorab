from typing import Literal

from pydantic import BaseModel, Field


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
