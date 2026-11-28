from fastapi import APIRouter, Depends

from app.api.deps import get_settings
from app.api.errors import ApiError
from app.api.schemas import SyncRequest, SyncResult
from app.config import Settings
from app.sync.pipeline import SyncInProgress, UnknownSource, run_sync

router = APIRouter(tags=["sync"])


@router.post("/sync", response_model=SyncResult)
def sync(body: SyncRequest | None = None, settings: Settings = Depends(get_settings)) -> dict:
    try:
        return run_sync(settings, (body or SyncRequest()).source_ids)
    except SyncInProgress as exc:
        raise ApiError(409, "sync_in_progress", "a sync is already running, try again") from exc
    except UnknownSource as exc:
        raise ApiError(404, "not_found", f"source not found: {exc.args[0]}") from exc
