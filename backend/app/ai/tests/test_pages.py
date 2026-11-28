import json

import pytest

from app.ai import extract as extract_mod
from app.ai import pages

HTML = """<html><head><style>p{}</style><script>var x=1</script></head><body>
<h1>Informácie o predmete</h1><p>1. termín (6.&nbsp;týždeň), max 10 bodov</p>
<table><tr><td>6</td><td>Odovzdanie 1</td></tr></table></body></html>"""


def test_html_to_text_drops_scripts_and_keeps_rows():
    text = pages.html_to_text(HTML)
    assert "var x" not in text and "p{}" not in text
    assert "1. termín (6. týždeň), max 10 bodov" in text
    assert "6 | Odovzdanie 1" in text


@pytest.fixture
def dirs(monkeypatch, tmp_path):
    monkeypatch.setattr(pages, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(pages, "SNAPSHOT_DIR", tmp_path / "snapshots")
    monkeypatch.setattr(pages, "_policy", lambda: ("test-agent", 0.0))
    return tmp_path


class FakeResponse:
    def __init__(self, body: str):
        self._body = body.encode("utf-8")
        self.headers = type("H", (), {"get_content_charset": lambda self: "utf-8"})()

    def read(self, _n):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_fetch_page_ok_caches_text(dirs, monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout):
        seen["ua"] = req.get_header("User-agent")
        return FakeResponse(HTML)

    monkeypatch.setattr(pages, "urlopen", fake_urlopen)
    page = pages.fetch_page("https://kurzy.example/kp/info.html")
    assert page.status == "ok" and page.error is None
    assert seen["ua"] == "test-agent"
    cached = json.loads((dirs / "cache" / "kurzy.example_kp_info.html.json").read_text("utf-8"))
    assert cached["text"] == page.text


def test_fetch_page_offline_uses_snapshot(dirs, monkeypatch):
    url = "https://kurzy.example/ux/index.html"
    snap = dirs / "snapshots"
    snap.mkdir()
    data = {"url": url, "fetched_at": "2026-11-28T16:30:00+01:00", "text": "UX snapshot"}
    (snap / f"{pages.snapshot_name(url)}.json").write_text(json.dumps(data), encoding="utf-8")

    def offline(*_a, **_k):
        raise OSError("network down")

    monkeypatch.setattr(pages, "urlopen", offline)
    page = pages.fetch_page(url)
    assert page.status == "stale" and page.text == "UX snapshot"
    assert page.fetched_at == data["fetched_at"] and "network down" in page.error

    with pytest.raises(OSError):
        pages.fetch_page("https://kurzy.example/none.html")  # no snapshot -> error


def test_extract_course_page_builds_course_source(monkeypatch):
    page = pages.Page("https://k/ux", "UX – Informácie\nText", "2026-11-28T16:30:00+01:00", "ok")
    monkeypatch.setattr(pages, "fetch_page", lambda url: page)
    captured = {}

    def fake_extract(text, source, reference=None):
        captured.update(text=text, source=source)
        return []

    monkeypatch.setattr(extract_mod, "extract", fake_extract)
    assert extract_mod.extract_course_page("https://k/ux", "UX", courses=[{"code": "UX"}]) == []
    src = captured["source"]
    assert src["type"] == "course_page" and src["id"] == "src_ux" and src["course_code"] == "UX"
    assert src["title"] == "UX – Informácie" and src["fetched_at"] == page.fetched_at
    assert captured["text"] == page.text
