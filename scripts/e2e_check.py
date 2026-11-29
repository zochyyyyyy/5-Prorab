"""End-to-end check of the running EasySchool stack (simulator + backend), stdlib only.

Run it before every demo, with the stack already started (run.ps1 / run.sh / docker compose):

    python scripts/e2e_check.py                      # read-only checks + one sync
    python scripts/e2e_check.py --live-change        # also rehearses the live deadline change

Exit code 0 = every check PASS (SKIP is allowed), 1 = at least one FAIL.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

RESULTS: list[tuple[str, str, str]] = []
OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def env_value(key: str, default: str) -> str:
    """The admin account the backend creates on start: environment first, then the repo's .env."""
    if os.environ.get(key):
        return os.environ[key]
    env_file = Path(__file__).resolve().parent.parent / ".env"
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() == key and value.strip():
                return value.strip()
    except OSError:
        pass
    return default


def record(status: str, name: str, detail: str = "") -> None:
    RESULTS.append((status, name, detail))
    print(f"[{status:4}] {name}{' – ' + detail if detail else ''}", flush=True)


def call(method: str, url: str, body: dict | None = None, timeout: float = 300) -> tuple[int, dict | str, str]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            ctype = resp.headers.get("Content-Type", "")
            return resp.status, (json.loads(raw) if "json" in ctype else raw), ctype
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace"), ""
    except (urllib.error.URLError, TimeoutError) as exc:
        return 0, str(exc), ""


