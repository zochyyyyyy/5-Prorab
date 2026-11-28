from contextlib import closing

import httpx
import pytest

from app.scrapers.course_site import crawl_all
from app.scrapers.course_site.navigation import is_weekly_lab, priority
from app.scrapers.web.fetcher import Fetcher
from app.scrapers.web.html import parse_page
from app.scrapers.web.scope import in_scope, site_root
from app.storage.db import connect
from app.storage.repositories import documents as documents_repo
from app.storage.repositories import sources as sources_repo
from tests.scrapers.ux_site import ROOT, UxSite, fixture_html

INDEX = ROOT + "index.html"
SITE = site_root(INDEX)


class FakeTime:
    def __init__(self):
        self.t = 1000.0
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.t += seconds


def fetcher_for(site: UxSite, interval: float = 10) -> tuple[Fetcher, FakeTime]:
    fake = FakeTime()
    f = Fetcher(
        "test-agent",
        interval,
        transport=site.transport(),
        sleep=fake.sleep,
        monotonic=fake.monotonic,
    )
    return f, fake


def test_scope():
    root = site_root(INDEX)
    assert str(root) == ROOT
    assert in_scope(ROOT + "labs/09.html", root)
    assert not in_scope("https://kurzy.kpi.fei.tuke.sk/kp/index.html", root)
    assert not in_scope("https://moodle.fei.tuke.sk/course/view.php?id=98", root)
    assert not in_scope(ROOT + "styles/common.js", root)


def test_parse_index_menu():
    page = parse_page(fixture_html("index.html"), INDEX)
    links = {li.url: li for li in page.links}
    lab = links[ROOT + "labs/09.html"]
    assert (lab.section, lab.week, lab.text) == ("Cvičenia", 9, "Finálny prototyp v Reacte")
    second = links[ROOT + "assignments/bp-2-prototyp.html"]
    assert second.section == "Zadania" and "2. odovzdávka" in second.text
    assert links[ROOT + "lectures/09-web.html"].section == "Prednášky"
    assert "Mini-videá a tutoriály" not in page.text, "the menu is not part of the page text"


def test_parse_assignment_page_text():
    page = parse_page(
        fixture_html("assignments/bp-1-figjam.html"), ROOT + "assignments/bp-1-figjam.html"
    )
    assert "Termín: pred začatím 6. cvičenia" in page.text
    assert "1. odovzdávka" in page.title


def test_follow_everything_but_lectures_obligations_first():
    page = parse_page(fixture_html("index.html"), INDEX)
    ranks = {li.url[len(ROOT) :]: priority(li) for li in page.links if in_scope(li.url, SITE)}
    assert ranks["assignments/bp-3-html.html"] == 1
    assert ranks["labs/12.html"] == 1, "'Odovzdanie finálneho projektu' is an obligation"
    assert ranks["labs/03.html"] == 2, "every lab is crawled, the week decides later"
    assert ranks["lectures/09-web.html"] is None
    assert is_weekly_lab("Cvičenia", ROOT + "labs/03.html")
    assert not is_weekly_lab("Zadania", ROOT + "assignments/bp.html")


def test_fetcher_waits_between_requests_and_sends_validators():
    site = UxSite()
    fetcher, fake = fetcher_for(site)
    allowed = lambda u: in_scope(u, SITE)  # noqa: E731
    first = fetcher.fetch(INDEX, allowed)
    second = fetcher.fetch(ROOT + "labs/09.html", allowed, last_modified=first.last_modified)
    assert first.status == 200 and second.status == 304
    assert fake.slept == [10]


def test_fetcher_rejects_redirect_outside_scope_and_non_html():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("away.html"):
            return httpx.Response(302, headers={"location": "https://evil.example/x.html"})
        return httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})

    fake = FakeTime()
    f = Fetcher(
        "t", 0, transport=httpx.MockTransport(handler), sleep=fake.sleep, monotonic=fake.monotonic
    )
    allowed = lambda u: in_scope(u, SITE)  # noqa: E731
    assert "outside" in f.fetch(ROOT + "away.html", allowed).error
    assert "not an HTML page" in f.fetch(ROOT + "doc.html", allowed).error


@pytest.fixture
def crawl(client, settings):
    site = UxSite()

    def run():
        fetcher, _ = fetcher_for(site, interval=0)
        return crawl_all(settings, fetcher=fetcher)

    return site, run


def test_crawl_ux_site(crawl, settings):
    site, run = crawl
    [stats] = run()
    assert stats.failed == 0 and stats.complete
    visited = set(site.paths())
    assert {
        "index.html",
        "assignments/bp.html",
        "assignments/bp-1-figjam.html",
        "assignments/bp-2-prototyp.html",
        "assignments/bp-3-html.html",
        "labs/09.html",
        "labs/12.html",
    } <= visited
    assert {f"labs/0{n}.html" for n in range(1, 10)} <= visited, "all published labs"
    assert not any(p.startswith("lectures/") for p in visited)

    with closing(connect(settings.database_path)) as conn:
        docs = {r["url"][len(ROOT) :]: r for r in documents_repo.relevant(conn, "src_ux")}
        source = sources_repo.get(conn, "src_ux")
    assert (docs["labs/09.html"]["week"], docs["labs/09.html"]["section"]) == (9, "Cvičenia")
    assert docs["assignments/bp-2-prototyp.html"]["section"] == "Zadania"
    assert docs["index.html"]["week"] is None
    assert source["status"] == "ok" and source["last_synced_at"]


def test_second_crawl_only_revalidates(crawl):
    site, run = crawl
    run()
    site.requests.clear()
    [stats] = run()
    assert stats.fetched == 0 and stats.unchanged == len(site.requests) > 0
