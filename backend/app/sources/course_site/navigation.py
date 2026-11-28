"""Where the crawler goes next: the AI navigator's choice, always topped up by a keyword filter so
an obvious assignment page is never skipped because the model missed it or is down."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from app.sources.course_site.html import Link, Page

OBLIGATION = re.compile(
    r"zadani|odovzd|hodnoten|podmienk|term[ií]n|sk[uú][sš]k|test|p[ií]somk|z[aá]po[cč]et|"
    r"projekt|assignment|submission|exam|grading|deadline|bod(ov|y)\b",
    re.IGNORECASE,
)
SKIP_SECTION = re.compile(r"predn[aá][sš]k|lecture|online zdroj|literat|resource", re.IGNORECASE)
LAB_WINDOW = (2, 1)  # labs from two weeks before to one week after the current week

Navigator = Callable[[str, str, list[dict], str, date, int | None], dict | None]


@dataclass(frozen=True)
class Choice:
    link: Link
    priority: int  # 1 certainly relevant, 2 maybe
    reason: str


def _lab_in_window(link: Link, week: int | None) -> bool:
    if link.week is None or week is None:
        return False
    return week - LAB_WINDOW[0] <= link.week <= week + LAB_WINDOW[1]


def keyword_choices(links: list[Link], week: int | None) -> list[Choice]:
    """Obligation pages always (assignments carry week badges too); other weekly pages only
    around the current week."""
    out = []
    for link in links:
        if SKIP_SECTION.search(link.section):
            continue
        if OBLIGATION.search(f"{link.section} {link.text}"):
            out.append(Choice(link, 1, "obligation keywords"))
        elif _lab_in_window(link, week):
            out.append(Choice(link, 2, f"lab of week {link.week}"))
    return out


def page_has_obligations(page: Page) -> bool:
    return bool(OBLIGATION.search(page.text))


def choose(
    page: Page,
    links: list[Link],
    course: str,
    today: date,
    week: int | None,
    navigator: Navigator | None,
) -> tuple[list[Choice], bool]:
    """Returns (links to follow, whether the page itself states obligations)."""
    keyword = keyword_choices(links, week)
    relevant = page_has_obligations(page)
    if navigator is None:
        return keyword, relevant

    listing = [
        {"id": i, "text": li.text, "section": li.section, "week": li.week}
        for i, li in enumerate(links)
    ]
    decision = navigator(page.title, page.text, listing, course, today, week)
    if decision is None:
        return keyword, relevant

    chosen: dict[str, Choice] = {}
    for item in decision["follow"]:
        link = links[item["id"]]
        chosen[link.url] = Choice(link, item["priority"], item["why"] or "AI navigator")
    for choice in keyword:  # the safety net: never drop an obvious obligation page
        if choice.priority == 1 and choice.link.url not in chosen:
            chosen[choice.link.url] = choice
    if decision["page_has_obligations"] is not None:
        relevant = decision["page_has_obligations"] or relevant
    return list(chosen.values()), relevant
