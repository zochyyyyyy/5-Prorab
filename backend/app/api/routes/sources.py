import sqlite3

from fastapi import APIRouter, Depends, Response

from app.api.deps import admin_user, current_user, get_db, get_settings
from app.api.schemas.sources import Source, SourceCreate, SourceList
from app.core.config import Settings
from app.core.errors import ApiError, not_found
from app.scrapers.web.scope import allowed_start_url
from app.storage.repositories import sources as sources_repo

router = APIRouter(tags=["sources"])


@router.get("/sources", response_model=SourceList, dependencies=[Depends(current_user)])
def list_sources(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    return {"sources": sources_repo.list_all(conn)}


@router.post("/sources", status_code=201, response_model=Source, dependencies=[Depends(admin_user)])
def add_source(
    body: SourceCreate,
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    if body.type != "course_page":
        raise ApiError(422, "unsupported_source", "only course_page sources can be added for now")
    # The server fetches this URL, so only public course sites of the school are accepted.
    if reason := allowed_start_url(body.url, settings.course_hosts):
        raise ApiError(422, "url_not_allowed", reason)
    return sources_repo.add(conn, body.type, body.name, body.url, real=True)


@router.delete("/sources/{source_id}", status_code=204, dependencies=[Depends(admin_user)])
def delete_source(source_id: str, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    if not sources_repo.delete(conn, source_id):
        raise not_found("source", source_id)
    return Response(status_code=204)
