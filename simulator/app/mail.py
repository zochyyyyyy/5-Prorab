"""School mailbox simulation: JSON API + HTML inbox at /mail/."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse

from .clock import parse_iso
from .pages import page
from .state import SYSTEMS, NotFound, SimState

router = APIRouter(prefix="/mail", tags=["mail"])


def _state(request: Request) -> SimState:
    return request.app.state.sim


@router.get("/", include_in_schema=False)
async def mail_page() -> FileResponse:
    return page("mail.html")


@router.get("/api/messages")
async def messages(
    request: Request,
    since: str | None = Query(None, description="ISO datetime; messages dated >= since"),
    system: str | None = Query(None, description="teams|moodle|mais|teacher|faculty|other"),
    limit: int | None = Query(None, ge=1, le=500),
) -> list[dict[str, Any]]:
    state = _state(request)
    since_dt = None
    if since:
        try:
            since_dt = parse_iso(since.replace(" ", "+"))
        except ValueError as exc:
            raise HTTPException(422, f"Invalid 'since' value {since!r}, expected ISO 8601") from exc
    if system and system not in SYSTEMS:
        raise HTTPException(422, f"Invalid 'system', expected one of {', '.join(SYSTEMS)}")
    with state.lock:
        out = [
            state.message_public(m)
            for m in state.sorted_messages()
            if (since_dt is None or m["date"] >= since_dt) and (not system or m["system"] == system)
        ]
    return out[:limit] if limit else out


@router.get("/api/messages/{message_id}")
async def message(request: Request, message_id: str) -> dict[str, Any]:
    state = _state(request)
    try:
        return state.message_public(state.get_message(message_id))
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
