import sqlite3

from fastapi import APIRouter, Depends, Response

from app.api.deps import get_db
from app.api.errors import ApiError, not_found
from app.api.schemas import Source, SourceCreate, SourceList
from app.store import repos

router = APIRouter(tags=["sources"])


@router.get("/sources", response_model=SourceList)
def list_sources(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    return {"sources": repos.list_sources(conn)}


@router.post("/sources", status_code=201, response_model=Source)
def add_source(body: SourceCreate, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    if body.type != "course_page":
        raise ApiError(422, "unsupported_source", "only course_page sources can be added for now")
    return repos.add_source(conn, body.type, body.name, body.url, real=True)


@router.delete("/sources/{source_id}", status_code=204)
def delete_source(source_id: str, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    if not repos.delete_source(conn, source_id):
        raise not_found("source", source_id)
    return Response(status_code=204)
