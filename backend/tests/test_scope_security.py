import httpx

from app.sources.course_site import fetcher as fetcher_module
from app.sources.course_site.fetcher import Fetcher
from app.sources.course_site.scope import allowed_start_url, in_scope, site_root

HOSTS = {"kurzy.kpi.fei.tuke.sk"}


def test_root_of_a_bare_host_is_that_host_only():
    root = site_root("https://kurzy.kpi.fei.tuke.sk")
    assert str(root) == "https://kurzy.kpi.fei.tuke.sk/"
    assert in_scope("https://kurzy.kpi.fei.tuke.sk/ux/index.html", root)
    assert not in_scope("https://evil.example/x.html", root)


def test_scope_compares_parts_not_prefixes():
    root = site_root("https://kurzy.kpi.fei.tuke.sk/ux/index.html")
    assert not in_scope("https://kurzy.kpi.fei.tuke.sk.evil.example/ux/a.html", root)
    assert not in_scope("https://kurzy.kpi.fei.tuke.sk@evil.example/ux/a.html", root)
    assert not in_scope("http://kurzy.kpi.fei.tuke.sk/ux/a.html", root), "scheme must match"
    assert not in_scope("https://kurzy.kpi.fei.tuke.sk/ux/../kp/a.html", root)
    assert in_scope("https://KURZY.kpi.fei.tuke.sk/ux/a.html", root), "host is case-insensitive"


def test_start_urls_must_be_allowed_https_hosts():
    assert allowed_start_url("https://kurzy.kpi.fei.tuke.sk/kp/", HOSTS) is None
    assert "https" in allowed_start_url("http://kurzy.kpi.fei.tuke.sk/kp/", HOSTS)
    assert "IP" in allowed_start_url("https://169.254.169.254/latest/", HOSTS)
    assert "IP" in allowed_start_url("https://[::1]/x.html", HOSTS)
    assert "not allowed" in allowed_start_url("https://internal.local/x.html", HOSTS)
    assert "ports" in allowed_start_url("https://kurzy.kpi.fei.tuke.sk:8080/kp/", HOSTS)
    assert "port" in allowed_start_url("https://kurzy.kpi.fei.tuke.sk:99999/kp/", HOSTS)
    assert allowed_start_url("https://kurzy.kpi.fei.tuke.sk:443/kp/", HOSTS) is None


def test_api_rejects_sources_outside_the_allow_list(client):
    for url in ["https://localhost/x.html", "https://10.0.0.1/", "https://example.com/c/"]:
        r = client.post("/api/sources", json={"type": "course_page", "name": "X", "url": url})
        assert (r.status_code, r.json()["code"]) == (422, "url_not_allowed"), url


def test_body_is_cut_off_at_the_size_limit(monkeypatch):
    monkeypatch.setattr(fetcher_module, "MAX_BYTES", 1000)
    big = b"<html>" + b"x" * 5000

    def handler(request: httpx.Request) -> httpx.Response:
        # no Content-Length: the limit has to hold while streaming
        return httpx.Response(
            200, content=iter([big[:800], big[800:]]), headers={"content-type": "text/html"}
        )

    f = Fetcher("t", 0, transport=httpx.MockTransport(handler), sleep=lambda s: None)
    root = site_root("https://kurzy.kpi.fei.tuke.sk/ux/")
    result = f.fetch("https://kurzy.kpi.fei.tuke.sk/ux/a.html", lambda u: in_scope(u, root))
    assert result.status == 0 and result.error == "page too large"


def test_declared_length_is_rejected_before_reading(monkeypatch):
    monkeypatch.setattr(fetcher_module, "MAX_BYTES", 1000)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"<html></html>",
            headers={"content-type": "text/html", "content-length": "99999"},
        )

    f = Fetcher("t", 0, transport=httpx.MockTransport(handler), sleep=lambda s: None)
    root = site_root("https://kurzy.kpi.fei.tuke.sk/ux/")
    result = f.fetch("https://kurzy.kpi.fei.tuke.sk/ux/a.html", lambda u: in_scope(u, root))
    assert result.error == "page too large"


def test_start_url_outside_scope_is_never_requested():
    calls = []
    f = Fetcher(
        "t",
        0,
        transport=httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(200)),
        sleep=lambda s: None,
    )
    root = site_root("https://kurzy.kpi.fei.tuke.sk/ux/")
    assert f.fetch("https://evil.example/x.html", lambda u: in_scope(u, root)).status == 0
    assert calls == []
