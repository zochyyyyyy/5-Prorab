import sqlite3

from fastapi import APIRouter, Depends

from app import clock
from app.api.deps import get_db, get_settings
from app.api.schemas import CourseList
from app.config import Settings
from app.domain.courses import build_courses
from app.store import repos

router = APIRouter(tags=["courses"])


@router.get("/courses", response_model=CourseList)
def list_courses(
    conn: sqlite3.Connection = Depends(get_db), settings: Settings = Depends(get_settings)
) -> dict:
    course_sources = {
        r["course_code"]: r["url"] for r in repos.source_rows(conn) if r["course_code"]
    }
    tasks = repos.list_tasks(conn)
    return {"courses": build_courses(settings.profile, course_sources, tasks, clock.now())}
