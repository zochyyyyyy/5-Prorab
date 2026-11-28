from fastapi import APIRouter, Depends

from app.api.deps import get_settings
from app.api.schemas.health import Health
from app.core import clock
from app.core.config import Settings
from app.core.constants import API_VERSION

router = APIRouter(tags=["meta"])


@router.get("/health", response_model=Health)
def health(settings: Settings = Depends(get_settings)) -> Health:
    # The MVP reads only course sites; the portal simulator is not wired in yet.
    return Health(
        status="ok",
        version=API_VERSION,
        model=settings.perun_extract_model,
        simulator="disabled",
        now=clock.iso(clock.now()),
    )
