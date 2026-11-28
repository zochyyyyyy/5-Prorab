"""Which URLs belong to one course site: same scheme and host, under the directory of the start
page. Compared on parsed parts, never on raw string prefixes."""

import ipaddress
from dataclasses import dataclass
from urllib.parse import urldefrag, urlsplit


@dataclass(frozen=True)
class SiteRoot:
    scheme: str
    host: str  # lowercase, includes a non-default port
    path: str  # directory, always ends with "/"

    def __str__(self) -> str:
        return f"{self.scheme}://{self.host}{self.path}"


def _host(netloc: str) -> str:
    return netloc.rsplit("@", 1)[-1].lower()


def site_root(start_url: str) -> SiteRoot:
    """https://kurzy.kpi.fei.tuke.sk/ux/index.html -> https://kurzy.kpi.fei.tuke.sk/ux/"""
    parts = urlsplit(urldefrag(start_url)[0])
    path = parts.path or "/"
    if not path.endswith("/"):
        path = path.rsplit("/", 1)[0] + "/"
    return SiteRoot(parts.scheme.lower(), _host(parts.netloc), path)


def normalize(url: str) -> str:
    """No fragment; a directory URL means its index.html (static course sites), so "ux/" and
    "ux/index.html" are one page."""
    url = urldefrag(url)[0]
    return url + "index.html" if url.endswith("/") else url


def in_scope(url: str, root: SiteRoot) -> bool:
    parts = urlsplit(url)
    if parts.scheme.lower() != root.scheme or parts.query or "@" in parts.netloc:
        return False
    if _host(parts.netloc) != root.host:
        return False
    path = parts.path or "/"
    if "/../" in f"{path}/" or not (path.endswith(("/", ".html", ".htm"))):
        return False
    return path.startswith(root.path)


def allowed_start_url(url: str, allowed_hosts: set[str]) -> str | None:
    """Why a URL may not become a crawl source (None = fine): https only, a named host from the
    allow-list, never an IP address (no requests to internal or metadata addresses)."""
    parts = urlsplit(url)
    if parts.scheme != "https":
        return "only https:// course pages are supported"
    if not parts.hostname or "@" in parts.netloc:
        return "invalid host"
    try:
        port = parts.port
    except ValueError:
        return "invalid port"
    if port not in (None, 443):
        return "non-default ports are not allowed"
    try:
        ipaddress.ip_address(parts.hostname)
        return "IP addresses are not allowed, use the site's host name"
    except ValueError:
        pass
    if parts.hostname.lower() not in allowed_hosts:
        return f"host not allowed: {parts.hostname} (allowed: {', '.join(sorted(allowed_hosts))})"
    return None
