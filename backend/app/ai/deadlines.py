"""Deadline helpers: parse absolute dates, detect relative ones ("by the next lab").

Relative deadlines are NOT resolved here; the backend resolves them from the timetable.
We only detect them so the item can be flagged and routed there.
"""

import re
from datetime import date, datetime, time, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _last_sunday(year: int, month: int) -> datetime:
    d = datetime(year, month + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() + 1) % 7)


class _CentralEurope(tzinfo):
    """Europe/Bratislava without tzdata (Windows): CET, CEST from last Sun Mar to last Sun Oct."""

    def utcoffset(self, dt):
        return timedelta(hours=1) + self.dst(dt)

    def dst(self, dt):
        if dt is None:
            return timedelta(0)
        naive = dt.replace(tzinfo=None)
        start = _last_sunday(naive.year, 3).replace(hour=2)
        end = _last_sunday(naive.year, 10).replace(hour=3)
        return timedelta(hours=1) if start <= naive < end else timedelta(0)

    def fromutc(self, dt):
        utc = dt.replace(tzinfo=None)
        start = _last_sunday(utc.year, 3).replace(hour=1)
        end = _last_sunday(utc.year, 10).replace(hour=1)
        offset = timedelta(hours=2) if start <= utc < end else timedelta(hours=1)
        return (utc + offset).replace(tzinfo=self)

    def tzname(self, dt):
        return "CEST" if self.dst(dt) else "CET"


try:
    TZ: tzinfo = ZoneInfo("Europe/Bratislava")
except ZoneInfoNotFoundError:  # no tzdata package / system zoneinfo
    TZ = _CentralEurope()
DEFAULT_TIME = time(23, 59)

_RELATIVE_PATTERNS = [
    # Slovak
    r"\bdo\s+(?:najbli[zž]\S*|nasleduj\S*|bud[uú]c\S*|ďal[sš]\S*|dal[sš]\S*)\s+"
    r"(?:cvi[cč]eni\S*|predn[aá][sš]k\S*|semin[aá]r\S*|hodin\S*|labor\S*|t[yý][zž]d\S*)",
    r"\bna\s+(?:najbli[zž]\S*|nasleduj\S*|bud[uú]c\S*|ďal[sš]\S*|dal[sš]\S*)\s+"
    r"(?:cvi[cč]eni\S*|predn[aá][sš]k\S*|semin[aá]r\S*|hodin\S*|labor\S*)",
    r"\bdo\s+konca\s+(?:semestra|t[yý][zž]d\S*|mesiaca)",
    r"\b(?:bud[uú]ci|nasleduj[uú]ci)\s+t[yý][zž]de[nň]\b",
    r"\bdo\s+\d+\s+(?:dn[ií]|t[yý][zž]d\S*)\b",
    # semester week numbers ("6. týždeň", "v 10. týždni") -> resolved from the semester calendar
    r"\b\d{1,2}\.\s*(?:t[yý][zž]de[nň]|t[yý][zž]d[nň]\S*)",
    r"\bweek\s+\d{1,2}\b",
    # English
    r"\b(?:by|before|at|until)\s+(?:the\s+)?(?:next|following|upcoming)\s+"
    r"(?:lab|lecture|seminar|class|session|week|exercise)\b",
    r"\b(?:by|before)\s+(?:the\s+)?end\s+of\s+(?:the\s+)?(?:semester|term|week|month)\b",
    r"\bwithin\s+\d+\s+(?:days?|weeks?)\b",
]
_RELATIVE_RE = re.compile("|".join(_RELATIVE_PATTERNS), re.IGNORECASE)

# 5.12.2026, 5. 12. 2026, 05.12., optional time 23:59 / 23.59 / 9:00
_SK_DATE_RE = re.compile(
    r"(?P<d>\d{1,2})\.\s*(?P<m>\d{1,2})\.\s*(?P<y>\d{4})?"
    r"(?:[\s,]*(?:o|at|do)?\s*(?P<H>\d{1,2})[:.](?P<M>\d{2}))?"
)


def is_relative(text: str | None) -> bool:
    return bool(text and _RELATIVE_RE.search(text))


def parse_deadline(value: str | None, reference: date | None = None) -> str | None:
    """Return an ISO 8601 datetime with Europe/Bratislava offset, or None if unparseable.

    Accepts ISO strings (date or datetime) and Slovak "d.m.yyyy [HH:MM]" forms. A date without a
    year takes the reference year (or the next one if that date already passed).
    """
    if not value or not isinstance(value, str):
        return None
    value = value.strip()
    reference = reference or datetime.now(TZ).date()

    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        dt = None
    if dt is not None:
        if len(value) <= 10:  # date only
            dt = datetime.combine(dt.date(), DEFAULT_TIME)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ)
        return dt.astimezone(TZ).isoformat()

    m = _SK_DATE_RE.search(value)
    if not m:
        return None
    day, month = int(m["d"]), int(m["m"])
    year = int(m["y"]) if m["y"] else reference.year
    hour = int(m["H"]) if m["H"] else DEFAULT_TIME.hour
    minute = int(m["M"]) if m["M"] else DEFAULT_TIME.minute
    try:
        dt = datetime(year, month, day, hour, minute, tzinfo=TZ)
    except ValueError:
        return None
    if not m["y"] and dt.date() < reference:
        dt = dt.replace(year=year + 1)
    return dt.isoformat()
