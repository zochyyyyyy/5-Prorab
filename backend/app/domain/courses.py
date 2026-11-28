"""Course overview from the school profile and the student's tasks.

The MVP has no grade source yet (MAIS comes later), so points stay 0 and pass_status "unknown".
"""

from datetime import datetime

from app.core import clock

OPEN_STATUSES = {"proposed", "confirmed"}


def _profile_courses(profile: dict) -> dict[str, dict]:
    courses = (profile.get("courses") or []) + (profile.get("extra_real_course_pages") or [])
    return {c["code"]: c for c in courses if c.get("code")}


def build_courses(
    profile: dict, course_sources: dict[str, str], tasks: list[dict], now: datetime
) -> list[dict]:
    """course_sources: course code -> URL of its course page source."""
    known = _profile_courses(profile)
    codes = list(course_sources) + sorted(
        {t["course_code"] for t in tasks if t["course_code"]} - set(course_sources)
    )
    out = []
    for code in codes:
        course = known.get(code, {})
        open_tasks = [t for t in tasks if t["course_code"] == code and t["status"] in OPEN_STATUSES]
        upcoming = [
            clock.parse(t["deadline"])
            for t in open_tasks
            if t["deadline"] and clock.parse(t["deadline"]) >= now
        ]
        out.append(
            {
                "code": code,
                "name": course.get("name") or code,
                "credits": int(course.get("credits") or 0),
                "url": course_sources.get(code) or course.get("page") or "",
                "points_current": 0,
                "points_max_so_far": 0,
                "points_needed": 0,
                "points_max": 0,
                "pass_rules_text": "",
                "pass_status": "unknown",
                "points_still_needed": 0,
                "open_tasks": len(open_tasks),
                "next_deadline": clock.iso(min(upcoming)) if upcoming else None,
                "exam_terms": [],
            }
        )
    return out