def this_week() -> tuple[date, date]:
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    if today.weekday() >= 5:  # weekend: the student looks at the coming week
        monday += timedelta(days=7)
    return monday, monday + timedelta(days=6)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000/api")
    ap.add_argument("--sim", default="http://localhost:8100")
    ap.add_argument("--live-change", action="store_true", help="run the move-deadline scenario")
    ap.add_argument("--email", default=env_value("ADMIN_EMAIL", "admin"), help="default: ADMIN_EMAIL from .env")
    ap.add_argument("--password", default=env_value("ADMIN_PASSWORD", "admin"), help="default: ADMIN_PASSWORD from .env")
    args = ap.parse_args()

    status, body, _ = call("GET", f"{args.sim}/health", timeout=5)
    sim_ok = status == 200 and isinstance(body, dict) and body.get("status") == "ok"
    record("PASS" if sim_ok else "FAIL", "simulator /health", str(body)[:120] if not sim_ok else body.get("base_monday", ""))

    status, body, _ = call("GET", f"{args.api}/health", timeout=5)
    version = body.get("version", "0") if isinstance(body, dict) else "0"
    live = status == 200 and tuple(int(x) for x in version.split(".")[:2]) >= (0, 2)
    record(
        "PASS" if live else "FAIL",
        "backend /api/health (version >= 0.2, frontend goes live)",
        f"{version} {body if not live else ''}",
    )
    if not live:
        return summary()

    status, me, _ = call("POST", f"{args.api}/auth/login", {"email": args.email, "password": args.password})
    record("PASS" if status == 200 else "FAIL", f"log in as {args.email}", "" if status == 200 else str(me)[:160])
    if status != 200:
        return summary()
    status, _me, _ = call("PUT", f"{args.api}/portals")
    record("PASS" if status == 200 else "FAIL", "connect the simulated portals (Moodle, MAIS, mail)")
    _s, subs, _ = call("GET", f"{args.api}/subscriptions")
    # every course in the catalog: the demo story (ISI, MSP, SMART-IoT, BProj) comes from the portals
    codes = [c["code"] for c in subs.get("courses", [])] if isinstance(subs, dict) else []
    status, _subs, _ = call("PUT", f"{args.api}/subscriptions", {"courses": codes})
    record("PASS" if status == 200 and codes else "FAIL", "subscribe to every course", ", ".join(codes))

    started = time.monotonic()
    status, sync, _ = call("POST", f"{args.api}/sync", {})
    took = time.monotonic() - started
    if status != 200 or not isinstance(sync, dict):
        record("FAIL", "POST /api/sync", f"HTTP {status}: {str(sync)[:200]}")
        return summary()
    bad = [s for s in sync.get("sources", []) if s.get("status") != "ok"]
    record("PASS" if not bad else "FAIL", "sync: every source ok", ", ".join(f"{s['source_id']}={s.get('error')}" for s in bad))
    record(
        "PASS",
        "sync timing",
        f"{took:.1f} s wall, duration_ms={sync.get('duration_ms')}, tasks={sync.get('tasks_total')}, "
        f"new={sync.get('new')}, changed={sync.get('changed')}, conflicts={sync.get('conflicts')}, uncertain={sync.get('uncertain')}",
    )
    if took > 120:
        record("FAIL", "sync under the frontend timeout (120 s)", f"{took:.0f} s")

    status, sources, _ = call("GET", f"{args.api}/sources")
    types = sorted({s["type"] for s in sources.get("sources", [])}) if isinstance(sources, dict) else []
    record("PASS" if types else "FAIL", "sources configured", ", ".join(types))
    sim_types = {"moodle", "mais", "mail", "timetable"} & set(types)
    record(
        "PASS" if sim_types else "SKIP",
        "simulator sources connected (needed for the demo story)",
        ", ".join(sorted(sim_types)) or "none yet – only real course pages",
    )

    status, tasks_body, _ = call("GET", f"{args.api}/tasks")
    tasks = tasks_body.get("tasks", []) if isinstance(tasks_body, dict) else []
    record("PASS" if tasks else "FAIL", "GET /api/tasks returns tasks", f"{len(tasks)} tasks")
    evidence = [e for t in tasks for e in t.get("evidence", [])]
    verified = sum(1 for e in evidence if e.get("quote_verified"))
    malformed = [
        t["id"]
        for t in tasks
        if not t.get("course_code") or any(not e.get("quote") or not e.get("url") for e in t.get("evidence", []))
    ]
    record(
        "PASS" if evidence and verified / len(evidence) >= 0.8 else "FAIL",
        "quotes verified against the source",
        f"{verified}/{len(evidence)}",
    )
    record("PASS" if not malformed else "FAIL", "no task with empty course_code / quote / url", ", ".join(malformed[:5]))
    monday, sunday = this_week()
    week = [t for t in tasks if t.get("deadline") and monday <= datetime.fromisoformat(t["deadline"]).date() <= sunday]
    record(
        "PASS" if len(week) >= 3 else "SKIP", f"tasks due this week {monday}..{sunday}", f"{len(week)} (demo story expects ~5)"
    )
    titles = [(t.get("course_code"), (t.get("title") or "").lower()[:25], (t.get("deadline") or "")[:10]) for t in tasks]
    dupes = {x for x in titles if titles.count(x) > 1}
    record("PASS" if not dupes else "FAIL", "no duplicate tasks", str(sorted(dupes))[:150])
    conflicts = [t for t in tasks if "conflict" in t.get("flags", [])]
    record(
        "PASS" if conflicts or not sim_types else "FAIL", "conflict card present (Moodle vs teacher mail)", f"{len(conflicts)}"
    )

    status, courses, _ = call("GET", f"{args.api}/courses")
    n = len(courses.get("courses", [])) if isinstance(courses, dict) else 0
    record("PASS" if n else "FAIL", "GET /api/courses", f"{n} courses")

    status, _ics, ctype = call("GET", f"{args.api}/calendar.ics?status=confirmed")
    record(
        "PASS" if status == 200 and ctype.startswith("text/calendar") else "FAIL",
        "calendar.ics is text/calendar",
        ctype or str(status),
    )

    status, receipt, _ = call("GET", f"{args.api}/receipt")
    kinds = {i.get("kind") for i in receipt.get("items", [])} if isinstance(receipt, dict) else set()
    record(
        "PASS" if kinds and kinds <= {"measured", "estimated", "simulated"} else "FAIL",
        "receipt labels",
        ", ".join(sorted(kinds)),
    )

    if args.live_change:
        if not sim_types:
            record("SKIP", "live deadline change", "backend has no simulator sources yet")
        else:
            call("POST", f"{args.sim}/admin/api/reset", {})
            call("POST", f"{args.api}/sync", {})
            _status, before, _ = call("GET", f"{args.api}/changes")
            seen = {c.get("id") for c in before.get("changes", [])} if isinstance(before, dict) else set()
            _status, _scen, _ = call("POST", f"{args.sim}/admin/api/scenarios/move-deadline", {})
            call("POST", f"{args.api}/sync", {})
            status, changes, _ = call("GET", f"{args.api}/changes")
            new = [c for c in changes.get("changes", []) if c.get("id") not in seen] if isinstance(changes, dict) else []
            moved = [c for c in new if c.get("kind") == "deadline_changed"]
            record(
                "PASS" if len(moved) == 1 else "FAIL",
                "live deadline change: exactly one deadline_changed",
                f"{len(moved)} deadline_changed, {len(new)} changes in total: "
                + ", ".join(f"{c.get('course_code')} {c.get('kind')}" for c in new)[:150],
            )
            call("POST", f"{args.sim}/admin/api/reset", {})
    return summary()


def summary() -> int:
    fails = [r for r in RESULTS if r[0] == "FAIL"]
    print(f"\n{len(RESULTS) - len(fails)} ok/skip, {len(fails)} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
