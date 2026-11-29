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
    monkeypatch.setattr(pages, "_allowed_hosts", lambda: {"kurzy.example"})
    monkeypatch.setattr(pages, "_resolve", lambda host: ["147.232.1.1"])  # a public address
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


def test_fetch_page_redacts_emails(dirs, monkeypatch):
    html = (
        "<p>Cvičiaci: Ing. Ján Novák, email: jan.novak@example.com</p>"
        "<p>Bc. J. K. j.k@student.example.com</p>"
    )
    monkeypatch.setattr(pages, "urlopen", lambda req, timeout: FakeResponse(html))
    page = pages.fetch_page("https://kurzy.example/dbs/index.html")
    assert "@" not in page.text
    assert "Ing. Ján Novák, email: [e-mail]" in page.text


def test_fetch_page_refuses_non_http_urls(dirs):
    with pytest.raises(ValueError):
        pages.fetch_page("file:///etc/passwd")


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "http://kurzy.example/ux/index.html",  # https only
        "https://kurzy.example:8443/ux/",  # non-default port
        "https://169.254.169.254/latest/meta-data/",  # IP literal (cloud metadata)
        "https://127.0.0.1/admin",
        "https://user@kurzy.example/x.html",  # credentials / host confusion
        "https://evil.example/ux/index.html",  # host not on the allow-list
    ],
)
def test_ssrf_refused_without_any_request(dirs, monkeypatch, url):
    def no_request(*_a, **_k):
        raise AssertionError("no request may be sent")

    monkeypatch.setattr(pages, "urlopen", no_request)
    with pytest.raises(pages.UnsafeUrl):
        pages.fetch_page(url)


@pytest.mark.parametrize("address", ["10.10.242.56", "127.0.0.1", "169.254.169.254", "::1"])
def test_allowed_host_resolving_to_internal_address_is_refused(dirs, monkeypatch, address):
    monkeypatch.setattr(pages, "_resolve", lambda host: [address])
    with pytest.raises(pages.UnsafeUrl, match="non-public"):
        pages.check_url("https://kurzy.example/ux/index.html")


def test_redirect_to_internal_address_is_refused(dirs):
    handler = pages._CheckedRedirects()
    req = pages.Request("https://kurzy.example/ux/index.html")
    with pytest.raises(pages.UnsafeUrl):
        handler.redirect_request(req, None, 302, "Found", {}, "http://169.254.169.254/x")
    ok = handler.redirect_request(req, None, 302, "Found", {}, "https://kurzy.example/ux/a.html")
    assert ok.full_url == "https://kurzy.example/ux/a.html"


def test_unsafe_url_never_falls_back_to_a_snapshot(dirs, monkeypatch):
    url = "https://kurzy.example/ux/index.html"
    snap = dirs / "snapshots"
    snap.mkdir()
    data = {"url": url, "fetched_at": "2026-11-28T16:30:00+01:00", "text": "UX snapshot"}
    (snap / f"{pages.snapshot_name(url)}.json").write_text(json.dumps(data), encoding="utf-8")

    def redirected(*_a, **_k):
        raise pages.UnsafeUrl("redirect to an internal address")

    monkeypatch.setattr(pages, "urlopen", redirected)
    with pytest.raises(pages.UnsafeUrl):
        pages.fetch_page(url)


def test_real_school_host_is_allowed():
    assert "kurzy.kpi.fei.tuke.sk" in pages._allowed_hosts()


def test_committed_snapshots_have_no_emails():
    for path in pages.SNAPSHOT_DIR.glob("*.json"):
        assert not pages.EMAIL_RE.search(path.read_text(encoding="utf-8")), path.name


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


def _serve(monkeypatch, html_by_call: list[str], calls: list):
    def fake_urlopen(req, timeout):
        calls.append(req.full_url)
        return FakeResponse(html_by_call[min(len(calls), len(html_by_call)) - 1])

    monkeypatch.setattr(pages, "urlopen", fake_urlopen)


def test_check_page_detects_update_and_skips_fresh_copy(dirs, monkeypatch):
    url = "https://kurzy.example/dbs/index.html"
    calls: list = []
    v1 = "<p>Odovzdanie 1 – 5. týždeň</p>"
    v2 = "<p>Odovzdanie 1 – 6. týždeň</p><p>Nový oznam</p>"
    _serve(monkeypatch, [v1, v2], calls)

    first = pages.check_page(url, max_age_s=0)
    assert first.first_seen and not first.changed and first.fetched

    cached = pages.check_page(url, max_age_s=3600)  # fresh copy -> no request
    assert not cached.fetched and not cached.changed and len(calls) == 1

    second = pages.check_page(url, max_age_s=0)
    assert second.changed and second.fetched and len(calls) == 2
    assert second.added_lines == ["Odovzdanie 1 – 6. týždeň", "Nový oznam"]
    assert second.removed_lines == ["Odovzdanie 1 – 5. týždeň"]


def test_check_page_compares_with_committed_snapshot(dirs, monkeypatch):
    url = "https://kurzy.example/ux/index.html"
    snap = dirs / "snapshots"
    snap.mkdir()
    data = {"url": url, "fetched_at": "2026-11-28T16:30:00+01:00", "text": "Stará verzia"}
    (snap / f"{pages.snapshot_name(url)}.json").write_text(json.dumps(data), encoding="utf-8")
    _serve(monkeypatch, ["<p>Nová verzia</p>"], [])
    check = pages.check_page(url)
    assert check.changed and not check.first_seen
    assert check.added_lines == ["Nová verzia"] and check.removed_lines == ["Stará verzia"]


def test_profile_lists_real_course_pages():
    urls = [p["url"] for p in pages.profile_course_pages()]
    assert "https://kurzy.kpi.fei.tuke.sk/kp/pages/info.html" in urls
    assert all(u.startswith("https://") for u in urls)


def test_without_profile_pages_come_from_snapshot_index(monkeypatch):
    """Backend-only Docker image: no config/ dir, the committed index keeps refresh working."""
    monkeypatch.setattr(pages, "_profile", lambda: {})
    entries = pages.profile_course_pages()
    assert {"code": "KP", "name": "Komponentové programovanie",
            "url": "https://kurzy.kpi.fei.tuke.sk/kp/pages/info.html"} in entries  # fmt: skip
    for e in entries:
        assert (pages.SNAPSHOT_DIR / f"{pages.snapshot_name(e['url'])}.json").is_file()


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
