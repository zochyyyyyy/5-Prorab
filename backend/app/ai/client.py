"""OpenAI-compatible client for PERUN, configured from env (.env in repo root)."""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

REPO_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(REPO_ROOT / ".env")
load_dotenv()  # also allow backend/.env or cwd .env (does not override)

DEFAULT_MODEL = "deepseek-v4.1-flash"
DEFAULT_BASE_URL = "https://api.telit-hackathon2026.com/v1"
# Extraction runs once per source on every sync, so speed matters. Measured on the real KP course
# page (2026-11-28): gpt-oss-120b + low effort 1.6 s, deepseek-v4.1-flash + low 17.7 s, deepseek
# default 44-56 s (~14k reasoning tokens); all quotes verified exactly in each case.
DEFAULT_EXTRACT_MODEL = "gpt-oss-120b"
DEFAULT_EXTRACT_EFFORT = "low"
# second try when the extraction model fails (429/503/timeouts under hackathon load)
DEFAULT_FALLBACK_MODEL = "deepseek-v4.1-flash"


class AIConfigError(RuntimeError):
    """PERUN is not configured (no key) – a setup problem, not a temporary outage."""


class AIUnavailable(RuntimeError):
    """PERUN did not answer with any model – treat as an error of THIS source only."""


def get_model() -> str:
    return os.getenv("PERUN_MODEL") or DEFAULT_MODEL


def get_extract_model() -> str:
    return os.getenv("PERUN_EXTRACT_MODEL") or DEFAULT_EXTRACT_MODEL


def get_extract_effort() -> str | None:
    """reasoning_effort for extraction; PERUN_EXTRACT_EFFORT=none sends no effort at all."""
    effort = os.getenv("PERUN_EXTRACT_EFFORT") or DEFAULT_EXTRACT_EFFORT
    return None if effort.lower() == "none" else effort


def get_fallback_model() -> str | None:
    """Model tried when the extraction model fails; PERUN_FALLBACK_MODEL=none disables it."""
    model = os.getenv("PERUN_FALLBACK_MODEL") or DEFAULT_FALLBACK_MODEL
    return None if model.lower() == "none" else model


@lru_cache(maxsize=1)
def get_client() -> OpenAI:
    api_key = os.getenv("PERUN_API_KEY")
    if not api_key or api_key.startswith("sk-your"):
        raise AIConfigError("PERUN_API_KEY is not set (copy .env.example to .env in repo root)")
    return OpenAI(
        base_url=os.getenv("PERUN_BASE_URL") or DEFAULT_BASE_URL,
        api_key=api_key,
        max_retries=5,
        timeout=300,
    )
