"""Runtime settings: environment variables (.env in the repo root) and the school profile."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

from app.domain.deadlines import parse_lab_slots

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
load_dotenv(REPO_ROOT / ".env")

DEFAULT_PROFILE = REPO_ROOT / "config" / "school-tuke-fei.json"
DEFAULT_DB = BACKEND_DIR / "data" / "app.db"


@dataclass(frozen=True)
class Settings:
    app_name: str
    database_path: Path
    profile: dict
    courses: tuple[str, ...] = ("UX",)
    crawl_enabled: bool = True
    crawl_interval_s: int = 6 * 3600
    ai_navigation: bool = True
    discord_webhook_url: str | None = None
    extra_course_hosts: tuple[str, ...] = ()
    labs: dict = field(default_factory=dict)  # course code -> LabSlot (STUDENT_LABS)

    @property
    def fetch_policy(self) -> dict:
        return self.profile.get("fetch_policy") or {}

    @property
    def semester(self) -> dict:
        return self.profile.get("semester") or {}

    @property
    def course_hosts(self) -> set[str]:
        """Hosts a course_page source may point at: the school's course sites + extras."""
        courses = (self.profile.get("courses") or []) + (
            self.profile.get("extra_real_course_pages") or []
        )
        pages = [p for c in courses for p in [c.get("page"), *c.get("pages_extra", [])] if p]
        hosts = {urlsplit(p).hostname for p in pages}
        return {h.lower() for h in hosts if h} | {h.lower() for h in self.extra_course_hosts}


def database_path(url: str | None) -> Path:
    """`sqlite:///relative.db`, `sqlite:////abs/path.db` or empty (default file in backend/data)."""
    if not url:
        return DEFAULT_DB
    if not url.startswith("sqlite:///"):
        raise ValueError(f"DATABASE_URL must be a sqlite:/// URL, got {url!r}")
    return Path(url.removeprefix("sqlite:///"))


def load_profile(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    return default if raw is None else raw.strip().lower() in {"1", "true", "yes", "on"}


def load_settings() -> Settings:
    profile_path = Path(os.getenv("SCHOOL_PROFILE") or DEFAULT_PROFILE)
    return Settings(
        app_name=os.getenv("APP_NAME") or "EasySchool",
        database_path=database_path(os.getenv("DATABASE_URL")),
        profile=load_profile(profile_path),
        courses=tuple(c.strip() for c in (os.getenv("COURSES") or "UX").split(",") if c.strip()),
        crawl_enabled=_flag("CRAWL_ENABLED", True),
        crawl_interval_s=int(os.getenv("CRAWL_INTERVAL_S") or 6 * 3600),
        ai_navigation=_flag("AI_NAVIGATION", True),
        discord_webhook_url=os.getenv("DISCORD_WEBHOOK_URL") or None,
        extra_course_hosts=tuple(
            h.strip() for h in (os.getenv("EXTRA_COURSE_HOSTS") or "").split(",") if h.strip()
        ),
        labs=parse_lab_slots(os.getenv("STUDENT_LABS") or ""),
    )
