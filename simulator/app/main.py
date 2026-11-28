"""EasySchool SIMULATOR – FastAPI app factory.

Run: uvicorn app.main:app --port 8100 --reload
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import admin, mail, mais, moodle, timetable
from .fmt import iso
from .pages import STATIC_DIR, page
from .state import SimState

DESCRIPTION = """
**SIMULATION** of TUKE portals the EasySchool app cannot access in the demo
(Moodle Web Services, MAIS, school mailbox, timetable). All people and data are fictional;
only the course codes/names and the semester calendar are real (KPI FEI TUKE).
Live-demo control panel: [/admin/](/admin/).
"""


def create_app() -> FastAPI:
    app = FastAPI(
        title="EasySchool SIMULATOR (TUKE portals)",
        version="0.1.0",
        description=DESCRIPTION,
    )
    app.state.sim = SimState()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse({"error": str(exc.detail)}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [{"loc": list(e.get("loc", [])), "msg": e.get("msg", "")} for e in exc.errors()]
        first = details[0] if details else {"loc": [], "msg": "invalid request"}
        message = f"{'.'.join(str(p) for p in first['loc'])}: {first['msg']}"
        return JSONResponse({"error": message, "details": details}, status_code=422)

    @app.get("/health", tags=["system"])
    async def health(request: Request) -> dict[str, Any]:
        state: SimState = request.app.state.sim
        now = state.now()
        return {
            "status": "ok",
            "now": iso(now),
            "base_monday": state.base_monday.isoformat(),
            "semester_week": state.semester.week_of(state.base_monday),
            "simulation": True,
        }

    @app.get("/semester", tags=["system"])
    async def semester(request: Request) -> dict[str, Any]:
        state: SimState = request.app.state.sim
        return state.semester.to_dict(state.now().date(), state.base_monday)

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return page("index.html")

    for prefix in ("admin", "mais", "mail", "moodle"):
        app.add_api_route(
            f"/{prefix}",
            _redirect_to(f"/{prefix}/"),
            methods=["GET"],
            include_in_schema=False,
        )

    app.include_router(moodle.router)
    app.include_router(mais.router)
    app.include_router(mail.router)
    app.include_router(timetable.router)
    app.include_router(admin.router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


def _redirect_to(target: str):
    async def redirect() -> RedirectResponse:
        return RedirectResponse(target)

    return redirect


app = create_app()
