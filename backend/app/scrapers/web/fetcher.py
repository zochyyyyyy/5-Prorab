"""Polite HTTP for public course sites: own User-Agent, minimum delay per host, conditional
requests, redirects only inside the allowed scope, size and type limits."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

from app.core.constants import FETCH_MAX_BYTES as MAX_BYTES
from app.core.constants import FETCH_MAX_REDIRECTS as MAX_REDIRECTS
from app.core.constants import FETCH_TIMEOUT_S

REDIRECTS = {301, 302, 303, 307, 308}


@dataclass(frozen=True)
class FetchResult:
    url: str
    status: int  # 200 fetched, 304 unchanged, 0 failed
    html: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    error: str | None = None


class Fetcher:
    def __init__(
        self,
        user_agent: str,
        min_interval_s: float,
        timeout_s: float = FETCH_TIMEOUT_S,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ):
        self._client = httpx.Client(
            headers={"User-Agent": user_agent},
            timeout=timeout_s,
            follow_redirects=False,
            transport=transport,
        )
        self._interval = min_interval_s
        self._sleep = sleep
        self._monotonic = monotonic
        self._next_slot: dict[str, float] = {}
        self._lock = threading.Lock()

    def close(self) -> None:
        self._client.close()

    def _wait_turn(self, host: str) -> None:
        with self._lock:
            now = self._monotonic()
            start = max(now, self._next_slot.get(host, now))
            self._next_slot[host] = start + self._interval
        if start > now:
            self._sleep(start - now)

    def fetch(
        self,
        url: str,
        allowed: Callable[[str], bool],
        etag: str | None = None,
        last_modified: str | None = None,
    ) -> FetchResult:
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        if not allowed(url):
            return FetchResult(url, 0, error="outside the course site")
        for _ in range(MAX_REDIRECTS + 1):
            self._wait_turn(urlsplit(url).netloc)
            try:
                result, target = self._get(url, headers, etag, last_modified)
            except httpx.HTTPError as exc:
                return FetchResult(url, 0, error=f"{type(exc).__name__}: {exc}")
            if target is None:
                return result
            if not allowed(target):
                return FetchResult(url, 0, error=f"redirect outside the course site: {target}")
            url = target
        return FetchResult(url, 0, error="too many redirects")

    def _get(
        self, url: str, headers: dict, etag: str | None, last_modified: str | None
    ) -> tuple[FetchResult, str | None]:
        """One request; the body is streamed and cut off at MAX_BYTES. Returns (result, None)
        or (placeholder, redirect target)."""
        with self._client.stream("GET", url, headers=headers) as resp:
            if resp.status_code == 304:
                return FetchResult(url, 304, etag=etag, last_modified=last_modified), None
            if resp.status_code in REDIRECTS:
                return FetchResult(url, 0), urljoin(url, resp.headers.get("location", ""))
            if resp.status_code != 200:
                return FetchResult(url, 0, error=f"HTTP {resp.status_code}"), None
            ctype = resp.headers.get("content-type", "")
            if "html" not in ctype:
                return FetchResult(url, 0, error=f"not an HTML page ({ctype or 'no type'})"), None
            declared = resp.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > MAX_BYTES:
                return FetchResult(url, 0, error="page too large"), None
            body = bytearray()
            for chunk in resp.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    return FetchResult(url, 0, error="page too large"), None
            html = bytes(body).decode(resp.encoding or "utf-8", errors="replace")
            return (
                FetchResult(
                    url,
                    200,
                    html=html,
                    etag=resp.headers.get("etag"),
                    last_modified=resp.headers.get("last-modified"),
                ),
                None,
            )
