"""Is this the same obligation? The same submission shows up on the course overview, on its own
page and in a lab page, each time worded a little differently. The number of the submission
("2. odovzdávka", "Zadanie časť 2", "druhej odovzdávky") is the strongest signal; without one,
titles must be nearly the same. When unsure, items stay separate: a duplicate the student can
dismiss is better than a merged-away deadline."""

import re
import unicodedata
from difflib import SequenceMatcher

KIND_GROUP = {
    "assignment": "work",
    "project": "work",
    "test": "test",
    "exam": "exam",
    "exam_registration": "examreg",
    "other": "other",
}
_UNIT = (
    r"odovzd\w*|zadani\w*|etap\w*|[cč]as[tť]\w*|part|test\w*|p[ií]somk\w*|projekt\w*|term[ií]n\w*"
)
_NUM_BEFORE = re.compile(rf"\b(\d{{1,2}})\.\s*(?:{_UNIT})", re.I)
_NUM_AFTER = re.compile(rf"\b(?:{_UNIT})\s*(?:[cč]\.\s*|n\.\s*|#\s*)?(\d{{1,2}})\b", re.I)
_ORDINAL_WORDS = {
    "prv": 1,
    "druh": 2,
    "tret": 3,
    "stvrt": 4,
    "piat": 5,
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
}
_WORD_BEFORE = re.compile(
    rf"\b(prv|druh|tret|stvrt|piat|first|second|third|fourth)\w*\s+(?:{_UNIT})", re.I
)
SAME_TITLE = 0.85


def fold(text: str) -> str:
    """lowercase, no diacritics, only letters/digits and single spaces"""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def ordinal(*texts: str) -> int | None:
    """The submission number, looked up in the title first, then in the other texts."""
    for text in texts:
        if not text:
            continue
        if m := _NUM_BEFORE.search(text) or _NUM_AFTER.search(text):
            return int(m.group(1))
        if m := _WORD_BEFORE.search(fold(text)):
            return _ORDINAL_WORDS[m.group(1).lower()]
    return None


def identity(course: str, kind: str, title: str, *context: str) -> str:
    group = KIND_GROUP.get(kind, "other")
    number = ordinal(title, *context)
    if number is not None:
        return f"{course}|{group}|#{number}"
    return f"{course}|{group}|{fold(title)}"


def same_title(a: str, b: str) -> bool:
    return SequenceMatcher(None, fold(a), fold(b)).ratio() >= SAME_TITLE


def assign_identities(items: list[dict], existing: dict[str, str]) -> list[str]:
    """items: {"course", "kind", "title", "context": [..]} -> identity per item.
    existing: identity -> title of tasks already stored, so a reworded title keeps its task."""
    known = dict(existing)
    out = []
    for item in items:
        ident = identity(item["course"], item["kind"], item["title"], *item.get("context", []))
        if "|#" not in ident and ident not in known:
            prefix = ident.rsplit("|", 1)[0] + "|"
            match = next(
                (
                    k
                    for k, t in known.items()
                    if k.startswith(prefix) and "|#" not in k and same_title(t, item["title"])
                ),
                None,
            )
            ident = match or ident
        known.setdefault(ident, item["title"])
        out.append(ident)
    return out
