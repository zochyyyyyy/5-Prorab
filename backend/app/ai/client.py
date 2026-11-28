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


class AIConfigError(RuntimeError):
    pass


def get_model() -> str:
    return os.getenv("PERUN_MODEL") or DEFAULT_MODEL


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
