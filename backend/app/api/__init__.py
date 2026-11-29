from fastapi import APIRouter

from app.api.routes import (
    auth,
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
for module in (
    health,
    auth,
    clock,
    sources,
    sync,
    tasks,
    changes,
    courses,
    settings,
    notify,
    exports,
):
    router.include_router(module.router)
