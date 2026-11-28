"""Crawl one whole course site: start page first, then every page it links to (obligation pages
first). Each page is stored with its text, links, HTTP validators and the teaching week its
menu entry carries; unchanged pages cost one 304."""

import hashlib
import heapq
import logging
import sqlite3
from dataclasses import dataclass, field

from app.core import clock
from app.core.constants import CRAWL_MAX_DEPTH, CRAWL_MAX_PAGES
from app.scrapers.course_site.navigation import priority
from app.scrapers.web.fetcher import Fetcher
from app.scrapers.web.html import Link, Page, parse_page
from app.scrapers.web.scope import allowed_start_url, in_scope, normalize, site_root
from app.storage.db import loads, transaction
from app.storage.repositories import documents as documents_repo

log = logging.getLogger(__name__)


@dataclass
class CrawlStats:
    source_id: str
    fetched: int = 0
    unchanged: int = 0
    failed: int = 0
    pages: int = 0
    dead_links: int = 0
    truncated: bool = False
    errors: list[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return self.failed == 0 and not self.truncated


@dataclass(order=True)
class _Visit:
    priority: int
    order: int
    url: str = field(compare=False)
    depth: int = field(compare=False)
    week: int | None = field(compare=False, default=None)
    section: str = field(compare=False, default="")


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _stored_page(row: sqlite3.Row) -> Page:
    links = tuple(Link.from_dict(d) for d in loads(row["links"], []))
    return Page(url=row["url"], title=row["title"], text=row["text"], links=links)


def crawl_source(
    conn: sqlite3.Connection,
    source: sqlite3.Row,
    fetcher: Fetcher,
    allowed_hosts: set[str],
    max_pages: int = CRAWL_MAX_PAGES,
    max_depth: int = CRAWL_MAX_DEPTH,
) -> CrawlStats:
    sid, start = source["id"], normalize(source["url"])
    if allowed_start_url(start, allowed_hosts) is not None:
        return CrawlStats(sid, failed=1, errors=[f"{start}: not an allowed course site"])
    root = site_root(start)
    stats = CrawlStats(sid)
    queue = [_Visit(0, 0, start, 0)]
    order = 1
    seen: set[str] = {start}
    visited: set[str] = set()

    while queue and len(visited) < max_pages:
        visit = heapq.heappop(queue)
        url = visit.url
        visited.add(url)
        prev = documents_repo.get(conn, sid, url)
        result = fetcher.fetch(
            url,
            allowed=lambda u: in_scope(u, root),
            etag=prev["etag"] if prev else None,
            last_modified=prev["last_modified"] if prev else None,
        )
        now = clock.iso(clock.now())
        if result.error == "HTTP 404" and prev is None:
            stats.dead_links += 1  # a dead link on the site, not a failure of ours
            continue
        if result.status == 0:
            stats.failed += 1
            stats.errors.append(f"{url}: {result.error}")
            log.warning("crawl %s: %s", url, result.error)
            if prev is None:
                continue
            page, fetched_at = _stored_page(prev), prev["fetched_at"]
        elif result.status == 304 and prev is not None:
            stats.unchanged += 1
            page, fetched_at = _stored_page(prev), prev["fetched_at"]
        else:
            stats.fetched += 1
            page, fetched_at = parse_page(result.html or "", result.url), now

        stats.pages += 1
        with transaction(conn):
            documents_repo.save(
                conn,
                sid,
                url=url,
                title=page.title,
                text=page.text,
                content_hash=content_hash(page.text),
                links=[li.to_dict() for li in page.links],
                relevant=True,
                depth=visit.depth,
                week=visit.week,
                section=visit.section,
                etag=result.etag if result.status else (prev["etag"] if prev else None),
                last_modified=result.last_modified
                if result.status
                else (prev["last_modified"] if prev else None),
                fetched_at=fetched_at,
                checked_at=now,
            )
        if visit.depth >= max_depth:
            continue
        for link in page.links:
            rank, target = priority(link), normalize(link.url)  # stored links may predate it
            if rank is None or target in seen or not in_scope(target, root):
                continue
            seen.add(target)
            heapq.heappush(
                queue, _Visit(rank, order, target, visit.depth + 1, link.week, link.section)
            )
            order += 1

    stats.truncated = bool(queue) and len(visited) >= max_pages
    if stats.complete:
        with transaction(conn):
            documents_repo.forget_unvisited(conn, sid, visited)
    log.info(
        "crawl %s: %d pages (%d fetched, %d unchanged, %d failed)",
        sid,
        stats.pages,
        stats.fetched,
        stats.unchanged,
        stats.failed,
    )
    return stats
