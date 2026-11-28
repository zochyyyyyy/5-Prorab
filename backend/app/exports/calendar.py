"""Subscribable calendar (RFC 5545) of the student's tasks. Times are UTC, which every
calendar app understands without a VTIMEZONE block."""

from datetime import UTC, datetime, timedelta

from icalendar import Calendar, Event

from app.core import clock

EVENT_LENGTH = timedelta(minutes=30)


def _description(task: dict) -> str:
    lines = [task["description"]] if task["description"] else []
    if task["submit_where"]:
        lines.append(f"Odovzdať: {task['submit_where']}")
    if task["deliverable"]:
        lines.append(f"Čo: {task['deliverable']}")
    if task["points_max"] is not None:
        lines.append(f"Body: {task['points_max']:g}")
    for ev in task["evidence"][:2]:
        lines.append(f"„{ev['quote']}“ – {ev['url']}")
    return "\n".join(lines)


def build_calendar(tasks: list[dict], app_name: str, now: datetime) -> bytes:
    cal = Calendar()
    cal.add("prodid", f"-//{app_name}//Team Prorab//SK")
    cal.add("version", "2.0")
    cal.add("calscale", "GREGORIAN")
    cal.add("x-wr-calname", app_name)
    for task in tasks:
        if not task["deadline"]:
            continue
        end = clock.parse(task["deadline"]).astimezone(UTC)
        event = Event()
        event.add("uid", f"{task['id']}@prorab")
        event.add("dtstamp", now.astimezone(UTC))
        event.add("dtstart", end - EVENT_LENGTH)
        event.add("dtend", end)
        warn = "⚠ " if "conflict" in task["flags"] else ""
        course = f"[{task['course_code']}] " if task["course_code"] else ""
        event.add("summary", f"{warn}{course}{task['title']}")
        event.add("description", _description(task))
        event.add("last-modified", clock.parse(task["updated_at"]).astimezone(UTC))
        if task["evidence"]:
            event.add("url", task["evidence"][0]["url"])
        cal.add_component(event)
    return cal.to_ical()
