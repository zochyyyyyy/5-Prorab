"""Course overview from the school profile, the student's tasks and, once the student connected
the portals, points and pass rules from MAIS/Moodle (otherwise pass_status stays "unknown").
"""

from datetime import datetime

from app.core import clock

OPEN_STATUSES = {"proposed", "confirmed"}


def profile_courses(profile: dict) -> dict[str, dict]:
    courses = (profile.get("courses") or []) + (profile.get("extra_real_course_pages") or [])
    return {c["code"]: c for c in courses if c.get("code")}


def build_courses(
    profile: dict,
    course_sources: dict[str, str],
    tasks: list[dict],
    now: datetime,
    records: dict[str, dict] | None = None,
    page_rules: dict[str, dict] | None = None,
) -> list[dict]:
    """records: points/rules/exam terms from the portals (connected users only); page_rules:
    credit rules read from the public course page. Unknown numbers stay None."""
    """course_sources: course code -> URL of its course page source."""
    known = profile_courses(profile)
    codes = list(course_sources) + sorted(
        {t["course_code"] for t in tasks if t["course_code"]} - set(course_sources)
    )
    records, page_rules = records or {}, page_rules or {}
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
                "credits": int(course["credits"]) if course.get("credits") else None,
                "url": course_sources.get(code) or course.get("page") or "",
                "points_current": None,
                "points_max_so_far": None,
                "points_needed": None,
                "points_max": None,
                "pass_rules_text": "",
                "pass_status": "unknown",
                "points_still_needed": None,
                "open_tasks": len(open_tasks),
                "next_deadline": clock.iso(min(upcoming)) if upcoming else None,
                "exam_terms": [],
            }
        )
        if code in page_rules:
            rule = page_rules[code]
            out[-1].update(
                points_needed=rule.get("points_needed"),
                points_max=rule.get("points_max"),
                pass_rules_text=rule.get("pass_rules_text") or "",
            )
        if code in records:
            out[-1].update(_with_points(records[code]))
    return out


def pass_status(current: float, max_so_far: float, needed: float, maximum: float) -> str:
    if needed <= 0 or maximum <= 0:
        return "unknown"
    if current >= needed:
        return "passed"
    if current + (maximum - max_so_far) < needed:
        return "failed"
    if max_so_far and current / max_so_far < needed / maximum:
        return "at_risk"
    return "on_track"


def _with_points(record: dict) -> dict:
    current, so_far = record["points_current"], record["points_max_so_far"]
    needed, maximum = record["points_needed"], record["points_max"]
    return {
        **{k: v for k, v in record.items() if k != "credits" or v},
        "pass_status": pass_status(current, so_far, needed, maximum),
        "points_still_needed": max(0.0, needed - current),
    }
