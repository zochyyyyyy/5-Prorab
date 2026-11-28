"""Crawling of public course sites (course_page sources)."""

from app.core import clock
from app.core.config import Settings
from app.core.constants import DEFAULT_REQUEST_DELAY_S, USER_AGENT
from app.scrapers.course_site.crawler import CrawlStats, crawl_source
from app.scrapers.web.fetcher import Fetcher
from app.storage.db import connect
from app.storage.repositories import documents as documents_repo
from app.storage.repositories import sources as sources_repo


def make_fetcher(settings: Settings) -> Fetcher:
    policy = settings.fetch_policy
    delay = policy.get("min_seconds_between_requests_same_host") or DEFAULT_REQUEST_DELAY_S
    return Fetcher(user_agent=policy.get("user_agent") or USER_AGENT, min_interval_s=float(delay))


def crawl_all(
    settings: Settings, source_ids: list[str] | None = None, fetcher: Fetcher | None = None
) -> list[CrawlStats]:
    """Crawl every course_page source and record the outcome on the source itself."""
    own_fetcher = fetcher is None
    fetcher = fetcher or make_fetcher(settings)
    conn = connect(settings.database_path)
    out = []
    try:
        for source in sources_repo.rows(conn, source_ids):
            if source["type"] != "course_page":
                continue
            stats = crawl_source(conn, source, fetcher, settings.course_hosts)
            has_pages = bool(documents_repo.relevant(conn, source["id"]))
            if stats.failed and not has_pages:
                status, synced = "error", None
            elif stats.failed:
                status, synced = "stale", None
            else:
                status, synced = "ok", clock.iso(clock.now())
            error = "; ".join(stats.errors[:3]) or None
            sources_repo.set_status(conn, source["id"], status, error, synced)
            out.append(stats)
    finally:
        conn.close()
        if own_fetcher:
            fetcher.close()
    return out
