"""Credit ("zápočet") rules from a course page for the "Will I pass?" screen.

    rules = extract_pass_rules(text, course_code="KP")
    rules.points_needed, rules.points_max, rules.pass_rules_text   # -> CONTRACT.md Course

The model proposes the rules; code checks them: the quote must exist verbatim in the page,
the needed/max numbers must appear in that quote, needed <= max and the components must add up
to the maximum. A plain regex ("aspoň 21 zo 40") cross-checks the numbers and is the fallback
when the model fails. Anything that does not check out is flagged "uncertain".
"""

import json
import logging
import re
from dataclasses import asdict, dataclass, field

from app.ai import cache, prompts
from app.ai.client import get_extract_effort, get_extract_model
from app.ai.jsonparse import parse_json_object
from app.ai.quotes import verify_quote

log = logging.getLogger(__name__)

MAX_TEXT_CHARS = 60_000
UNCERTAIN_BELOW = 0.6
# "aspoň 21 zo 40", "min. 25 bodov z 50", "aspoň 21 z možných 40 bodov"
_NEEDED_RE = re.compile(
    r"(?:aspoň|minimálne|min\.)\s*(\d{1,3})(?:\s*bod\w*)?\s+zo?\s+(?:možných\s+)?(\d{1,3})",
    re.IGNORECASE,
)


@dataclass
class PassRules:
    points_needed: float | None
    points_max: float | None
    pass_rules_text: str | None
    components: list[dict] = field(default_factory=list)  # [{"name", "points_max"}]
    other_conditions: list[str] = field(default_factory=list)
    exam_points_max: float | None = None
    quote: str | None = None
    quote_verified: bool = False
    confidence: float = 0.5
    flags: list[str] = field(default_factory=list)  # ["uncertain"] when checks fail
    method: str = "model"  # model | regex (fallback when the model gave nothing usable)

    def to_dict(self) -> dict:
        return asdict(self)


def _num(v) -> float | None:
    try:
        n = float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return n if 0 <= n <= 1000 else None


def _numbers_in(text: str | None) -> set[float]:
    return {float(n) for n in re.findall(r"\d+(?:[.,]\d+)?", (text or "").replace(",", "."))}


def regex_rules(text: str) -> tuple[float, float, str] | None:
    """(needed, max, matched sentence) from 'aspoň X z(o) Y', the first plausible match."""
    for m in _NEEDED_RE.finditer(text):
        needed, maximum = float(m.group(1)), float(m.group(2))
        if 0 < needed <= maximum:
            start = text.rfind("\n", 0, m.start()) + 1
            end = text.find("\n", m.end())
            return needed, maximum, text[start : end if end != -1 else len(text)].strip()
    return None


def build_rules(raw: dict | None, text: str) -> PassRules | None:
    """Verify the model's rules against the text. Pure function (no I/O), unit-tested."""
    found = regex_rules(text)
    if not isinstance(raw, dict) or (
        _num(raw.get("points_needed")) is None and _num(raw.get("points_max")) is None
    ):
        if not found:
            return None
        needed, maximum, sentence = found
        return PassRules(
            points_needed=needed,
            points_max=maximum,
            pass_rules_text=sentence,
            quote=sentence,
            quote_verified=True,
            confidence=0.6,
            method="regex",
        )

    needed, maximum = _num(raw.get("points_needed")), _num(raw.get("points_max"))
    quote = (raw.get("quote") or "").strip() or None
    check = verify_quote(quote, text)
    confidence = min(1.0, max(0.0, _num(raw.get("confidence")) or 0.5)) * check.factor
    components = [
        {"name": str(c.get("name") or "").strip(), "points_max": _num(c.get("points_max"))}
        for c in raw.get("components") or []
        if isinstance(c, dict) and c.get("name")
    ]
    problems = []
    if check.match != "exact":
        problems.append("quote not verbatim")
    in_quote = _numbers_in(quote)
    if needed is not None and needed not in in_quote:
        problems.append("points_needed not in quote")
    if maximum is not None and maximum not in in_quote and maximum not in _numbers_in(text):
        problems.append("points_max not in text")
    if needed is not None and maximum is not None and needed > maximum:
        problems.append("points_needed > points_max")
    parts = [c["points_max"] for c in components]
    if parts and None not in parts and maximum is not None and abs(sum(parts) - maximum) > 0.01:
        problems.append("components do not add up")
    if found and (needed, maximum) != found[:2]:
        problems.append("differs from 'aspoň X z Y' in text")
    if problems:
        log.info("pass rules checks failed: %s", "; ".join(problems))
        confidence *= 0.6
    confidence = round(confidence, 2)
    return PassRules(
        points_needed=needed,
        points_max=maximum,
        pass_rules_text=(raw.get("pass_rules_text") or "").strip() or quote,
        components=components,
        other_conditions=[str(c).strip() for c in raw.get("other_conditions") or [] if c],
        exam_points_max=_num(raw.get("exam_points_max")),
        quote=quote,
        quote_verified=check.match == "exact",
        confidence=confidence,
        flags=["uncertain"] if problems or confidence < UNCERTAIN_BELOW else [],
    )


def extract_pass_rules(text: str, course_code: str | None = None) -> PassRules | None:
    """Credit rules of one course page, or None if the page states none."""
    from app.ai.extract import complete_json  # late import: extract imports nothing from here

    if not text or not text.strip():
        return None
    key = cache.make_key(
        prompts.PASS_RULES_VERSION,
        get_extract_model(),
        get_extract_effort() or "",
        course_code or "",
        text,
    )
    raw = cache.get(key)
    if raw is None:
        messages = [
            {"role": "system", "content": prompts.PASS_RULES_SYSTEM},
            {
                "role": "user",
                "content": prompts.PASS_RULES_USER.format(
                    course=course_code or "unknown", text=text[:MAX_TEXT_CHARS]
                ),
            },
        ]
        try:
            data = parse_json_object(complete_json(messages)) or {}
        except Exception as exc:  # PERUN down -> regex fallback below, never fail the sync
            log.warning("pass rules: model call failed (%s), using regex fallback", exc)
            return build_rules(None, text)
        raw = data.get("rules") if isinstance(data.get("rules"), dict) else {}
        cache.put(key, raw)
    return build_rules(raw or None, text)


if __name__ == "__main__":  # quick manual check on the committed snapshots
    import sys
    from pathlib import Path

    for path in sorted((Path(__file__).parent / "snapshots").glob("*.json")):
        page = json.loads(path.read_text(encoding="utf-8"))
        rules = extract_pass_rules(page["text"])
        out = rules.to_dict() if rules else None
        sys.stdout.buffer.write(
            f"\n== {path.name}\n{json.dumps(out, ensure_ascii=False, indent=1)}\n".encode()
        )
