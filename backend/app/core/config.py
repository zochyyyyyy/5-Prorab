"""All settings in one place: environment variables and the .env file in the repository root.
Every variable is listed in ../.env.example. The school profile (semester, course pages) is a
versioned JSON file, not a secret, so it lives in config/ and is only referenced from here."""

import json
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.domain.deadlines import LabSlot, parse_lab_slots

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


def _csv(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = "EasySchool"
    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'app.db'}"
    school_profile: Path = REPO_ROOT / "config" / "school-tuke-fei.json"
    receipt_file: Path = REPO_ROOT / "config" / "receipt.json"
    app_now: str = ""  # freeze "now" (ISO datetime) for tests and demo rehearsals
    demo_mode: bool = False  # opt-in: enables the time machine (PUT/DELETE /api/clock)

    # what the student follows
    courses_csv: str = Field("UX", alias="COURSES")
    student_labs: str = ""  # "UX=st 09:10, KP=po 11:00"

    # crawling of public course sites
    crawl_enabled: bool = True
    crawl_interval_s: int = 6 * 3600
    extra_course_hosts_csv: str = Field("", alias="EXTRA_COURSE_HOSTS")

    # PERUN (OpenAI-compatible) models
    perun_base_url: str = "https://api.telit-hackathon2026.com/v1"
    perun_api_key: str = ""
    perun_model: str = "deepseek-v4.1-flash"
    perun_extract_model: str = "gpt-oss-120b"
    perun_extract_effort: str = "low"  # "none" sends no reasoning_effort
    perun_fallback_model: str = "deepseek-v4.1-flash"  # "none" disables the fallback
    ai_cache: bool = True
    ai_cache_dir: Path = BACKEND_DIR / "app" / "ai" / ".cache"

    # portal simulator (Moodle, MAIS, mail, timetable)
    sim_base_url: str = "http://127.0.0.1:8100"  # not "localhost": slow IPv6 fallback on Windows
    sim_public_url: str = "http://localhost:8100"
    sim_moodle_token: str = "demo-moodle-token"
    simulator_enabled: bool = True  # Moodle, mail, MAIS and timetable sources

    # notifications
    discord_webhook_url: str = ""
    # e-mail to the address a user signed up with (Gmail: smtp.gmail.com, 587, an app password)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True  # upgrade a plain connection (port 587); ignored with SSL
    smtp_ssl: bool = False  # TLS from the first byte (port 465 always uses it)
    smtp_timeout_s: int = 15

    # accounts: the admin is created (or its password reset) from these on every start
    admin_email: str = ""
    admin_password: str = ""
    allow_signup: bool = True
    session_days: int = 30

    @property
    def database_path(self) -> Path:
        return database_path(self.database_url)

    @property
    def courses(self) -> list[str]:
        return _csv(self.courses_csv)

    @property
    def labs(self) -> dict[str, LabSlot]:
        return parse_lab_slots(self.student_labs)

    @property
    def profile(self) -> dict:
        return load_profile(str(self.school_profile))

    @property
    def semester(self) -> dict:
        return self.profile.get("semester") or {}

    @property
    def fetch_policy(self) -> dict:
        return self.profile.get("fetch_policy") or {}

    @property
    def course_hosts(self) -> set[str]:
        """Hosts a course_page source may point at: the school's course sites + extras."""
        courses = (self.profile.get("courses") or []) + (
            self.profile.get("extra_real_course_pages") or []
        )
        pages = [p for c in courses for p in [c.get("page"), *c.get("pages_extra", [])] if p]
        hosts = {urlsplit(p).hostname for p in pages} | set(_csv(self.extra_course_hosts_csv))
        return {h.lower() for h in hosts if h}


def database_path(url: str) -> Path:
    """`sqlite:///relative.db` or `sqlite:////abs/path.db`."""
    if not url.startswith("sqlite:///"):
        raise ValueError(f"DATABASE_URL must be a sqlite:/// URL, got {url!r}")
    return Path(url.removeprefix("sqlite:///"))


@lru_cache(maxsize=4)
def load_profile(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def get_settings() -> Settings:
    """Settings as the environment says right now (cheap; CLIs and tests may change env)."""
    return Settings()
