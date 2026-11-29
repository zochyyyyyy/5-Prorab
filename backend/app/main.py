import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import router
from app.core.config import Settings
from app.core.constants import API_VERSION, CORS_ORIGINS
from app.core.errors import register_error_handlers
from app.services import accounts
from app.services import clock as time_machine
from app.services.scheduler import CrawlScheduler
from app.services.sync import SyncInProgress, run_sync
from app.storage.db import connect, init_db
from app.storage.repositories import sources as sources_repo

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)


def _sync_after_crawl(settings: Settings, source_ids: list[str]) -> None:
    """Fresh pages become tasks without anyone clicking Sync."""
    for attempt in range(3):
        try:
            run_sync(settings, source_ids)
            return
        except SyncInProgress:
            time.sleep(2 * (attempt + 1))
    log.warning("sync after crawl skipped: another sync kept running")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        init_db(settings.database_path)
        conn = connect(settings.database_path)
        try:
            sources_repo.ensure_course_pages(conn, settings.profile, settings.courses)
            if settings.simulator_enabled:
                sources_repo.ensure_portals(conn, settings.sim_public_url)
            accounts.ensure_admin(conn, settings)
        finally:
            conn.close()
        time_machine.load(settings)
        crawler = None
        if settings.crawl_enabled:
            crawler = CrawlScheduler(settings, lambda ids: _sync_after_crawl(settings, ids))
            crawler.start()
        app.state.crawler = crawler
        yield
        if crawler is not None:
            crawler.stop()

    app = FastAPI(title=f"{settings.app_name} API", version=API_VERSION, lifespan=lifespan)
    app.state.settings = settings
    app.state.crawler = None
    app.add_middleware(
        CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"]
    )
    register_error_handlers(app)
    app.include_router(router)
    return app


app = create_app()
