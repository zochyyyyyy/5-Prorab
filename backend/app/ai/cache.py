"""Tiny on-disk JSON cache keyed by content hash, so the same text never hits PERUN twice."""

import hashlib
import json
import logging
import os
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULT_DIR = Path(__file__).resolve().parent / ".cache"


def cache_dir() -> Path:
    return Path(os.getenv("AI_CACHE_DIR") or DEFAULT_DIR)


def enabled() -> bool:
    return os.getenv("AI_CACHE", "1") != "0"


def make_key(*parts: str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p.encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def get(key: str):
    if not enabled():
        return None
    path = cache_dir() / f"{key}.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("ignoring unreadable cache entry %s: %s", path.name, exc)
        return None


def put(key: str, value) -> None:
    if not enabled():
        return
    directory = cache_dir()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        tmp = directory / f"{key}.tmp"
        tmp.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        tmp.replace(directory / f"{key}.json")
    except OSError as exc:
        log.warning("could not write cache entry: %s", exc)
