"""Turn how a deadline is written into a moment in time.

Course pages rarely give dates. They say "Termín: pred začatím 6. cvičenia", "do konca
12. týždňa" or just "5. týždeň". The semester calendar (and, when the student set it, the
time of their lab) turns those into datetimes. Each result carries how specific the statement
was, so a precise "before lab 6" from the assignment page outranks a "week 5" label from the
overview instead of creating a fake conflict.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.core import clock
from app.domain.semester import Semester

END_OF_DAY = time(23, 59)

# specificity: 3 exact date, 2 rule tied to a lab or a week end, 1 bare week label, 0 nothing
EXACT, RULE, WEEK_LABEL, NOTHING = 3, 2, 1, 0

_LAB = r"cvi[cč]eni\w*"
_BEFORE = r"(?:pred\s+(?:za[cč]iatkom|za[cč]at[ií]m)\s+|pred\s+|do\s+|na\s+)"
_NUMBERED_LAB = re.compile(rf"{_BEFORE}(\d{{1,2}})\.\s*{_LAB}", re.I)
_NEXT_LAB = re.compile(
    rf"{_BEFORE}(?:nasleduj\w*|bud[uú]c\w*|ďal[sš]\w*|dal[sš]\w*|najbli[zž]\w*)\s+{_LAB}", re.I
)
_END_OF_WEEK = re.compile(r"do\s+konca\s+(\d{1,2})\.\s*t[yý][zž]d\w*", re.I)
_END_OF_SEMESTER = re.compile(r"do\s+konca\s+semestra|end\s+of\s+(?:the\s+)?semester", re.I)
_WEEK = re.compile(
    r"(\d{1,2})\.\s*t[yý][zž]de[nň]|v\s+(\d{1,2})\.\s*t[yý][zž]dni|t[yý][zž]de[nň]\s+(\d{1,2})"
    r"|\bweek\s+(\d{1,2})\b",
    re.I,
)


@dataclass(frozen=True)
class LabSlot:
    weekday: int  # 0 = Monday
    start: time


_DAYS = {
    "po": 0, "pon": 0, "mon": 0, "ut": 1, "uto": 1, "tue": 1, "st": 2, "str": 2, "wed": 2,
    "št": 3, "stv": 3, "štv": 3, "thu": 3, "pi": 4, "pia": 4, "fri": 4, "so": 5, "sob": 5,
    "sat": 5, "ne": 6, "ned": 6, "sun": 6,
}  # fmt: skip


def parse_lab_slots(spec: str) -> dict[str, LabSlot]:
    """ "UX=st 09:10, KP=mon 11:00" -> {"UX": LabSlot(2, 09:10), ...}; bad entries are skipped."""
    slots = {}
    for part in spec.split(","):
        course, _, when = part.partition("=")
        day, _, hhmm = when.strip().partition(" ")
        weekday = _DAYS.get(day.strip().lower()[:3]) if day else None
        if weekday is None:
            weekday = _DAYS.get(day.strip().lower()[:2])
        try:
            hours, minutes = (int(x) for x in hhmm.strip().split(":"))
            start = time(hours, minutes)
        except ValueError:
            continue
        if course.strip() and weekday is not None:
            slots[course.strip()] = LabSlot(weekday, start)
    return slots


@dataclass(frozen=True)
class Resolution:
    deadline: datetime | None
    resolved_by: str  # explicit | timetable | none
    specificity: int
    factor: float  # how much of the extraction confidence survives this interpretation
    note: str = ""


def _week_number(match: re.Match) -> int:
    return int(next(g for g in match.groups() if g))


def _lab_start(semester: Semester, week: int, lab: LabSlot | None) -> tuple[datetime, float, str]:
    """Start of the student's lab in a teaching week; without their timetable the safe guess is
    the very start of that week (and the task is flagged for checking)."""
    monday = semester.monday(week)
    if lab is None:
        return (
            datetime.combine(monday, time(0, 0), tzinfo=clock.TZ),
            0.6,
            "lab time not set, assuming the start of the week",
        )
    day = monday + timedelta(days=lab.weekday)
    return datetime.combine(day, lab.start, tzinfo=clock.TZ), 1.0, ""


def _end_of(day: date) -> datetime:
    return datetime.combine(day, END_OF_DAY, tzinfo=clock.TZ)


def resolve(
    explicit: str | None,
    texts: list[str],
    semester: Semester,
    reference: date,
    lab: LabSlot | None = None,
) -> Resolution:
    """explicit: ISO deadline the extractor already parsed (or None).
    texts: deadline_raw first, then the quote and the description (searched in that order)."""
    if explicit:
        return Resolution(clock.parse(explicit), "explicit", EXACT, 1.0)

    for text in [t for t in texts if t]:
        if m := _NUMBERED_LAB.search(text):
            week = int(m.group(1))
            if 1 <= week <= semester.weeks:
                when, factor, note = _lab_start(semester, week, lab)
                return Resolution(when, "timetable", RULE, factor, note)
        if _NEXT_LAB.search(text):
            ref_week = semester.week_of(reference)
            label = _WEEK.search(" ".join(texts))
            base = _week_number(label) if label else ref_week
            if base and base + 1 <= semester.weeks:
                when, factor, note = _lab_start(semester, base + 1, lab)
                return Resolution(when, "timetable", RULE, factor * 0.95, note)
        if m := _END_OF_WEEK.search(text):
            week = int(m.group(1))
            if 1 <= week <= semester.weeks:
                return Resolution(_end_of(semester.sunday(week)), "timetable", RULE, 0.95)
        if _END_OF_SEMESTER.search(text):
            return Resolution(_end_of(semester.teaching_end), "timetable", RULE, 0.9)

    for text in [t for t in texts if t]:
        if m := _WEEK.search(text):
            week = _week_number(m)
            if 1 <= week <= semester.weeks:
                return Resolution(
                    _end_of(semester.sunday(week)),
                    "timetable",
                    WEEK_LABEL,
                    0.5,
                    "only the teaching week is known",
                )
    return Resolution(None, "none", NOTHING, 0.5, "no deadline stated")
