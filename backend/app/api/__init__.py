from fastapi import APIRouter

from app.api.routes import (
    changes,
    clock,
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
for module in (health, clock, sources, sync, tasks, changes, courses, settings, notify, exports):
    router.include_router(module.router)
