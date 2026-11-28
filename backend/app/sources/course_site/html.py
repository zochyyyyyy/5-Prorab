"""One HTML page -> its main text and its links (with menu section and teaching week)."""

import re
from dataclasses import dataclass
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from app.ai.pages import html_to_text
from app.sources.course_site.scope import normalize

_WEEK_TITLE = re.compile(r"(\d{1,2})\.\s*t[yý][zž]de[nň]", re.IGNORECASE)
_LEADING_WEEK = re.compile(r"^(\d{1,2})\s+\S")
_CHROME = ["nav", "header", "footer", "script", "style", "noscript", "template"]


@dataclass(frozen=True)
class Link:
    url: str
    text: str
    section: str
    week: int | None

    def to_dict(self) -> dict:
        return {"url": self.url, "text": self.text, "section": self.section, "week": self.week}

    @classmethod
    def from_dict(cls, d: dict) -> "Link":
        return cls(d["url"], d.get("text", ""), d.get("section", ""), d.get("week"))


@dataclass(frozen=True)
class Page:
    url: str
    title: str
    text: str
    links: tuple[Link, ...]


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _section(a: Tag) -> str:
    """The menu group of a link (KPI course menus: div.menu__subtitle before ul.menu__submenu),
    otherwise the nearest heading above it."""
    submenu = a.find_parent("ul", class_="menu__submenu")
    if submenu is not None:
        subtitle = submenu.find_previous_sibling(class_="menu__subtitle")
        if subtitle is not None:
            return _clean(subtitle.get_text(" "))
    heading = a.find_previous(["h1", "h2", "h3", "h4"])
    return _clean(heading.get_text(" ")) if heading is not None else ""


def _week(a: Tag, text: str) -> int | None:
    badge = a.find(class_="menu__week")
    if badge is not None:
        m = _WEEK_TITLE.search(badge.get("title") or "") or re.match(r"\d{1,2}", badge.get_text())
        if m:
            return int(m.group(1) if m.groups() else m.group(0))
    m = _LEADING_WEEK.match(text)
    return int(m.group(1)) if m else None


def parse_page(html: str, url: str) -> Page:
    soup = BeautifulSoup(html, "html.parser")
    title = _clean(soup.title.get_text(" ")) if soup.title else ""

    links: list[Link] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = normalize(urljoin(url, a["href"]))
        label = a.find(class_="menu__label")
        text = _clean((label or a).get_text(" "))
        if href in seen or not text:
            continue
        seen.add(href)
        links.append(Link(href, text, _section(a), _week(a, _clean(a.get_text(" ")))))

    for tag in soup.find_all(_CHROME):
        tag.decompose()
    main = soup.find("main") or soup.body or soup
    return Page(url=url, title=title, text=html_to_text(str(main)), links=tuple(links))
