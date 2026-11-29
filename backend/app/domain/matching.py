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


def _words(title: str) -> set[str]:
    return {w for w in fold(title).split() if len(w) >= 3 or any(c.isdigit() for c in w)}


def _numbers(words: set[str]) -> set[str]:
    return {w for w in words if any(c.isdigit() for c in w)}


def similar_title(a: str, b: str) -> bool:
    """One title is the other with a few words added or swapped ("priebežná správa" /
    "Priebežná správa o stave projektu"). Numbers must agree, so "Úloha 5.1" never meets "6.1"."""
    wa, wb = _words(a), _words(b)
    if _numbers(wa) != _numbers(wb):
        return False
    shared = wa & wb
    return len(shared) >= 2 and len(shared) >= 0.75 * min(len(wa), len(wb))


_LOOSE_GROUPS = {"work": {"work", "other"}, "other": {"work", "other"}}


def _match(
    ident: str, title: str, deadline: str | None, known: dict, deadlines: dict
) -> str | None:
    course, group, _ = ident.split("|", 2)
    prefix = f"{course}|{group}|"
    for k, t in known.items():
        if k.startswith(prefix) and "|#" not in k and same_title(t, title):
            return k
    # Looser: the same obligation told by another source (Moodle vs mail, MAIS vs mail). Only
    # when the dates cannot disagree, so a real deadline conflict is never merged away here.
    numbered = "|#" in ident
    for k, t in known.items():
        k_course, k_group, rest = k.split("|", 2)
        if k_course != course:
            continue
        dates = deadlines.get(k) or set()
        if deadline and dates and deadline not in dates:
            continue
        if group == k_group == "examreg" and not (numbered and rest.startswith("#")):
            return k  # one exam registration per course: MAIS date + the mail reminding of it
        if numbered or rest.startswith("#"):
            continue
        if k_group in _LOOSE_GROUPS.get(group, {group}) and similar_title(t, title):
            return k
    return None


def assign_identities(
    items: list[dict], existing: dict[str, str], existing_deadlines: dict | None = None
) -> list[str]:
    """items: {"course", "kind", "title", "context": [..], "deadline"?} -> identity per item.
    existing: identity -> title of tasks already stored, so a reworded title keeps its task;
    existing_deadlines: identity -> their stored deadline."""
    known = dict(existing)
    deadlines: dict[str, set[str]] = {k: {v} for k, v in (existing_deadlines or {}).items() if v}
    out = []
    for item in items:
        ident = identity(item["course"], item["kind"], item["title"], *item.get("context", []))
        deadline = item.get("deadline")
        if ident not in known and ("|#" not in ident or "|examreg|" in ident):
            ident = _match(ident, item["title"], deadline, known, deadlines) or ident
        known.setdefault(ident, item["title"])
        if deadline:
            deadlines.setdefault(ident, set()).add(deadline)
        out.append(ident)
    return out
