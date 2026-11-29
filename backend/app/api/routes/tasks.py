import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Query

from app.api.deps import current_user, get_db
from app.api.schemas.tasks import ResolveConflict, Task, TaskList, TaskPatch
from app.core import clock
from app.core.errors import ApiError, not_found
from app.services import tasks as task_views
from app.services.accounts import User
from app.storage.db import loads, transaction
from app.storage.repositories import tasks as tasks_repo
from app.storage.repositories import user_tasks as user_tasks_repo

router = APIRouter(tags=["tasks"])

STATUSES = {"proposed", "confirmed", "dismissed", "done"}


def sort_key(task: dict) -> tuple:
    deadline = task["deadline"]
    return (
        deadline is None,
        clock.parse(deadline) if deadline else 0,
        task["course_code"],
        task["title"],
    )


@router.get("/tasks", response_model=TaskList)
def list_tasks(
    from_: date | None = Query(default=None, alias="from"),
    to: date | None = None,
    status: str | None = None,
    course_code: str | None = None,
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """from/to are inclusive dates in Europe/Bratislava; with either of them, tasks without a
    deadline are left out."""
    statuses = {s.strip() for s in status.split(",") if s.strip()} if status else set()
    if statuses - STATUSES:
        raise ApiError(422, "validation_error", f"unknown status: {', '.join(statuses - STATUSES)}")
    tasks = []
    for task in task_views.list_tasks(conn, user):
        if statuses and task["status"] not in statuses:
            continue
        if course_code and task["course_code"] != course_code:
            continue
        if from_ or to:
            if not task["deadline"]:
                continue
            day = clock.parse(task["deadline"]).date()
            if (from_ and day < from_) or (to and day > to):
                continue
        tasks.append(task)
    return {"tasks": sorted(tasks, key=sort_key)}


@router.get("/tasks/{task_id}", response_model=Task)
def get_task(
    task_id: str, user: User = Depends(current_user), conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    task = task_views.get_task(conn, user, task_id)
    if task is None:
        raise not_found("task", task_id)
    return task


@router.patch("/tasks/{task_id}", response_model=Task)
def patch_task(
    task_id: str,
    body: TaskPatch,
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    fields = body.model_fields_set
    with transaction(conn):
        if task_views.get_task(conn, user, task_id) is None:
            raise not_found("task", task_id)
        mine = user_tasks_repo.get(conn, user.id, task_id)
        overrides: dict = loads(mine["overrides"], {}) if mine else {}
        if "deadline" in fields:
            if body.deadline is None:
                overrides.pop("deadline", None)
            else:
                overrides["deadline"] = clock.iso(clock.parse(body.deadline))
        for key in ("title", "submit_where"):
            if key in fields and getattr(body, key) is not None:
                overrides[key] = getattr(body, key)
        status = body.status if "status" in fields and body.status is not None else None
        user_tasks_repo.update(conn, user.id, task_id, status=status, overrides=overrides)
    return task_views.get_task(conn, user, task_id)


@router.post("/tasks/{task_id}/resolve-conflict", response_model=Task)
def resolve_conflict(
    task_id: str,
    body: ResolveConflict,
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    with transaction(conn):
        row = tasks_repo.row(conn, task_id)
        if row is None or task_views.get_task(conn, user, task_id) is None:
            raise not_found("task", task_id)
        conflict = loads(row["data"], {}).get("conflict")
        if not conflict:
            raise ApiError(409, "no_conflict", "this task has no conflict to resolve")
        value = next(
            (v["value"] for v in conflict["values"] if v["source_id"] == body.source_id), None
        )
        if value is None:
            raise ApiError(422, "invalid_source", f"{body.source_id} is not part of this conflict")
        resolution = {
            "values": conflict["values"],
            "value": value,
            "source_id": body.source_id,
            "at": clock.iso(clock.now()),
        }
        user_tasks_repo.update(conn, user.id, task_id, resolution=resolution)
    return task_views.get_task(conn, user, task_id)
