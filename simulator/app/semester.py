"""Semester calendar.

The REAL KPI FEI TUKE calendar (WS 2026/27) is used whenever the base Monday falls into its
teaching period. Outside of it (e.g. a test with SIM_NOW in June) the whole calendar is shifted
by whole weeks so that the base Monday becomes `story_week`, which keeps the demo story coherent.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any


@dataclass(frozen=True)
class Semester:
    name: str
    academic_year: str
    teaching_start: date
    teaching_end: date
    exam_start: date
    exam_end: date
    source: str
    is_real: bool
    shift_weeks: int
    story_week: int

    @property
    def teaching_weeks(self) -> int:
        return (self.teaching_end - self.teaching_start).days // 7 + 1

    def week_monday(self, week: int) -> date:
        """Monday of teaching week `week` (week 1 starts on teaching_start)."""
        return self.teaching_start + timedelta(weeks=week - 1)

    def exam_week_monday(self, week: int) -> date:
        """Monday of exam-period week `week` (week 1 starts on exam_start)."""
        monday = self.exam_start - timedelta(days=self.exam_start.weekday())
        return monday + timedelta(weeks=week - 1)

    def week_of(self, day: date) -> int | None:
        """Teaching week number containing `day`, or None outside the teaching period."""
        if day < self.teaching_start:
            return None
        week = (day - self.teaching_start).days // 7 + 1
        return week if week <= self.teaching_weeks else None

    def to_dict(self, today: date, base_monday: date) -> dict[str, Any]:
        weeks = []
        for n in range(1, self.teaching_weeks + 1):
            start = self.week_monday(n)
            weeks.append(
                {
                    "week": n,
                    "start": start.isoformat(),
                    "end": (start + timedelta(days=6)).isoformat(),
                    "teaching_end": min(start + timedelta(days=4), self.teaching_end).isoformat(),
                }
            )
        return {
            "name": self.name,
            "teaching_start": self.teaching_start.isoformat(),
            "teaching_end": self.teaching_end.isoformat(),
            "exam_start": self.exam_start.isoformat(),
            "exam_end": self.exam_end.isoformat(),
            "source": self.source,
            "source_type": "real" if self.is_real else "simulated",
            "is_real": self.is_real,
            "shift_weeks": self.shift_weeks,
            "academic_year": self.academic_year,
            "current_week": self.week_of(today),
            "base_week": self.week_of(base_monday),
            "teaching_weeks": weeks,
            "note": (
                "Real KPI FEI TUKE calendar."
                if self.is_real
                else f"Base date is outside the real teaching period: calendar shifted by "
                f"{self.shift_weeks} weeks (simulated)."
            ),
        }


def build_semester(cfg: dict[str, Any], base_monday: date) -> Semester:
    real = Semester(
        name=cfg["name"],
        academic_year=cfg["academic_year"],
        teaching_start=date.fromisoformat(cfg["teaching_start"]),
        teaching_end=date.fromisoformat(cfg["teaching_end"]),
        exam_start=date.fromisoformat(cfg["exam_start"]),
        exam_end=date.fromisoformat(cfg["exam_end"]),
        source=cfg["source"],
        is_real=True,
        shift_weeks=0,
        story_week=int(cfg.get("story_week", 11)),
    )
    if real.teaching_start <= base_monday <= real.teaching_end:
        return real
    shift = (base_monday - real.week_monday(real.story_week)).days // 7
    delta = timedelta(weeks=shift)
    return replace(
        real,
        teaching_start=real.teaching_start + delta,
        teaching_end=real.teaching_end + delta,
        exam_start=real.exam_start + delta,
        exam_end=real.exam_end + delta,
        source=f"simulated (real calendar {real.source} shifted by {shift} weeks)",
        is_real=False,
        shift_weeks=shift,
    )
