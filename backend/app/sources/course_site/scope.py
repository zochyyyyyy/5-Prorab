"""Which URLs belong to one course site: same host, under the directory of the start page."""

from urllib.parse import urldefrag, urlsplit


def site_root(start_url: str) -> str:
    """https://kurzy.kpi.fei.tuke.sk/ux/index.html -> https://kurzy.kpi.fei.tuke.sk/ux/"""
    url = urldefrag(start_url)[0]
    return url if url.endswith("/") else url.rsplit("/", 1)[0] + "/"


def normalize(url: str) -> str:
    return urldefrag(url)[0]


def in_scope(url: str, root: str) -> bool:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or parts.query:
        return False
    path = parts.path
    if not (path.endswith("/") or path.endswith(".html") or path.endswith(".htm")):
        return False
    return normalize(url).startswith(root)
