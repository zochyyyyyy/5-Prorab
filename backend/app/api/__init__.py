from fastapi import APIRouter

from app.api.routes import (
    changes,
    courses,
    exports,
    health,
    notify,
    settings,
    sources,
    sync,
    tasks,
)

router = APIRouter(prefix="/api")
for module in (health, sources, sync, tasks, changes, courses, settings, notify, exports):
    router.include_router(module.router)
