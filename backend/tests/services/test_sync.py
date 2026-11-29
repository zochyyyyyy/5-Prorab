"""Full sync on the saved real UX pages, with a fake extractor shaped like app.ai.extract.Item."""

from contextlib import closing

import pytest

from app.ai.client import AIConfigError
from app.scrapers.course_site import crawl_all
from app.services.sync import run_sync
from app.storage.db import connect
from app.storage.repositories import sources as sources_repo
from tests.scrapers.test_course_site import fetcher_for
from tests.scrapers.ux_site import ROOT, UxSite, fixture_html

SUBMISSIONS = {
    "assignments/bp-1-figjam.html": (1, "Výskum, návrh a papierový prototyp", 6, 10),
    "assignments/bp-2-prototyp.html": (2, "Testovanie a digitálny prototyp", 10, 12),
    "assignments/bp-3-html.html": (3, "Implementovaný prototyp a reflexia", 13, 8),
}


def item(title, quote, deadline_raw, points, source, conf=0.9):
    return {
        "kind": "assignment",
        "title": title,
        "course_code": "UX",
        "course_name": None,
        "description": None,
        "deadline": None,
        "deadline_raw": deadline_raw,
        "deadline_resolved_by": "none",
        "deadline_relative": True,
        "deliverable": None,
        "submit_where": "Moodle",
        "points_max": points,
        "confidence": conf,
        "flags": [],
        "quote_match": "exact",
        "evidence": [
            {
                "source_id": source["id"],
                "source_type": "course_page",
                "url": source["url"],
                "title": source["title"],
                "quote": quote,
                "quote_verified": True,
                "fetched_at": source["fetched_at"],
            }
        ],
    }


class FakeExtractor:
    """What the model says about each page; `lab` overrides the lab number per submission."""

    def __init__(self):
        self.calls: list[str] = []
        self.lab: dict[int, int] = {}
        self.fail: Exception | None = None
        self.lab_homework = False  # labs/09 also gives homework "do budúceho cvičenia"

    def __call__(self, text, source, reference):
        if self.fail:
            raise self.fail
        path = source["url"][len(ROOT) :]
        self.calls.append(path)
        if path == "assignments/bp.html":
            return [
                item(
                    f"{n}. odovzdávka – {name}",
                    f"{wk - 1}. týždeň: {name}",
                    f"{wk - 1}. týždeň",
                    pts,
                    source,
                )
                for n, name, wk, pts in SUBMISSIONS.values()
            ]
        if path in SUBMISSIONS:
            n, name, lab, pts = SUBMISSIONS[path]
            lab = self.lab.get(n, lab)
            raw = f"pred začatím {lab}. cvičenia"
            # like the live model on bp-1: the number is only in the page title
            title = f"odovzdávka - {name}" if n == 1 else f"{n}. odovzdávka - {name}"
            return [item(title, f"Termín: {raw}", raw, pts, source)]
        if path == "labs/09.html":  # in-class exercises the live model listed anyway
            out = [
                item("Úloha 2.1 – označenie obrazoviek", "Úloha 2.1", None, None, source, 0.3),
                item("Úloha 7.2 – komponenty", "Úloha 7.2", None, None, source, 0.3),
            ]
            if self.lab_homework:
                raw = "do budúceho cvičenia"
                out.append(item("Domáca úloha – štýly", f"Štýly dokončite {raw}.", raw, 2, source))
            return out
        return []


@pytest.fixture
def env(client, settings):
    site = UxSite()
    extractor = FakeExtractor()

    def crawl():
        fetcher, _ = fetcher_for(site, interval=0)
        crawl_all(settings, fetcher=fetcher)

    def sync(s=settings):
        return run_sync(s, extractor=extractor)

    crawl()
    return site, extractor, crawl, sync


def tasks(client):
    return {t["title"][:13]: t for t in client.get("/api/tasks").json()["tasks"]}


def test_first_sync_builds_one_task_per_submission(env, client):
    _, extractor, _, sync = env
    result = sync()
    assert result["sources"][0] == {
        "source_id": "src_ux",
        "status": "ok",
        "items": 6,
        "error": None,
    }
    assert (result["tasks_total"], result["new"]) == (3, 3)

    by_title = tasks(client)
    second = by_title["2. odovzdávka"]
    assert second["deadline"] == "2026-11-23T00:00:00+01:00", "start of week 10 without lab time"
    assert second["deadline_resolved_by"] == "timetable"
    assert second["deadline_raw"] == "pred začatím 10. cvičenia"
    assert second["points_max"] == 12 and second["submit_where"] == "Moodle"
    assert {e["url"][len(ROOT) :] for e in second["evidence"]} == {
        "assignments/bp.html",
        "assignments/bp-2-prototyp.html",
    }, "overview and detail page are one task"
    assert "conflict" not in second["flags"], "a week label does not contradict the exact rule"
    assert "uncertain" in second["flags"], "unknown lab time -> verify"
    assert second["flags"][0] == "new"


def test_lab_time_makes_deadlines_exact(env, client, settings):
    _, _, _, sync = env
    sync(settings.model_copy(update={"student_labs": "UX=st 09:10"}))
    third = tasks(client)["3. odovzdávka"]
    assert third["deadline"] == "2026-12-16T09:10:00+01:00"
    assert "uncertain" not in third["flags"]


def test_unchanged_pages_are_not_extracted_again(env):
    _, extractor, crawl, sync = env
    sync()
    calls = len(extractor.calls)
    crawl()
    result = sync()
    assert len(extractor.calls) == calls
    assert (result["new"], result["changed"]) == (0, 0)


