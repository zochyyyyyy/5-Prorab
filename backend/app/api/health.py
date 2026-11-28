from fastapi import APIRouter
from pydantic import BaseModel

from app.ai.client import get_extract_model

API_VERSION = "0.1.0"

router = APIRouter(tags=["meta"])


class Health(BaseModel):
    status: str
    version: str
    model: str
    simulator: str


@router.get("/health", response_model=Health)
def health() -> Health:
    # The MVP reads only real course pages; the portal simulator is not wired in yet.
    return Health(status="ok", version=API_VERSION, model=get_extract_model(), simulator="disabled")
