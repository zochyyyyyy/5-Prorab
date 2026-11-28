"""Re-check ALL real course pages for updates and extract their obligations (no crawling).

    cd backend
    python -m app.ai.refresh                 # pages from config/school-tuke-fei.json
    python -m app.ai.refresh --max-age 0     # force a fresh request for every page

For the backend sync: refresh_course_pages() goes through every course page in the school
profile (or the given list, e.g. pages a student added via POST /api/sources), fetches each one
politely, reports whether its text changed since the last check (with the changed lines) and
returns the extracted obligations. Unchanged text hits the extraction cache, so PERUN is called
only for pages that really changed.
"""

import argparse
import sys
from datetime import date

from app.ai import pages
from app.ai.client import AIUnavailable
from app.ai.extract import Item, extract
from app.ai.pass_rules import extract_pass_rules


def refresh_course_pages(
    entries: list[dict] | None = None,
    courses: list[dict] | None = None,
    reference: date | None = None,
    max_age_s: float = 900,
    with_pass_rules: bool = True,
) -> list[dict]:
    """entries: [{"code", "name", "url", "id"?}] – default: all pages in the school profile.

    Returns one dict per page: url, course_code, source_id, status ("ok" | "stale" | "error"),
    changed, first_seen, fetched, added_lines, removed_lines, fetched_at, error, items (Item),
    pass_rules (PassRules | None – credit rules for Course.points_needed / points_max).
    A failing page never stops the others (CONTRACT.md: a failing source never fails the sync).
    """
    results = []
    for entry in entries if entries is not None else pages.profile_course_pages():
        url, code = entry["url"], entry.get("code")
        source_id = entry.get("id") or f"src_{(code or 'page').lower()}"
        result = {
            "url": url,
            "course_code": code,
            "source_id": source_id,
            "items": [],
            "pass_rules": None,
        }
        try:
            check = pages.check_page(url, max_age_s=max_age_s)
        except Exception as exc:  # offline and no stored copy
            results.append(
                result
                | {"status": "error", "changed": False, "first_seen": True, "fetched": False,
                   "added_lines": [], "removed_lines": [], "fetched_at": None,
                   "error": f"{type(exc).__name__}: {exc}"}
            )  # fmt: skip
            continue
        page = check.page
        source = {
            "id": source_id,
            "type": "course_page",
            "url": url,
            "title": page.title,
            "fetched_at": page.fetched_at,
            "course_code": code,
            "course_name": entry.get("name"),
            "courses": courses,
        }
        status, error = page.status, page.error
        try:
            items: list[Item] = extract(page.text, source, reference)
        except AIUnavailable as exc:  # PERUN down: page text is fine, extraction is not
            items, status, error = [], "error", str(exc)
        rules = extract_pass_rules(page.text, code) if with_pass_rules else None  # regex fallback
        results.append(
            result
            | {
                "status": status,
                "changed": check.changed,
                "first_seen": check.first_seen,
                "fetched": check.fetched,
                "added_lines": check.added_lines,
                "removed_lines": check.removed_lines,
                "fetched_at": page.fetched_at,
                "error": error,
                "items": items,
                "pass_rules": rules,
            }
        )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Re-check all course pages for updates")
    parser.add_argument("urls", nargs="*", help="pages to check (default: school profile)")
    parser.add_argument("--max-age", type=float, default=900, help="seconds a copy stays fresh")
    args = parser.parse_args()
    entries = [{"url": u} for u in args.urls] if args.urls else None
    out = sys.stdout.buffer
    for r in refresh_course_pages(entries, max_age_s=args.max_age):
        state = "CHANGED" if r["changed"] else "new" if r["first_seen"] else "same"
        sent = "fetched" if r["fetched"] else "cached"
        line = f"{r['status']:5} {state:7} {sent:7} {r['course_code'] or '-':6} {r['url']}\n"
        out.write(line.encode("utf-8"))
        for ln in r["added_lines"][:5]:
            out.write(f"        + {ln[:110]}\n".encode())
        for ln in r["removed_lines"][:5]:
            out.write(f"        - {ln[:110]}\n".encode())
        for it in r["items"]:
            when = it.deadline or it.deadline_raw or "?"
            out.write(f"        [{it.kind}] {it.title[:60]} @ {when}\n".encode())
        if r["pass_rules"]:
            pr = r["pass_rules"]
            rule = f"{pr.points_needed}/{pr.points_max} {pr.flags or ''} {pr.pass_rules_text}"
            out.write(f"        pass: {rule[:110]}\n".encode())
        if r["error"]:
            out.write(f"        error: {r['error']}\n".encode())
    return 0


if __name__ == "__main__":
    sys.exit(main())
