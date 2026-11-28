"""Teaching weeks of the semester (from the school profile): week number <-> dates."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta


@dataclass(frozen=True)
class Semester:
    week1_monday: date
    teaching_end: date

    @classmethod
    def from_profile(cls, semester: dict) -> "Semester":
        return cls(
            week1_monday=date.fromisoformat(semester["week1_monday"]),
            teaching_end=date.fromisoformat(semester["teaching_end"]),
        )

    @property
    def weeks(self) -> int:
        return (self.teaching_end - self.week1_monday).days // 7 + 1

    def week_of(self, day: date) -> int | None:
        if day < self.week1_monday:
            return None
        week = (day - self.week1_monday).days // 7 + 1
        return week if week <= self.weeks else None

    def current_week(self, now: datetime) -> int | None:
        """The week the student plans for: on Saturday/Sunday that is already the coming week."""
        day = now.date()
        if day.weekday() >= 5:
            day += timedelta(days=7 - day.weekday())
        return self.week_of(day)

    def monday(self, week: int) -> date:
        return self.week1_monday + timedelta(weeks=week - 1)

    def sunday(self, week: int) -> date:
        return self.monday(week) + timedelta(days=6)
