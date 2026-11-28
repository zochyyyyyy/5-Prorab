"""Manual live test: run extract() on a real course page (URL) or a local text/HTML file.

    cd backend
    python -m app.ai.tools.try_extract https://kurzy.kpi.fei.tuke.sk/kp/pages/info.html --course KP
    python -m app.ai.tools.try_extract page.html --model deepseek-v4.1-flash --effort low --no-cache

Needs PERUN_API_KEY in the repo-root .env. URLs are fetched with app.ai.pages.fetch_page()
(school fetch policy, cached in app/ai/.cache/pages/, snapshot fallback when offline).
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from app.ai.pages import fetch_page, html_to_text


def load(target: str) -> tuple[str, str, str, str]:
    """Return (text, url, fetched_at, status) for a URL or a local file."""
    if re.match(r"https?://", target):
        page = fetch_page(target)
        return page.text, target, page.fetched_at, page.status
    path = Path(target)
    raw = path.read_text(encoding="utf-8", errors="replace")
    text = html_to_text(raw) if path.suffix.lower() in {".html", ".htm"} else raw
    return text, path.resolve().as_uri(), datetime.now().astimezone().isoformat(), "file"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("target", help="URL of a course page or a local .txt/.md/.html file")
    parser.add_argument("--course", help="course code hint, e.g. KP")
    parser.add_argument("--type", default="course_page", help="source type (default course_page)")
    parser.add_argument("--model", help="override PERUN_EXTRACT_MODEL (default gpt-oss-120b)")
    parser.add_argument("--effort", help="override PERUN_EXTRACT_EFFORT: low/medium/high/none")
    parser.add_argument("--no-cache", action="store_true", help="always call PERUN")
    parser.add_argument("--json", type=Path, help="write the items as JSON to this file")
    parser.add_argument("--show-text", action="store_true", help="print the extracted page text")
    args = parser.parse_args()

    if args.model:
        os.environ["PERUN_EXTRACT_MODEL"] = args.model
    if args.effort:
        os.environ["PERUN_EXTRACT_EFFORT"] = args.effort
    if args.no_cache:
        os.environ["AI_CACHE"] = "0"

    # imported after env overrides so the model settings and the cache see them
    from app.ai.client import AIConfigError, get_extract_effort, get_extract_model
    from app.ai.extract import extract

    text, url, fetched_at, status = load(args.target)
    print(f"source: {url} [{status}]\ntext:   {len(text)} chars, {len(text.splitlines())} lines")
    if args.show_text:
        print("-" * 80 + "\n" + text + "\n" + "-" * 80)

    source = {
        "id": f"src_{(args.course or 'page').lower()}",
        "type": args.type,
        "url": url,
        "title": text.splitlines()[0][:120] if text else None,
        "fetched_at": fetched_at,
        "course_code": args.course,
    }
    start = time.perf_counter()
    try:
        items = extract(text, source)
    except AIConfigError as exc:
        print(f"\nPERUN not configured: {exc}", file=sys.stderr)
        return 2
    elapsed = time.perf_counter() - start

    model = f"{get_extract_model()} (effort {get_extract_effort() or 'default'})"
    print(f"model:  {model}   time: {elapsed:.1f} s   items: {len(items)}\n")
    for i, it in enumerate(items, 1):
        flags = ",".join(it.flags) or "-"
        print(f"{i:>2}. [{it.kind}] {it.title}")
        print(f"    deadline: {it.deadline or '-'}   raw: {it.deadline_raw or '-'}")
        print(f"    resolved_by: {it.deadline_resolved_by}   relative: {it.deadline_relative}")
        print(f"    points_max: {it.points_max}   submit: {it.submit_where or '-'}")
        print(f"    confidence: {it.confidence}   flags: {flags}   quote: {it.quote_match}")
        print(f'    "{(it.evidence[0]["quote"] or "")[:160]}"\n')
    verified = sum(1 for it in items if it.evidence and it.evidence[0]["quote_verified"])
    print(f"quotes verified: {verified}/{len(items)}")

    if args.json:
        args.json.write_text(
            json.dumps([it.to_dict() for it in items], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"saved: {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
