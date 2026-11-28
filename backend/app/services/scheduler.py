"""Background crawling: once at start, then every CRAWL_INTERVAL_S, and when a sync asks for
fresh pages. Crawling is slow on purpose (10 s between requests), so it never blocks a sync."""

import logging
import threading
import time
from collections.abc import Callable

from app.core.config import Settings
from app.scrapers.course_site import crawl_all

log = logging.getLogger(__name__)

FRESH_ENOUGH_S = 10 * 60


class CrawlScheduler:
    def __init__(self, settings: Settings, on_crawled: Callable[[list[str]], None]):
        self._settings = settings
        self._on_crawled = on_crawled
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._running = threading.Event()
        self._last_finished = 0.0
        self._thread = threading.Thread(target=self._loop, name="crawler", daemon=True)

    @property
    def running(self) -> bool:
        return self._running.is_set()

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        self._thread.join(timeout=5)

    def request(self) -> bool:
        """Ask for a crawl unless one is running or the last one is recent. True if queued."""
        if self.running or time.monotonic() - self._last_finished < FRESH_ENOUGH_S:
            return False
        self._wake.set()
        return True

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._running.set()
            try:
                stats = crawl_all(self._settings)
                self._on_crawled([s.source_id for s in stats])
            except Exception:
                log.exception("background crawl failed")
            finally:
                self._running.clear()
                self._last_finished = time.monotonic()
            self._wake.wait(timeout=self._settings.crawl_interval_s)
            self._wake.clear()
