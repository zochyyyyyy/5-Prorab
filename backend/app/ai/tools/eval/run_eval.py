"""Measure extract() on the frozen simulator mailbox against hand-labelled gold.

    cd backend
    python -m app.ai.tools.eval.run_eval                       # default model, uses the cache
    python -m app.ai.tools.eval.run_eval --no-cache --runs 3   # fresh PERUN calls, 3 repetitions
    python -m app.ai.tools.eval.run_eval --model deepseek-v4.1-flash --effort low

Prints a per-mail table and a summary (precision, recall, deadline/course/points accuracy,
noise mails left empty, verified quotes, latency) and writes eval/results/<model>_<effort>.json.
The numbers are MEASURED on SIMULATED (synthetic) mails – say so wherever they are shown.
"""

import argparse
import json
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path

from app.ai.quotes import normalize

HERE = Path(__file__).resolve().parent
MAILS = HERE / "mails.json"
GOLD = HERE / "gold.json"
RESULTS = HERE / "results"


def _local(iso: str | None) -> str | None:
    """'2026-12-04T23:59:00+01:00' -> '2026-12-04T23:59' (gold uses local minutes)."""
    return iso[:16] if iso else None


def _course_ok(pred: dict, code: str | None, courses: dict) -> bool | None:
    if not code:
        return None
    pc, pn = normalize(pred.get("course_code") or ""), normalize(pred.get("course_name") or "")
    gc, gn = normalize(code), normalize(courses.get(code, ""))
    return bool((pc and pc == gc) or (pn and gn and (gn in pn or pn in gn)))


def _deadline_ok(pred: dict, gold: dict) -> bool | None:
    if "deadline_any" in gold:
        ok = _local(pred.get("deadline")) in gold["deadline_any"]
    elif "deadline" in gold:
        ok = _local(pred.get("deadline")) == gold["deadline"]
    else:
        return None
    if ok and "relative" in gold:
        ok = bool(pred.get("deadline_relative")) == gold["relative"]
    return ok


def _check(pred: dict, gold: dict, courses: dict) -> dict:
    checks = {
        "deadline": _deadline_ok(pred, gold),
        "course": _course_ok(pred, gold.get("course"), courses),
        "points": (pred.get("points_max") == gold["points_max"]) if "points_max" in gold else None,
        "uncertain": ("uncertain" in (pred.get("flags") or [])) if gold.get("uncertain") else None,
    }
    return {k: v for k, v in checks.items() if v is not None}


def score_mail(preds: list[dict], gold: dict, courses: dict) -> dict:
    """Match predicted items of one mail to its gold items. Pure function (unit-tested)."""
    free = list(range(len(preds)))
    matched = []
    for g in gold.get("expected", []):
        candidates = [i for i in free if preds[i].get("kind") in g["kind"]]
        if not candidates:
            matched.append({"gold": g, "pred": None, "checks": {}})
            continue

        def quality(i: int, g: dict = g) -> tuple:
            c = _check(preds[i], g, courses)
            return (sum(c.values()), preds[i].get("confidence") or 0)

        best = max(candidates, key=quality)
        take = candidates if g.get("multi") else [best]
        for i in take:
            free.remove(i)
        matched.append({"gold": g, "pred": preds[best], "checks": _check(preds[best], g, courses)})

    optional = gold.get("optional", [])
    false_pos = [
        preds[i] for i in free if not (optional == "any" or preds[i].get("kind") in optional)
    ]
    return {
        "expected": len(gold.get("expected", [])),
        "found": sum(1 for m in matched if m["pred"] is not None),
        "false_positives": false_pos,
        "matched": matched,
        "n_pred": len(preds),
    }


def summarize(scores: dict[str, dict], gold_mails: dict) -> dict:
    expected = sum(s["expected"] for s in scores.values())
    found = sum(s["found"] for s in scores.values())
    fps = sum(len(s["false_positives"]) for s in scores.values())
    field: dict[str, list[bool]] = {}
    for s in scores.values():
        for m in s["matched"]:
            for k, v in m["checks"].items():
                field.setdefault(k, []).append(v)
    noise = [mid for mid, g in gold_mails.items() if not g.get("expected")]
    noise_clean = sum(1 for mid in noise if not scores[mid]["false_positives"])
    return {
        "mails": len(scores),
        "expected_items": expected,
        "found_items": found,
        "false_positives": fps,
        "recall": round(found / expected, 3) if expected else None,
        "precision": round(found / (found + fps), 3) if found + fps else None,
        "field_accuracy": {k: round(sum(v) / len(v), 3) for k, v in field.items() if v},
        "noise_mails": len(noise),
        "noise_mails_clean": noise_clean,
    }