def test_teacher_moves_a_deadline(env, client):
    site, extractor, crawl, sync = env
    sync()
    site.overrides["assignments/bp-2-prototyp.html"] = fixture_html(
        "assignments/bp-2-prototyp.html"
    ).replace("pred začatím 10. cvičenia", "pred začatím 11. cvičenia")
    extractor.lab[2] = 11
    crawl()
    result = sync()
    assert result["changed"] == 1
    change = client.get("/api/changes", params={"unseen": True}).json()["changes"][0]
    assert change["kind"] == "deadline_changed"
    assert (change["old_value"], change["new_value"]) == (
        "2026-11-23T00:00:00+01:00",
        "2026-11-30T00:00:00+01:00",
    )
    assert "changed" in tasks(client)["2. odovzdávka"]["flags"]


def test_moved_deadline_sends_a_confirmed_task_back_to_review(env, client):
    site, extractor, crawl, sync = env
    sync()
    second, first = (tasks(client)[k]["id"] for k in ("2. odovzdávka", "1. odovzdávka"))
    client.patch(f"/api/tasks/{second}", json={"status": "confirmed"})
    client.patch(
        f"/api/tasks/{first}", json={"status": "confirmed", "deadline": "2026-10-28T09:10:00+01:00"}
    )
    for path, old, new, n in (
        ("assignments/bp-2-prototyp.html", "10.", "11.", 2),
        ("assignments/bp-1-figjam.html", "6.", "7.", 1),
    ):
        site.overrides[path] = fixture_html(path).replace(
            f"pred začatím {old} cvičenia", f"pred začatím {new} cvičenia"
        )
        extractor.lab[n] = int(new[:-1])
    crawl()
    sync()
    moved = client.get(f"/api/tasks/{second}").json()
    assert moved["status"] == "proposed", "only the student confirms the new deadline"
    assert "changed" in moved["flags"]
    own = client.get(f"/api/tasks/{first}").json()
    assert own["status"] == "confirmed", "the student's own deadline still stands"


def test_user_decisions_survive_a_sync(env, client):
    _, _, _, sync = env
    sync()
    tid = tasks(client)["1. odovzdávka"]["id"]
    client.patch(
        f"/api/tasks/{tid}", json={"status": "confirmed", "deadline": "2026-10-28T09:10:00+01:00"}
    )
    sync()
    task = client.get(f"/api/tasks/{tid}").json()
    assert task["status"] == "confirmed"
    assert (task["deadline"], task["deadline_resolved_by"]) == ("2026-10-28T09:10:00+01:00", "user")


def test_ai_outage_keeps_tasks_and_reports_the_source(env, client, settings):
    site, extractor, crawl, sync = env
    sync()
    site.overrides["assignments/bp-3-html.html"] = "<html><body><p>nový text</p></body></html>"
    crawl()
    extractor.fail = AIConfigError("PERUN_API_KEY is not set")
    result = sync()
    [src] = result["sources"]
    assert src["status"] == "ok" and src["error"].startswith("ai_unavailable")
    assert result["tasks_total"] == 3, "old extraction still counts"
    with closing(connect(settings.database_path)) as conn:
        assert sources_repo.get(conn, "src_ux")["status"] == "stale"


def test_submission_removed_from_site_disappears_after_two_syncs(env, client):
    site, extractor, crawl, sync = env
    sync()
    original = dict(SUBMISSIONS)
    try:
        SUBMISSIONS.pop("assignments/bp-3-html.html")
        site.overrides["assignments/bp-3-html.html"] = "<html><body><p>zrušené</p></body></html>"
        site.overrides["assignments/bp.html"] = "<html><body><p>Zadania 1 a 2</p></body></html>"
        crawl()
        sync()
        assert "3. odovzdávka" in tasks(client), "one missing sync is not enough"
        sync()
        assert "3. odovzdávka" not in tasks(client)
        kinds = [c["kind"] for c in client.get("/api/changes").json()["changes"]]
        assert "removed" in kinds
    finally:
        SUBMISSIONS.clear()
        SUBMISSIONS.update(original)


def test_next_lab_counts_from_the_page_week(env, client):
    _, extractor, _, sync = env
    extractor.lab_homework = True
    sync()
    homework = tasks(client)["Domáca úloha "]
    assert homework["deadline"] == "2026-11-23T00:00:00+01:00", "lab 9 page -> lab 10, not today+1"
    assert homework["deadline_resolved_by"] == "timetable"


def test_time_machine_hides_labs_not_published_yet(env, client, monkeypatch):
    _, extractor, _, sync = env
    extractor.lab_homework = True
    monkeypatch.setenv("APP_NOW", "2026-10-21T10:00:00+02:00")  # Wednesday of week 5
    sync()
    titles = set(tasks(client))
    assert "Domáca úloha " not in titles, "the week-9 lab is not out in week 5"
    assert {"1. odovzdávka", "2. odovzdávka", "3. odovzdávka"} <= titles, "assignments are"


def test_credit_rules_come_from_the_course_page(env, client, monkeypatch):
    from app.ai import extract as ai_extract

    def no_perun(messages):
        raise RuntimeError("PERUN is not called in tests")

    monkeypatch.setattr(ai_extract, "complete_json", no_perun)  # regex fallback
    _, _, _, sync = env
    sync()
    ux = client.get("/api/courses").json()["courses"][0]
    assert (ux["points_needed"], ux["points_max"]) == (21, 40)
    assert "21" in ux["pass_rules_text"] and ux["points_current"] is None
    assert ux["pass_status"] == "unknown", "no points without the portals"
