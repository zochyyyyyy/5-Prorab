"""Real course pages: polite fetching, HTML -> text, snapshots as an offline demo fallback.

    cd backend
    python -m app.ai.pages https://kurzy.kpi.fei.tuke.sk/ux/index.html ...   # refresh snapshots

fetch_page() follows the fetch policy of config/school-tuke-fei.json (user agent, minimum delay
between requests to the same host). Every successful fetch is cached in .cache/pages/. If the
page cannot be fetched (Wi-Fi down, site down), the newest cached copy or the committed snapshot
in snapshots/ is returned with status "stale" – the CONTRACT.md Source status.
"""

import ipaddress
import json
import re
import socket
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.ai.deadlines import TZ
from app.core.config import get_settings
from app.core.constants import DEFAULT_REQUEST_DELAY_S, USER_AGENT
from app.scrapers.web.scope import allowed_start_url

HERE = Path(__file__).resolve().parent
CACHE_DIR = HERE / ".cache" / "pages"
SNAPSHOT_DIR = HERE / "snapshots"
DEFAULT_USER_AGENT = USER_AGENT
DEFAULT_DELAY_S = float(DEFAULT_REQUEST_DELAY_S)
MAX_BYTES = 5_000_000

EMAIL_RE = re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+")
EMAIL_PLACEHOLDER = "[e-mail]"

_BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "table"}
_SKIP = {"script", "style", "noscript", "template"}
_last_request: dict[str, float] = {}
_lock = threading.Lock()


