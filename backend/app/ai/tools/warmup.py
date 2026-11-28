"""Warm the AI cache before a demo, so Sync hardly calls PERUN while the jury watches.

    cd backend
    python -m app.ai.tools.warmup                          # simulator at SIM_BASE_URL / :8100
    python -m app.ai.tools.warmup --max-age 0              # also re-fetch every course page now
    docker compose exec backend python -m app.ai.tools.warmup --sim http://simulator:8100

Runs exactly what a sync runs (all course pages + every simulator mail, same courses, same
prompts), so the results land in the same cache entries (app/ai/.cache/). Prints how many
items were found, which sources failed and how long it took; a second run should take ~0 s.
"""

import argparse
import json
import sys
import time
from urllib.request import urlopen

from app.ai.client import AIConfigError
from app.ai.extract import extract_mails
from app.ai.refresh import refresh_course_pages
from app.core.config import get_settings


def _get(base: str, path: str):
    with urlopen(base.rstrip("/") + path, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def warm(sim_base: str | None, max_age_s: float = 900) -> dict:
    """Warm pages and mails; returns counts and errors (never raises on PERUN outages)."""
    report: dict = {"pages": 0, "page_items": 0, "mails": 0, "mail_items": 0, "errors": []}
    courses = None
    messages: list[dict] = []
    if sim_base:
        try:
            courses = [
                {"code": e["course_code"], "name": e["course_name"]}
                for e in _get(sim_base, "/mais/api/enrollments")
            ]
            messages = _get(sim_base, "/mail/api/messages")
        except OSError as exc:
            report["errors"].append({"source": "simulator", "error": f"{sim_base}: {exc}"})

    for r in refresh_course_pages(courses=courses, max_age_s=max_age_s):
        report["pages"] += 1
        report["page_items"] += len(r["items"])
        if r["status"] == "error":
            report["errors"].append({"source": r["url"], "error": r["error"]})

    if messages:
        result = extract_mails(messages, mail_base_url=sim_base, courses=courses)
        report["mails"] = len(messages)
        report["mail_items"] = len(result["items"])
        report["errors"] += [{"source": e["id"], "error": e["error"]} for e in result["errors"]]
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Warm the AI cache before a demo")
    parser.add_argument("--sim", default=get_settings().sim_base_url)
    parser.add_argument("--no-sim", action="store_true", help="course pages only")
    parser.add_argument("--max-age", type=float, default=900, help="page copy freshness, s")
    args = parser.parse_args()
    start = time.perf_counter()
    try:
        report = warm(None if args.no_sim else args.sim, args.max_age)
    except AIConfigError as exc:
        print(f"PERUN not configured: {exc}", file=sys.stderr)
        return 2
    took = time.perf_counter() - start
    out = sys.stdout.buffer
    out.write(
        (
            f"pages {report['pages']} -> {report['page_items']} items, "
            f"mails {report['mails']} -> {report['mail_items']} items, "
            f"errors {len(report['errors'])}, took {took:.1f} s\n"
        ).encode()
    )
    for e in report["errors"]:
        out.write(f"  error {e['source']}: {e['error'][:160]}\n".encode())
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
