"""OpenAI-compatible client for PERUN. Key, URL and models come from app.core.config (.env)."""

from functools import lru_cache

from openai import OpenAI

from app.core.config import get_settings

# Extraction runs once per page version, so speed matters. Measured on the real KP course page
# (2026-11-28): gpt-oss-120b + low effort 1.6 s, deepseek-v4.1-flash + low 17.7 s, deepseek
# default 44-56 s (~14k reasoning tokens); all quotes verified exactly in each case.


class AIConfigError(RuntimeError):
    """PERUN is not configured (no key) – a setup problem, not a temporary outage."""


class AIUnavailable(RuntimeError):
    """PERUN did not answer with any model – treat as an error of THIS source only."""


def _off_if_none(value: str) -> str | None:
    return None if not value or value.lower() == "none" else value


def get_model() -> str:
    return get_settings().perun_model


def get_extract_model() -> str:
    return get_settings().perun_extract_model


def get_extract_effort() -> str | None:
    """reasoning_effort for extraction; PERUN_EXTRACT_EFFORT=none sends no effort at all."""
    return _off_if_none(get_settings().perun_extract_effort)


def get_fallback_model() -> str | None:
    """Model tried when the extraction model fails; PERUN_FALLBACK_MODEL=none disables it."""
    return _off_if_none(get_settings().perun_fallback_model)


@lru_cache(maxsize=1)
def get_client() -> OpenAI:
    settings = get_settings()
    if not settings.perun_api_key:
        raise AIConfigError("PERUN_API_KEY is not set (put it into .env in the repository root)")
    return OpenAI(
        base_url=settings.perun_base_url,
        api_key=settings.perun_api_key,
        max_retries=5,
        timeout=300,
    )