def _run_once(mails: list[dict], reference: date, workers: int, courses: list[dict]):
    from app.ai.extract import extract_mail

    def one(mail):
        t = time.perf_counter()
        items = extract_mail(
            mail, reference, mail_base_url="http://localhost:8100", courses=courses
        )
        return mail["id"], [it.to_dict() for it in items], time.perf_counter() - t

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, mails))


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate AI extraction on simulator mails")
    parser.add_argument("--model", help="PERUN_EXTRACT_MODEL override")
    parser.add_argument("--effort", help="PERUN_EXTRACT_EFFORT override (low/medium/high/none)")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--runs", type=int, default=1, help="repeat to measure stability")
    parser.add_argument("--workers", type=int, default=4, help="parallel PERUN requests")
    parser.add_argument("--only", nargs="*", help="mail ids to run, e.g. msg-001 msg-004")
    args = parser.parse_args()
    if args.model:
        os.environ["PERUN_EXTRACT_MODEL"] = args.model
    if args.effort:
        os.environ["PERUN_EXTRACT_EFFORT"] = args.effort
    if args.no_cache:
        os.environ["AI_CACHE"] = "0"

    from app.ai.client import AIConfigError, get_extract_effort, get_extract_model

    snapshot = json.loads(MAILS.read_text(encoding="utf-8"))
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    mails = [m for m in snapshot["mails"] if not args.only or m["id"] in args.only]
    gold_mails = {m["id"]: gold["mails"][m["id"]] for m in mails}
    reference = date.fromisoformat(gold["reference_date"])
    out = sys.stdout

    runs = []
    for run in range(args.runs):
        t0 = time.perf_counter()
        try:
            courses = [{"code": k, "name": v} for k, v in gold["courses"].items()]
            results = _run_once(mails, reference, args.workers, courses)
        except AIConfigError as exc:
            print(f"PERUN not configured: {exc}", file=sys.stderr)
            return 2
        wall = time.perf_counter() - t0
        preds = {mid: items for mid, items, _ in results}
        latency = [dt for _, _, dt in results]
        scores = {mid: score_mail(preds[mid], gold_mails[mid], gold["courses"]) for mid in preds}
        summary = summarize(scores, gold_mails)
        all_items = [it for items in preds.values() for it in items]
        ev = [e for it in all_items for e in it["evidence"]]
        summary.update(
            quotes_verified=round(sum(e["quote_verified"] for e in ev) / len(ev), 3)
            if ev
            else None,
            latency_mean_s=round(statistics.mean(latency), 2),
            latency_max_s=round(max(latency), 2),
            wall_s=round(wall, 1),
        )
        runs.append({"summary": summary, "scores": scores, "predictions": preds})

        out.write(f"\n=== run {run + 1}/{args.runs} ===\n")
        for mid in sorted(scores):
            s = scores[mid]
            bad = [
                f"{m['gold'].get('course', '')}:{k}"
                for m in s["matched"]
                for k, v in m["checks"].items()
                if not v
            ]
            missing = s["expected"] - s["found"]
            status = "OK" if not missing and not s["false_positives"] and not bad else "!!"
            fp = "; ".join(f"[{p['kind']}] {p['title'][:40]}" for p in s["false_positives"])
            out.write(
                f"{status} {mid} exp={s['expected']} found={s['found']} pred={s['n_pred']}"
                f"{' MISSING=' + str(missing) if missing else ''}"
                f"{' WRONG=' + ','.join(bad) if bad else ''}"
                f"{' FP=' + fp if fp else ''}  ({gold_mails[mid]['case']})\n"
            )
        out.write(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")

    model = f"{get_extract_model()}_{get_extract_effort() or 'default'}"
    RESULTS.mkdir(exist_ok=True)
    report = {
        "model": get_extract_model(),
        "effort": get_extract_effort(),
        "measured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "data": "SIMULATED mailbox (synthetic), see mails.json",
        "runs": [r["summary"] for r in runs],
        "last_run": {"scores": runs[-1]["scores"], "predictions": runs[-1]["predictions"]},
    }
    path = RESULTS / f"{model}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    out.write(f"\nsaved: {path}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
