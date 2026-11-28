"""Hassle Receipt: numbers measured by the team (config/receipt.json) + numbers this instance
counts itself. Nothing is invented: without the file only the counted numbers are shown."""

import json
import logging
import os
from pathlib import Path

from app.config import REPO_ROOT

log = logging.getLogger(__name__)

KINDS = {"measured", "estimated", "simulated"}


def receipt_file() -> Path:
    return Path(os.getenv("RECEIPT_FILE") or REPO_ROOT / "config" / "receipt.json")


def _file_items(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        log.warning("ignoring unreadable receipt file %s: %s", path, exc)
        return []
    items = data.get("items") if isinstance(data, dict) else None
    return [
        i
        for i in items or []
        if isinstance(i, dict)
        and i.get("kind") in KINDS
        and isinstance(i.get("value"), int | float)
    ]


def build_receipt(
    app_name: str, last_sync: dict | None, sources: list[dict], pages: int, tasks: list[dict]
) -> dict:
    items = _file_items(receipt_file())
    counted = []
    if last_sync:
        seconds = round(last_sync["duration_ms"] / 1000, 1)
        counted.append(
            {"label": f"{app_name} sync", "value": seconds, "unit": "s", "kind": "measured"}
        )
    counted.append(
        {
            "label": "Sources checked automatically",
            "value": sum(s["status"] != "error" for s in sources),
            "unit": "sources",
            "kind": "measured",
        }
    )
    counted.append(
        {
            "label": "Course pages read automatically",
            "value": pages,
            "unit": "pages",
            "kind": "measured",
        }
    )
    in_calendar = sum(1 for t in tasks if t["status"] == "confirmed" and t["deadline"])
    counted.append(
        {
            "label": "Re-typing into calendar avoided",
            "value": in_calendar,
            "unit": "entries",
            "kind": "measured",
        }
    )
    taken = {i.get("label") for i in items}
    return {
        "items": [{k: i[k] for k in ("label", "value", "unit", "kind")} for i in items]
        + [c for c in counted if c["label"] not in taken]
    }
