import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Query

from app import clock
from app.api.deps import get_db
from app.api.errors import ApiError, not_found
from app.api.schemas import ResolveConflict, Task, TaskList, TaskPatch
from app.store import repos
from app.store.db import loads, transaction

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
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """from/to are inclusive dates in Europe/Bratislava; with either of them, tasks without a
    deadline are left out."""
    statuses = {s.strip() for s in status.split(",") if s.strip()} if status else set()
    if statuses - STATUSES:
        raise ApiError(422, "validation_error", f"unknown status: {', '.join(statuses - STATUSES)}")
    tasks = []
    for task in repos.list_tasks(conn):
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
def get_task(task_id: str, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    task = repos.get_task(conn, task_id)
    if task is None:
        raise not_found("task", task_id)
    return task


@router.patch("/tasks/{task_id}", response_model=Task)
def patch_task(task_id: str, body: TaskPatch, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    fields = body.model_fields_set
    with transaction(conn):
        row = repos.task_row(conn, task_id)
        if row is None:
            raise not_found("task", task_id)
        overrides: dict = loads(row["overrides"], {})
        if "deadline" in fields:
            if body.deadline is None:
                overrides.pop("deadline", None)
            else:
                overrides["deadline"] = clock.iso(clock.parse(body.deadline))
        for key in ("title", "submit_where"):
            if key in fields and getattr(body, key) is not None:
                overrides[key] = getattr(body, key)
        status = body.status if "status" in fields and body.status is not None else None
        repos.update_task_user_state(conn, task_id, status=status, overrides=overrides)
    return repos.get_task(conn, task_id)


@router.post("/tasks/{task_id}/resolve-conflict", response_model=Task)
def resolve_conflict(
    task_id: str, body: ResolveConflict, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    with transaction(conn):
        row = repos.task_row(conn, task_id)
        if row is None:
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
        repos.update_task_user_state(conn, task_id, resolution=resolution)
    return repos.get_task(conn, task_id)
