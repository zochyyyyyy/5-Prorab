"""Which links of a course site the crawler follows: every page of the site, except lectures and
reading material, which never state obligations. Obligation pages come first, so the page
budget can never cut them off. What is relevant *now* is decided later from the teaching week
of each page (see services/sync.py), so the crawl itself does not depend on the date."""

import re

from app.scrapers.web.html import Link

OBLIGATION = re.compile(
    r"zadani|odovzd|hodnoten|podmienk|term[ií]n|sk[uú][sš]k|test|p[ií]somk|z[aá]po[cč]et|"
    r"projekt|assignment|submission|exam|grading|deadline|bod(ov|y)\b",
    re.IGNORECASE,
)
SKIP_SECTION = re.compile(r"predn[aá][sš]k|lecture|online zdroj|literat|resource", re.IGNORECASE)
SKIP_PATH = re.compile(r"/(lectures?|prednasky)[^/]*/", re.IGNORECASE)  # also old years
LAB_SECTION = re.compile(r"cvi[cč]eni|\blabs?\b|seminar", re.IGNORECASE)

OBLIGATION_FIRST, OTHER = 1, 2


def priority(link: Link) -> int | None:
    """1 = obligation page, 2 = any other page of the site, None = do not follow."""
    if SKIP_SECTION.search(link.section) or SKIP_PATH.search(link.url):
        return None
    return OBLIGATION_FIRST if OBLIGATION.search(f"{link.section} {link.text}") else OTHER


def is_weekly_lab(section: str, url: str) -> bool:
    """Lab pages are published week by week; the rest of the site (rules, assignments) is not."""
    return bool(LAB_SECTION.search(section)) or "/labs/" in url
