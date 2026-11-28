"""choose_links(): which links of a course page lead to obligations (submissions, tests, rules).

The model only picks ids from the list it is given, so a page can never send the crawler to
an address that is not on that page. Returns None when the model is unavailable; the crawler
then uses its keyword filter.
"""

import logging
from datetime import date

from app.ai import cache
from app.ai.client import get_client, get_extract_effort, get_extract_model
from app.ai.jsonparse import parse_json_object

log = logging.getLogger(__name__)

NAV_VERSION = "nav-v1"
TIMEOUT_S = 40

SYSTEM = """You help a crawler of ONE university course website find everything a student must
hand in, sit or register for (assignments, submissions, tests, exams, grading rules).

You get the current page and a numbered list of links found on it. Each link has its menu
section and, for weekly labs, the teaching week it belongs to. Decide which links to open.

- Always follow pages about assignments/submissions ("Zadania", "odovzdávka"), tests, exams and
  grading/passing rules ("Hodnotenie", "Podmienky").
- Weekly lab pages ("Cvičenia") matter only around the current week: from two weeks before it
  to one week after it (tasks are often due "by the next lab").
- Skip lectures, reading lists, external tools and pages unrelated to obligations.
- priority 1 = certainly relevant, 2 = maybe relevant.
- page_has_obligations: true if THIS page itself states a submission, test, exam, deadline or
  points.

Return ONLY JSON: {"page_has_obligations": true, "follow": [{"id": 3, "priority": 1,
"why": "2nd submission"}]}"""

USER = """COURSE: {course}
TODAY: {today}
CURRENT TEACHING WEEK: {week}
PAGE: {title}
PAGE TEXT (start):
{excerpt}

LINKS:
{links}"""


def choose_links(
    title: str, text: str, links: list[dict], course: str, today: date, week: int | None
) -> dict | None:
    """links: [{"id": int, "text", "section", "week"}]. Returns
    {"page_has_obligations": bool, "follow": [{"id": int, "priority": 1|2, "why": str}]} or None."""
    if not links:
        return {"page_has_obligations": None, "follow": []}
    listing = "\n".join(
        f"{li['id']}. [{li.get('section') or '-'}]"
        f"{' week ' + str(li['week']) if li.get('week') else ''} {li['text']}"
        for li in links
    )
    week_text = str(week) if week else "none (exam period or holidays)"
    prompt = USER.format(
        course=course,
        today=today.isoformat(),
        week=week_text,
        title=title,
        excerpt=text[:3000],
        links=listing,
    )
    key = cache.make_key(NAV_VERSION, get_extract_model(), prompt)
    raw = cache.get(key)
    if raw is None:
        try:
            raw = _call(prompt)
        except Exception as exc:  # no key, network, provider error -> keyword filter
            log.warning("navigator unavailable: %s", exc)
            return None
        if raw is None:
            return None
        cache.put(key, raw)
    return _validate(raw, {li["id"] for li in links})


def _call(prompt: str) -> dict | None:
    client = get_client().with_options(timeout=TIMEOUT_S, max_retries=1)
    kwargs: dict = {
        "model": get_extract_model(),
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    effort = get_extract_effort()
    if effort:
        kwargs["reasoning_effort"] = effort
    resp = client.chat.completions.create(**kwargs)
    return parse_json_object(resp.choices[0].message.content or "")


def _validate(raw: dict, ids: set[int]) -> dict:
    follow = []
    for item in raw.get("follow") or []:
        if not isinstance(item, dict):
            continue
        try:
            link_id, priority = int(item.get("id")), int(item.get("priority") or 2)
        except (TypeError, ValueError):
            continue
        if link_id in ids:
            follow.append(
                {
                    "id": link_id,
                    "priority": 1 if priority <= 1 else 2,
                    "why": str(item.get("why") or "")[:200],
                }
            )
    has = raw.get("page_has_obligations")
    return {"page_has_obligations": has if isinstance(has, bool) else None, "follow": follow}
