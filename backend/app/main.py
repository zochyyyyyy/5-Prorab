import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import api
from app.api.errors import register_error_handlers
from app.api.health import API_VERSION
from app.config import Settings, load_settings
from app.store import repos
from app.store.db import connect, init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080"]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        init_db(settings.database_path)
        conn = connect(settings.database_path)
        try:
            repos.ensure_course_sources(conn, settings.profile, list(settings.courses))
        finally:
            conn.close()
        yield

    app = FastAPI(title=f"{settings.app_name} API", version=API_VERSION, lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"]
    )
    register_error_handlers(app)
    app.include_router(api.router)
    return app


app = create_app()