@dataclass
class Page:
    url: str
    text: str
    fetched_at: str  # ISO 8601 with offset
    status: str  # "ok" (fetched now) | "stale" (from cache/snapshot after a failed fetch)
    error: str | None = None

    @property
    def title(self) -> str | None:
        return self.text.splitlines()[0][:120] if self.text else None


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._skip += 1
        elif tag in _BLOCK:
            self.parts.append("\n")
        elif tag in {"td", "th"}:
            self.parts.append(" | ")

    def handle_endtag(self, tag):
        if tag in _SKIP and self._skip:
            self._skip -= 1
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    lines = [re.sub(r"[ \t ]+", " ", ln).strip(" |") for ln in "".join(parser.parts).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def redact_emails(text: str) -> str:
    """Staff and student e-mail addresses are not needed for deadlines: they never reach the
    LLM, the cache or the committed snapshots (the repository is public)."""
    return EMAIL_RE.sub(EMAIL_PLACEHOLDER, text)


@lru_cache(maxsize=1)
def _profile() -> dict:
    """School profile (SCHOOL_PROFILE in app.core.config). {} when it is not available –
    callers then use defaults and snapshots/index.json."""
    try:
        return json.loads(get_settings().school_profile.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=1)
def _policy() -> tuple[str, float]:
    policy = _profile().get("fetch_policy", {})
    return (
        policy.get("user_agent") or DEFAULT_USER_AGENT,
        float(policy.get("min_seconds_between_requests_same_host") or DEFAULT_DELAY_S),
    )


def _wait_turn(host: str, delay: float) -> None:
    """Block until `delay` seconds passed since the last request to `host` (thread-safe)."""
    with _lock:
        now = time.monotonic()
        start = max(now, _last_request.get(host, -1e9) + delay)
        _last_request[host] = start
    if start > now:
        time.sleep(start - now)


def snapshot_name(url: str) -> str:
    parts = urlsplit(url)
    return re.sub(r"[^A-Za-z0-9._-]+", "_", parts.netloc + parts.path).strip("_") or "page"


def _store(page: Page, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    data = {"url": page.url, "fetched_at": page.fetched_at, "text": page.text}
    (directory / f"{snapshot_name(page.url)}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )


def load_snapshot(url: str) -> Page | None:
    """Newest local copy of a page: runtime cache first, then the committed snapshot."""
    return _load(url, CACHE_DIR) or _load(url, SNAPSHOT_DIR)


class UnsafeUrl(ValueError):
    """The URL may not be fetched (SSRF protection): wrong scheme/port/host or internal address."""


def _allowed_hosts() -> set[str]:
    """The school's course-site hosts (+ EXTRA_COURSE_HOSTS), same list the backend crawler uses."""
    return get_settings().course_hosts


def _resolve(host: str) -> list[str]:
    return [info[4][0] for info in socket.getaddrinfo(host, None)]


def check_url(url: str) -> None:
    """Refuse anything but https on 443 to an allow-listed host name that resolves only to public
    addresses – no file://, no IP literals, no localhost / 10.x / 192.168.x / 169.254.169.254
    (cloud metadata) and no host that DNS points inside the network. Raises UnsafeUrl.
    """
    reason = allowed_start_url(url, _allowed_hosts())
    if reason:
        raise UnsafeUrl(f"refused {url!r}: {reason}")
    host = urlsplit(url).hostname or ""
    try:
        addresses = _resolve(host)
    except OSError:
        return  # unknown host / offline: the request itself fails, the snapshot fallback applies
    for address in addresses:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
        if not ip.is_global:
            raise UnsafeUrl(f"refused {url!r}: {host} resolves to non-public address {ip}")


class _CheckedRedirects(HTTPRedirectHandler):
    """Every redirect target passes check_url() too (no redirect to an internal address)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = build_opener(_CheckedRedirects())


def urlopen(request: Request, timeout: float):
    return _OPENER.open(request, timeout=timeout)


def fetch_page(url: str, timeout: float = 20, offline_fallback: bool = True) -> Page:
    """Fetch a public course page politely and return its text.

    Raises only when the page cannot be fetched AND no cached/snapshot copy exists.
    The URL and every redirect pass check_url() (SSRF protection); a refused URL raises
    UnsafeUrl without any request and without falling back to a snapshot.
    """
    check_url(url)
    user_agent, delay = _policy()
    try:
        _wait_turn(urlsplit(url).netloc, delay)
        with urlopen(Request(url, headers={"User-Agent": user_agent}), timeout=timeout) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            body = resp.read(MAX_BYTES).decode(charset, errors="replace")
        text = redact_emails(html_to_text(body) if "<" in body[:2000] else body.strip())
        page = Page(url, text, datetime.now(TZ).isoformat(timespec="seconds"), "ok")
        _store(page, CACHE_DIR)
        return page
    except UnsafeUrl:
        raise  # a redirect pointed somewhere we must not go: no fallback, report it
    except Exception as exc:
        fallback = load_snapshot(url) if offline_fallback else None
        if fallback is None:
            raise
        fallback.error = f"{type(exc).__name__}: {exc}"
        return fallback


def profile_course_pages() -> list[dict]:
    """Every real course page in the school profile: [{"code", "name", "url"}] (incl. extras).

    Without a profile (backend-only Docker image) the list in snapshots/index.json is used.
    """
    profile = _profile()
    out = []
    for c in profile.get("courses", []) + profile.get("extra_real_course_pages", []):
        for url in [c.get("page"), *c.get("pages_extra", [])]:
            if url:
                out.append({"code": c.get("code"), "name": c.get("name"), "url": url})
    if out:
        return out
    try:
        return json.loads((SNAPSHOT_DIR / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


@dataclass
class PageCheck:
    """Result of re-checking one page: did its text change since the last stored copy?"""

    page: Page
    changed: bool  # text differs from the previous copy (False on the first check)
    first_seen: bool  # no previous copy existed
    fetched: bool  # a request was sent (False = previous copy was fresh enough)
    added_lines: list[str]
    removed_lines: list[str]


def _age_s(iso: str) -> float:
    try:
        return (datetime.now(TZ) - datetime.fromisoformat(iso)).total_seconds()
    except (TypeError, ValueError):
        return float("inf")


def _line_diff(old: str, new: str, limit: int = 20) -> tuple[list[str], list[str]]:
    old_lines = [ln for ln in old.splitlines() if ln.strip()]
    new_lines = [ln for ln in new.splitlines() if ln.strip()]
    old_set, new_set = set(old_lines), set(new_lines)
    added = [ln for ln in new_lines if ln not in old_set][:limit]
    removed = [ln for ln in old_lines if ln not in new_set][:limit]
    return added, removed


def check_page(url: str, max_age_s: float = 900) -> PageCheck:
    """Re-check one course page for updates.

    If the cached copy is younger than max_age_s, no request is sent (keeps Sync fast and the
    school server unloaded); otherwise the page is fetched politely and compared line by line
    with the previous copy. Offline, the previous copy is returned with status "stale".
    """
    previous = _load(url, CACHE_DIR)
    if previous and _age_s(previous.fetched_at) < max_age_s:
        fresh = Page(url, previous.text, previous.fetched_at, "ok")
        return PageCheck(fresh, False, False, False, [], [])
    baseline = previous or _load(url, SNAPSHOT_DIR)
    page = fetch_page(url)
    if page.status != "ok" or baseline is None:
        return PageCheck(page, False, baseline is None, page.status == "ok", [], [])
    added, removed = _line_diff(baseline.text, page.text)
    return PageCheck(page, page.text != baseline.text, False, True, added, removed)


def _load(url: str, directory: Path) -> Page | None:
    try:
        data = json.loads((directory / f"{snapshot_name(url)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return Page(url, data["text"], data["fetched_at"], "stale")


def main(urls: list[str]) -> int:
    """Fetch the given URLs (or all course pages in the school profile) into snapshots/."""
    if not urls:
        entries = profile_course_pages()
        urls = [p["url"] for p in entries]
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        (SNAPSHOT_DIR / "index.json").write_text(
            json.dumps(entries, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
    for url in urls:
        page = fetch_page(url, offline_fallback=False)
        _store(page, SNAPSHOT_DIR)
        print(f"{page.status} {len(page.text):>6} chars  {url}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
