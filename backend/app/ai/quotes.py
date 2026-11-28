"""Quote verification: does a quote returned by the model really exist in the source text?

The model is asked for verbatim quotes. We never trust that: every quote is checked in code
against the original text and the result drives the item's confidence.
"""

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

Match = Literal["exact", "normalized", "partial", "missing"]

# how much of the model's confidence survives each match level
CONFIDENCE_FACTOR: dict[Match, float] = {
    "exact": 1.0,
    "normalized": 0.95,
    "partial": 0.6,
    "missing": 0.3,
}
PARTIAL_MIN_RATIO = 0.8  # longest common block must cover this share of the quote
MIN_QUOTE_CHARS = 8

_QUOTE_CHARS = str.maketrans(
    {"„": '"', "“": '"', "”": '"', "‚": "'", "‘": "'", "’": "'", "–": "-", "—": "-", " ": " "}
)


@dataclass(frozen=True)
class QuoteCheck:
    match: Match
    factor: float
    span: tuple[int, int] | None = None  # (start, end) in the ORIGINAL text for exact matches


def normalize(text: str) -> str:
    """Lowercase, strip diacritics, unify quotes/dashes and collapse whitespace."""
    text = text.translate(_QUOTE_CHARS)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text).strip().lower()


def verify_quote(quote: str | None, source_text: str) -> QuoteCheck:
    quote = (quote or "").strip().strip('"').strip()
    if len(quote) < MIN_QUOTE_CHARS or not source_text:
        return QuoteCheck("missing", CONFIDENCE_FACTOR["missing"])

    start = source_text.find(quote)
    if start != -1:
        return QuoteCheck("exact", CONFIDENCE_FACTOR["exact"], (start, start + len(quote)))

    nq, nt = normalize(quote), normalize(source_text)
    if nq and nq in nt:
        return QuoteCheck("normalized", CONFIDENCE_FACTOR["normalized"])

    matcher = SequenceMatcher(None, nt, nq, autojunk=False)
    block = matcher.find_longest_match(0, len(nt), 0, len(nq))
    if nq and block.size / len(nq) >= PARTIAL_MIN_RATIO:
        return QuoteCheck("partial", CONFIDENCE_FACTOR["partial"])
    return QuoteCheck("missing", CONFIDENCE_FACTOR["missing"])
