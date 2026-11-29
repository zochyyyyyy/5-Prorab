import sqlite3

from fastapi import APIRouter, Depends

from app.api.deps import current_user, get_db, get_settings
from app.api.schemas.courses import CourseList
from app.core import clock
from app.core.config import Settings
from app.domain.courses import build_courses
from app.services import tasks as task_views
from app.services.accounts import User
from app.services.sync import PORTAL_COURSES_KEY, RULES_KEY
from app.storage.repositories import kv
from app.storage.repositories import sources as sources_repo

router = APIRouter(tags=["courses"])


@router.get("/courses", response_model=CourseList)
def list_courses(
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    course_sources = {
        r["course_code"]: r["url"]
        for r in sources_repo.rows(conn)
        if r["course_code"] in user.courses
    }
    tasks = task_views.list_tasks(conn, user)
    records = kv.get(conn, PORTAL_COURSES_KEY) if user.portals_connected else None
    codes = set(course_sources) | {t["course_code"] for t in tasks}
    rules = {c: kv.get(conn, RULES_KEY.format(c)) for c in codes}
    courses = build_courses(
        settings.profile,
        course_sources,
        tasks,
        clock.now(),
        records or {},
        {c: r for c, r in rules.items() if isinstance(r, dict)},
    )
    return {"courses": courses}
