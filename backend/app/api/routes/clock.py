from fastapi import APIRouter, Depends

from app.api.deps import admin_user, get_settings
from app.api.schemas.clock import ClockChange, ClockSet, ClockStatus
from app.core import clock, config
from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.semester import Semester
from app.services import clock as time_machine

router = APIRouter(tags=["clock"])


def _demo_only(settings: Settings) -> None:
    if not settings.demo_mode:
        raise ApiError(403, "demo_mode_off", "the time machine is only available in DEMO_MODE")
    if config.get_settings().app_now:  # APP_NOW is read live, like the clock itself
        raise ApiError(409, "clock_frozen", "APP_NOW freezes the clock; unset it to time-travel")


@router.get("/clock", response_model=ClockStatus)
def get_clock(settings: Settings = Depends(get_settings)) -> dict:
    return time_machine.status(settings)


@router.put("/clock", response_model=ClockChange, dependencies=[Depends(admin_user)])
def set_clock(body: ClockSet, settings: Settings = Depends(get_settings)) -> dict:
    """Time machine: "it is week N now" (its Monday 08:00) or an exact moment, for the backend
    and the simulator; time keeps running from there."""
    _demo_only(settings)
    if body.week is not None:
        weeks = Semester.from_profile(settings.semester).weeks
        if body.week > weeks:
            raise ApiError(422, "validation_error", f"week must be 1..{weeks}")
        moment = time_machine.monday_of(settings, body.week)
    else:
        moment = clock.parse(body.now)
    return time_machine.travel(settings, moment)


@router.delete("/clock", response_model=ClockChange, dependencies=[Depends(admin_user)])
def reset_clock(settings: Settings = Depends(get_settings)) -> dict:
    """Back to real time."""
    _demo_only(settings)
    return time_machine.travel(settings, None)
