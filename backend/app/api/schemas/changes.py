from pydantic import BaseModel

from app.api.schemas.common import ChangeKind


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
