"""In-memory simulator state, materialized from seed.json (relative dates -> real datetimes)."""

from __future__ import annotations

import copy
import json
import re
import threading
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from . import clock
from .clock import TZ
from .fmt import (
    date_sk,
    datetime_sk,
    dm,
    dmy,
    iso,
    local_input,
    num_sk,
    points_sk,
)
from .semester import Semester, build_semester

SEED_PATH = Path(__file__).with_name("seed.json")
SYSTEMS = ("teams", "moodle", "mais", "teacher", "faculty", "other")
STATUSES = ("new", "submitted")
_PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)(?::([^{}]*?))?\s*\}\}")


class SeedError(ValueError):
    """Raised when seed.json is inconsistent (unknown placeholder, bad date spec, ...)."""


class NotFound(LookupError):
    pass


def _parse_time(value: str) -> time:
    hh, mm = value.split(":")
    return time(int(hh), int(mm))


class SimState:
    """Whole simulated world. Mutations go through methods that also append to `events`."""

    def __init__(self, seed_path: Path | str = SEED_PATH) -> None:
        self.seed_path = Path(seed_path)
        self._seed: dict[str, Any] = json.loads(self.seed_path.read_text(encoding="utf-8"))
        self.lock = threading.RLock()
        # Counters survive reset() so ids stay unique for clients that poll "since id".
        self._event_seq = 0
        self._mail_seq = 100
        self._msg_order = 0
        self.events: list[dict[str, Any]] = []
        self.reset()

    # ------------------------------------------------------------------ loading
    def reset(self) -> None:
        with self.lock:
            seed = copy.deepcopy(self._seed)
            self.loaded_at = clock.now()
            self.base_monday: date = clock.base_monday_for(self.loaded_at)
            self.semester: Semester = build_semester(seed["semester"], self.base_monday)
            self.student: dict[str, Any] = seed["student"]
            self.grade_history: list[dict[str, Any]] = seed.get("grade_history", [])
            self.scenarios: dict[str, Any] = seed.get("scenarios", {})
            self.courses: dict[str, dict[str, Any]] = {}
            self.assignments: dict[int, dict[str, Any]] = {}
            self.exam_terms: dict[int, dict[str, Any]] = {}
            for course in seed["courses"]:
                self._load_course(course)
            self.messages: list[dict[str, Any]] = []
            for raw in seed["messages"]:
                self.messages.append(self._load_message(raw))
            self.events = []
            self.add_event(
                "state.reset",
                f"Simulátor načítal seed (základný pondelok {dmy(self.base_monday)}, "
                f"{self.semester.week_of(self.base_monday) or '?'}. týždeň semestra).",
                source="system",
            )

    def now(self) -> datetime:
        return clock.now()

    def resolve(self, spec: dict[str, Any]) -> datetime:
        """Materialize a relative date spec into an aware Europe/Bratislava datetime."""
        try:
            weekday = int(spec.get("weekday", 0))
            if not 0 <= weekday <= 6:
                raise SeedError(f"weekday out of range in {spec}")
            if "semester_week" in spec:
                monday = self.semester.week_monday(int(spec["semester_week"]))
            elif "exam_week" in spec:
                monday = self.semester.exam_week_monday(int(spec["exam_week"]))
            else:
                monday = self.base_monday + timedelta(weeks=int(spec.get("week", 0)))
            day = monday + timedelta(days=weekday)
            return datetime.combine(day, _parse_time(spec.get("time", "00:00")), tzinfo=TZ)
        except (KeyError, TypeError, ValueError) as exc:
            raise SeedError(f"Bad date spec {spec!r}: {exc}") from exc

    def _resolve_exam_relative(self, spec: dict[str, Any], exam_dt: datetime) -> datetime:
        if "exam_offset_days" in spec:
            day = exam_dt.date() + timedelta(days=int(spec["exam_offset_days"]))
            return datetime.combine(day, _parse_time(spec.get("time", "00:00")), tzinfo=TZ)
        return self.resolve(spec)

    def _load_course(self, raw: dict[str, Any]) -> None:
        code = raw["code"]
        course = {
            "code": code,
            "name": raw["name"],
            "credits": raw["credits"],
            "teacher": raw["teacher"]["name"],
            "teacher_email": raw["teacher"]["email"],
            "moodle_course_id": raw["moodle_course_id"],
            "completion": raw["completion"],
            "pass_rules": raw["pass_rules"],
            "points_needed": raw["points_needed"],
            "points_max": raw["points_max"],
            "public_page": raw.get("public_page"),
            "slots": [],
            "extra_grade_items": [],
        }
        for slot in raw.get("slots", []):
            course["slots"].append(
                {
                    "id": slot["id"],
                    "course_code": code,
                    "type": slot["type"],
                    "label": slot.get("label")
                    or ("prednáška" if slot["type"] == "lecture" else "cvičenie"),
                    "weekday": slot["weekday"],
                    "start": slot["start"],
                    "end": slot["end"],
                    "room": slot["room"],
                    "teacher": slot.get("teacher", course["teacher"]),
                }
            )
        for item in raw.get("extra_grade_items", []):
            course["extra_grade_items"].append(
                {
                    "id": item["id"],
                    "name": item["name"],
                    "graderaw": item.get("graderaw"),
                    "grademax": item["grademax"],
                    "graded_at": self.resolve(item["graded"]) if item.get("graded") else None,
                }
            )
        self.courses[code] = course
        for a in raw.get("assignments", []):
            self._load_assignment(code, a)
        for t in raw.get("exam_terms", []):
            self._load_exam_term(code, t)

    def _load_assignment(self, code: str, raw: dict[str, Any]) -> None:
        aid = int(raw["id"])
        if aid in self.assignments:
            raise SeedError(f"Duplicate assignment id {aid}")
        status = raw.get("status", "new")
        if status not in STATUSES:
            raise SeedError(f"Bad status {status!r} for assignment {aid}")
        due = self.resolve(raw["due"])
        open_from = self.resolve(raw["open_from"]) if raw.get("open_from") else due - timedelta(14)
        grade = raw.get("grade")
        submitted_at = None
        if status == "submitted":
            submitted_at = min(due - timedelta(hours=20), self.loaded_at - timedelta(hours=1))
        graded_at = None
        if grade is not None:
            graded_at = (
                self.resolve(raw["graded"])
                if raw.get("graded")
                else min(due + timedelta(days=4), self.loaded_at - timedelta(hours=2))
            )
        self.assignments[aid] = {
            "id": aid,
            "cmid": int(raw.get("cmid", aid + 5000)),
            "course_code": code,
            "name": raw["name"],
            "intro": raw.get("intro", ""),
            "due": due,
            "open_from": open_from,
            "cutoff": due + timedelta(days=raw["late_days"]) if raw.get("late_days") else None,
            "max_points": raw["max_points"],
            "status": status,
            "submitted_at": submitted_at,
            "grade": grade,
            "graded_at": graded_at,
            "feedback": raw.get("feedback"),
            "published": bool(raw.get("published", True)),
            "timemodified": open_from,
            "note": raw.get("_note"),
        }

    def _load_exam_term(self, code: str, raw: dict[str, Any]) -> None:
        tid = int(raw["id"])
        if tid in self.exam_terms:
            raise SeedError(f"Duplicate exam term id {tid}")
        exam_dt = self.resolve(raw["date"])
        self.exam_terms[tid] = {
            "id": tid,
            "course_code": code,
            "kind": raw.get("kind", "riadny"),
            "date": exam_dt,
            "room": raw["room"],
            "capacity": int(raw["capacity"]),
            "registered": int(raw["registered"]),
            "is_registered": bool(raw.get("is_registered", False)),
            "registration_open": self._resolve_exam_relative(raw["registration_open"], exam_dt),
            "registration_close": self._resolve_exam_relative(raw["registration_close"], exam_dt),
            "note": raw.get("note", ""),
        }

    def _load_message(self, raw: dict[str, Any]) -> dict[str, Any]:
        system = raw.get("system", "other")
        if system not in SYSTEMS:
            raise SeedError(f"Bad system {system!r} in message {raw.get('id')}")
        self._msg_order += 1
        return {
            "id": raw["id"],
            "from_name": self.render(raw["from_name"]),
            "from_email": self.render(raw["from_email"]),
            "to": self.render(raw.get("to", self.student["email"])),
            "subject": self.render(raw["subject"]),
            "date": self.resolve(raw["date"]),
            "body": self.render(raw["body"]),
            "system": system,
            "read": bool(raw.get("read", False)),
            "note": raw.get("_note"),
            "order": self._msg_order,
        }

    # ------------------------------------------------------------- templating
    def render(self, text: str, extra: dict[str, str] | None = None) -> str:
        """Replace {{placeholders}} in seed texts (course names live in ONE place)."""
        extra = extra or {}

        def repl(match: re.Match[str]) -> str:
            key, arg = match.group(1), (match.group(2) or "").strip()
            if key in extra:
                return str(extra[key])
            try:
                return self._placeholder(key, arg)
            except (KeyError, ValueError, IndexError) as exc:
                raise SeedError(f"Bad placeholder {match.group(0)!r}: {exc}") from exc

        return _PLACEHOLDER.sub(repl, text)

    def _placeholder(self, key: str, arg: str) -> str:
        if key == "student":
            return self.student_name
        if key == "academic_year":
            return self.semester.academic_year
        if key == "semester_name":
            return self.semester.name
        if key in {"course", "code", "teacher", "teacher_email"}:
            course = self.courses[arg]
            return {
                "course": course["name"],
                "code": course["code"],
                "teacher": course["teacher"],
                "teacher_email": course["teacher_email"],
            }[key]
        if key in {"points", "points_needed", "points_missing"}:
            earned = self.course_points(arg)
            needed = self.courses[arg]["points_needed"]
            value = {
                "points": earned,
                "points_needed": needed,
                "points_missing": max(needed - earned, 0),
            }[key]
            return points_sk(value)
        if key in {"assign", "due", "grade", "max"}:
            a = self.assignments[int(arg)]
            if key == "assign":
                return a["name"]
            if key == "due":
                return datetime_sk(a["due"])
            if key == "max":
                return points_sk(a["max_points"])
            if a["grade"] is None:
                return "bez hodnotenia"
            return f"{num_sk(a['grade'])} / {num_sk(a['max_points'])}"
        if key in {"date", "datetime", "dm", "dmy"}:
            parts = arg.split(":")
            spec = {"week": int(parts[0]), "weekday": int(parts[1])}
            if len(parts) >= 4:
                spec["time"] = f"{parts[2]}:{parts[3]}"
            dt = self.resolve(spec)
            return {"date": date_sk, "datetime": datetime_sk, "dm": dm, "dmy": dmy}[key](dt)
        raise KeyError(f"unknown placeholder {key!r}")

    # --------------------------------------------------------------- queries
    @property
    def student_name(self) -> str:
        return f"{self.student['first_name']} {self.student['last_name']}"

    def course_by_moodle_id(self, moodle_id: int) -> dict[str, Any] | None:
        for course in self.courses.values():
            if course["moodle_course_id"] == moodle_id:
                return course
        return None

    def course_assignments(self, code: str, include_unpublished: bool = False) -> list[dict]:
        items = [
            a
            for a in self.assignments.values()
            if a["course_code"] == code and (include_unpublished or a["published"])
        ]
        return sorted(items, key=lambda a: (a["due"], a["id"]))

    def course_points(self, code: str) -> float:
        total = sum(a["grade"] for a in self.course_assignments(code) if a["grade"] is not None)
        total += sum(
            i["graderaw"]
            for i in self.courses[code]["extra_grade_items"]
            if i["graderaw"] is not None
        )
        return float(total)

    def get_assignment(self, aid: int) -> dict[str, Any]:
        try:
            return self.assignments[int(aid)]
        except (KeyError, ValueError) as exc:
            raise NotFound(f"Assignment {aid} not found") from exc

    def get_exam_term(self, tid: int) -> dict[str, Any]:
        try:
            return self.exam_terms[int(tid)]
        except (KeyError, ValueError) as exc:
            raise NotFound(f"Exam term {tid} not found") from exc

    def get_message(self, mid: str) -> dict[str, Any]:
        for m in self.messages:
            if m["id"] == mid:
                return m
        raise NotFound(f"Message {mid} not found")

    def sorted_messages(self) -> list[dict[str, Any]]:
        return sorted(self.messages, key=lambda m: (m["date"], m["order"]), reverse=True)

    def registration_state(self, term: dict[str, Any], now: datetime | None = None) -> str:
        now = now or self.now()
        if now < term["registration_open"]:
            return "not_open"
        if now > term["registration_close"]:
            return "closed"
        return "open"

    # ------------------------------------------------------------- mutations
    def add_event(
        self,
        kind: str,
        description: str,
        source: str = "system",
        ref: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self.lock:
            self._event_seq += 1
            event = {
                "id": self._event_seq,
                "at": iso(self.now()),
                "kind": kind,
                "source": source,
                "description": description,
                "ref": ref or {},
            }
            self.events.append(event)
            return event

    def update_assignment(
        self,
        aid: int,
        *,
        due: datetime | None = None,
        name: str | None = None,
        status: str | None = None,
        grade: float | None = None,
        set_grade: bool = False,
        feedback: str | None = None,
    ) -> tuple[dict[str, Any], list[str]]:
        """Apply admin/scenario changes; returns (assignment, list of human-readable changes)."""
        with self.lock:
            a = self.get_assignment(aid)
            now = self.now()
            changes: list[str] = []
            if due is not None and due != a["due"]:
                delta = due - a["due"]
                changes.append(f"termín {datetime_sk(a['due'])} → {datetime_sk(due)}")
                a["due"] = due
                if a["cutoff"] is not None:
                    a["cutoff"] = a["cutoff"] + delta
            if name is not None and name != a["name"]:
                changes.append(f"názov „{a['name']}“ → „{name}“")
                a["name"] = name
            if status is not None and status != a["status"]:
                if status not in STATUSES:
                    raise ValueError(f"status must be one of {STATUSES}")
                changes.append(f"stav {a['status']} → {status}")
                a["status"] = status
                a["submitted_at"] = now if status == "submitted" else None
            if set_grade and grade != a["grade"]:
                if grade is not None and not 0 <= grade <= a["max_points"]:
                    raise ValueError(f"grade must be between 0 and {a['max_points']}")
                old = "—" if a["grade"] is None else points_sk(a["grade"])
                new = "—" if grade is None else points_sk(grade)
                changes.append(f"hodnotenie {old} → {new} / {points_sk(a['max_points'])}")
                a["grade"] = grade
                a["graded_at"] = now if grade is not None else None
            if feedback is not None:
                a["feedback"] = feedback
            if changes:
                a["timemodified"] = now
            return a, changes

    def update_exam_term(
        self,
        tid: int,
        *,
        registered: int | None = None,
        capacity: int | None = None,
        is_registered: bool | None = None,
    ) -> tuple[dict[str, Any], list[str]]:
        with self.lock:
            t = self.get_exam_term(tid)
            new_capacity = t["capacity"] if capacity is None else capacity
            new_registered = t["registered"] if registered is None else registered
            if new_capacity < 1:
                raise ValueError("capacity must be >= 1")
            if not 0 <= new_registered <= new_capacity:
                raise ValueError(f"registered must be between 0 and capacity ({new_capacity})")
            changes: list[str] = []
            if new_registered != t["registered"] or new_capacity != t["capacity"]:
                changes.append(
                    f"obsadenosť {t['registered']}/{t['capacity']} → "
                    f"{new_registered}/{new_capacity}"
                )
            t["registered"], t["capacity"] = new_registered, new_capacity
            if is_registered is not None and is_registered != t["is_registered"]:
                changes.append("študentka prihlásená" if is_registered else "študentka odhlásená")
                t["is_registered"] = is_registered
            return t, changes

    def add_mail(
        self,
        *,
        from_name: str,
        subject: str,
        body: str,
        system: str = "teacher",
        from_email: str | None = None,
        to: str | None = None,
    ) -> dict[str, Any]:
        if system not in SYSTEMS:
            raise ValueError(f"system must be one of {SYSTEMS}")
        with self.lock:
            self._mail_seq += 1
            self._msg_order += 1
            message = {
                "id": f"msg-{self._mail_seq:03d}",
                "from_name": from_name,
                "from_email": from_email or _default_sender(system),
                "to": to or self.student["email"],
                "subject": subject,
                "date": self.now(),
                "body": body,
                "system": system,
                "read": False,
                "note": "added at runtime (admin/scenario)",
                "order": self._msg_order,
            }
            self.messages.append(message)
            return message

    # --------------------------------------------------------- serialization
    def course_public(self, course: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in course.items() if k not in {"slots", "extra_grade_items"}}

    def assignment_admin(self, a: dict[str, Any]) -> dict[str, Any]:
        course = self.courses[a["course_code"]]
        return {
            "id": a["id"],
            "cmid": a["cmid"],
            "course_code": a["course_code"],
            "course_name": course["name"],
            "moodle_course_id": course["moodle_course_id"],
            "name": a["name"],
            "intro": a["intro"],
            "due": iso(a["due"]),
            "due_local": local_input(a["due"]),
            "open_from": iso(a["open_from"]),
            "cutoff": iso(a["cutoff"]),
            "max_points": a["max_points"],
            "status": a["status"],
            "submitted_at": iso(a["submitted_at"]),
            "grade": a["grade"],
            "graded_at": iso(a["graded_at"]),
            "feedback": a["feedback"],
            "published": a["published"],
            "note": a["note"],
        }

    def exam_term_public(self, t: dict[str, Any]) -> dict[str, Any]:
        course = self.courses[t["course_code"]]
        return {
            "id": t["id"],
            "course_code": t["course_code"],
            "course_name": course["name"],
            "kind": t["kind"],
            "date": iso(t["date"]),
            "room": t["room"],
            "capacity": t["capacity"],
            "registered": t["registered"],
            "free": t["capacity"] - t["registered"],
            "is_full": t["registered"] >= t["capacity"],
            "registration_open": iso(t["registration_open"]),
            "registration_close": iso(t["registration_close"]),
            "registration_state": self.registration_state(t),
            "is_registered": t["is_registered"],
            "examiner": course["teacher"],
            "note": t["note"],
        }

    def message_public(self, m: dict[str, Any], include_note: bool = False) -> dict[str, Any]:
        out = {
            "id": m["id"],
            "from_name": m["from_name"],
            "from_email": m["from_email"],
            "to": m["to"],
            "subject": m["subject"],
            "date": iso(m["date"]),
            "body": m["body"],
            "system": m["system"],
            "read": m["read"],
        }
        if include_note:
            out["note"] = m["note"]
        return out


def _default_sender(system: str) -> str:
    return {
        "teams": "noreply-teams@tuke-sim.sk",
        "moodle": "moodle-noreply@tuke-sim.sk",
        "mais": "mais-noreply@tuke-sim.sk",
        "teacher": "ucitel@tuke-sim.sk",
        "faculty": "dekanat-fei@tuke-sim.sk",
        "other": "info@tuke-sim.sk",
    }[system]
