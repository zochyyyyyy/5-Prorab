import time

import httpx
from fastapi import APIRouter, Depends

from app.api.deps import get_settings
from app.api.schemas.health import Health
from app.core import clock
from app.core.config import Settings
from app.core.constants import API_VERSION

router = APIRouter(tags=["meta"])


_sim_cache: dict[str, tuple[float, str]] = {}
SIM_CHECK_EVERY_S = 30


def _simulator(settings: Settings) -> str:
    """Checked at most every 30 s, so /api/health stays instant (the UI waits only 2.5 s)."""
    if not settings.simulator_enabled:
        return "disabled"
    cached = _sim_cache.get(settings.sim_base_url)
    if cached and time.monotonic() - cached[0] < SIM_CHECK_EVERY_S:
        return cached[1]
    try:
        r = httpx.get(settings.sim_base_url.rstrip("/") + "/health", timeout=0.8)
        status = "ok" if r.status_code == 200 else "error"
    except httpx.HTTPError:
        status = "unreachable"
    _sim_cache[settings.sim_base_url] = (time.monotonic(), status)
    return status


@router.get("/health", response_model=Health)
def health(settings: Settings = Depends(get_settings)) -> Health:
    return Health(
        status="ok",
        version=API_VERSION,
        model=settings.perun_extract_model,
        simulator=_simulator(settings),
        now=clock.iso(clock.now()),
    )
