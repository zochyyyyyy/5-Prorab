"""The saved real UX pages served by an httpx MockTransport, like the real site
(Last-Modified + 304 on If-Modified-Since). Pages that were not saved get a short stub."""

from pathlib import Path

import httpx

FIXTURES = Path(__file__).parents[1] / "fixtures" / "ux"
ROOT = "https://kurzy.kpi.fei.tuke.sk/ux/"
LAST_MODIFIED = "Mon, 16 Nov 2026 09:24:24 GMT"


def fixture_html(path: str) -> str:
    return (FIXTURES / path.replace("/", "__")).read_text(encoding="utf-8")


class UxSite:
    def __init__(self, overrides: dict[str, str] | None = None):
        self.requests: list[httpx.Request] = []
        self.overrides = overrides or {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        if not url.startswith(ROOT):
            return httpx.Response(404)
        path = url[len(ROOT) :]
        headers = {"content-type": "text/html; charset=utf-8", "last-modified": LAST_MODIFIED}
        if path in self.overrides:
            return httpx.Response(200, text=self.overrides[path], headers=headers)
        if request.headers.get("if-modified-since") == LAST_MODIFIED:
            return httpx.Response(304, headers=headers)
        file = FIXTURES / path.replace("/", "__")
        if file.exists():
            return httpx.Response(200, content=file.read_bytes(), headers=headers)
        stub = f"<html><head><title>{path}</title></head><body><p>Obsah {path}</p></body></html>"
        return httpx.Response(200, text=stub, headers=headers)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)

    def paths(self) -> list[str]:
        return [str(r.url)[len(ROOT) :] for r in self.requests]
