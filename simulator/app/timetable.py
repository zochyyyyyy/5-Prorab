"""Timetable: RFC 5545 iCalendar feed (/timetable.ics) and JSON (/timetable.json)."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response

from .clock import TZ
from .fmt import WEEKDAYS_SK, iso
from .state import SimState

router = APIRouter(tags=["timetable"])

TZID = "Europe/Bratislava"
VTIMEZONE = [
    "BEGIN:VTIMEZONE",
    f"TZID:{TZID}",
    f"X-LIC-LOCATION:{TZID}",
    "BEGIN:DAYLIGHT",
    "TZOFFSETFROM:+0100",
    "TZOFFSETTO:+0200",
    "TZNAME:CEST",
    "DTSTART:19700329T020000",
    "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU",
    "END:DAYLIGHT",
    "BEGIN:STANDARD",
    "TZOFFSETFROM:+0200",
    "TZOFFSETTO:+0100",
    "TZNAME:CET",
    "DTSTART:19701025T030000",
    "RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU",
    "END:STANDARD",
    "END:VTIMEZONE",
]


def escape_text(value: str) -> str:
    """RFC 5545 TEXT escaping."""
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def fold(line: str, limit: int = 75) -> str:
    """Fold a content line to at most `limit` octets per physical line (UTF-8 safe)."""
    chunks: list[str] = []
    current, size = "", 0
    for ch in line:
        width = len(ch.encode("utf-8"))
        if size + width > limit:
            chunks.append(current)
            current, size = " " + ch, 1 + width
        else:
            current += ch
            size += width
    chunks.append(current)
    return "\r\n".join(chunks)


def _local(dt: datetime) -> str:
    return dt.astimezone(TZ).strftime("%Y%m%dT%H%M%S")


def _utc(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _hm(value: str) -> time:
    hh, mm = value.split(":")
    return time(int(hh), int(mm))


def _summary(course: dict[str, Any], slot: dict[str, Any]) -> str:
    return f"{course['code']} {slot['label']} – {course['name']}"


def build_ics(state: SimState) -> str:
    sem = state.semester
    first_monday = sem.week_monday(1)
    until = datetime.combine(sem.teaching_end, time(23, 59, 59), tzinfo=TZ)
    stamp = _utc(state.loaded_at)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//EasySchool//TUKE Timetable SIMULATION//SK",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:Rozvrh {state.student_name} – {sem.name} (SIMULATION)",
        f"X-WR-TIMEZONE:{TZID}",
        *VTIMEZONE,
    ]
    for course in state.courses.values():
        for slot in course["slots"]:
            day = first_monday + timedelta(days=slot["weekday"])
            start = datetime.combine(day, _hm(slot["start"]), tzinfo=TZ)
            end = datetime.combine(day, _hm(slot["end"]), tzinfo=TZ)
            category = "LECTURE" if slot["type"] == "lecture" else "LAB"
            description = (
                f"{course['name']} ({slot['label']})\n"
                f"Vyučujúci: {slot['teacher']}\n"
                f"SIMULATION – fiktívny rozvrh pre demo EasySchool"
            )
            lines += [
                "BEGIN:VEVENT",
                f"UID:{slot['id'].lower()}@timetable.tuke-sim.sk",
                f"DTSTAMP:{stamp}",
                f"DTSTART;TZID={TZID}:{_local(start)}",
                f"DTEND;TZID={TZID}:{_local(end)}",
                f"RRULE:FREQ=WEEKLY;UNTIL={_utc(until)}",
                f"SUMMARY:{escape_text(_summary(course, slot))}",
                f"LOCATION:{escape_text(slot['room'])}",
                f"DESCRIPTION:{escape_text(description)}",
                f"CATEGORIES:{category},SIMULATION",
                f"X-EASYSCHOOL-COURSE:{escape_text(course['code'])}",
                f"X-EASYSCHOOL-TYPE:{slot['type']}",
                "TRANSP:OPAQUE",
                "END:VEVENT",
            ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(line) for line in lines) + "\r\n"


def occurrences(state: SimState, week: int) -> list[dict[str, Any]]:
    """Concrete slot occurrences for a week relative to base_monday (teaching period only)."""
    sem = state.semester
    monday = state.base_monday + timedelta(weeks=week)
    out = []
    for course in state.courses.values():
        for slot in course["slots"]:
            day = monday + timedelta(days=slot["weekday"])
            if not sem.teaching_start <= day <= sem.teaching_end:
                continue
            out.append(
                {
                    "slot_id": slot["id"],
                    "course_code": course["code"],
                    "course_name": course["name"],
                    "type": slot["type"],
                    "label": slot["label"],
                    "start": iso(datetime.combine(day, _hm(slot["start"]), tzinfo=TZ)),
                    "end": iso(datetime.combine(day, _hm(slot["end"]), tzinfo=TZ)),
                    "room": slot["room"],
                    "teacher": slot["teacher"],
                    "semester_week": sem.week_of(day),
                }
            )
    return sorted(out, key=lambda o: o["start"])


@router.get("/timetable.ics", response_class=Response)
async def timetable_ics(request: Request) -> Response:
    state: SimState = request.app.state.sim
    with state.lock:
        body = build_ics(state)
    return Response(
        content=body.encode("utf-8"),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="timetable.ics"'},
    )


@router.get("/timetable.json")
async def timetable_json(
    request: Request,
    week: int = Query(0, ge=-30, le=30, description="Week relative to base_monday"),
) -> dict[str, Any]:
    state: SimState = request.app.state.sim
    sem = state.semester
    with state.lock:
        slots = [
            {
                **slot,
                "course_name": course["name"],
                "weekday_name": WEEKDAYS_SK[slot["weekday"]],
            }
            for course in state.courses.values()
            for slot in course["slots"]
        ]
        monday = state.base_monday + timedelta(weeks=week)
        return {
            "simulation": True,
            "timezone": TZID,
            "semester": {
                "name": sem.name,
                "teaching_start": sem.teaching_start.isoformat(),
                "teaching_end": sem.teaching_end.isoformat(),
                "is_real": sem.is_real,
            },
            "slots": slots,
            "week": {
                "relative_week": week,
                "monday": monday.isoformat(),
                "semester_week": sem.week_of(monday),
                "occurrences": occurrences(state, week),
            },
        }
