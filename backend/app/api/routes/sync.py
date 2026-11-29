from fastapi import APIRouter, Depends, Request

from app.api.deps import current_user, get_settings
from app.api.schemas.sync import SyncRequest, SyncResult
from app.core.config import Settings
from app.core.errors import ApiError
from app.services.sync import SyncInProgress, UnknownSource, run_sync

router = APIRouter(tags=["sync"])


@router.post("/sync", response_model=SyncResult, dependencies=[Depends(current_user)])
def sync(
    request: Request, body: SyncRequest | None = None, settings: Settings = Depends(get_settings)
) -> dict:
    """Builds tasks from the pages crawled so far and asks the crawler for fresh ones; when they
    arrive the crawler syncs again by itself."""
    try:
        result = run_sync(settings, (body or SyncRequest()).source_ids)
    except SyncInProgress as exc:
        raise ApiError(409, "sync_in_progress", "a sync is already running, try again") from exc
    except UnknownSource as exc:
        raise ApiError(404, "not_found", f"source not found: {exc.args[0]}") from exc
    crawler = request.app.state.crawler
    if crawler is not None:
        crawler.request()
    return result
