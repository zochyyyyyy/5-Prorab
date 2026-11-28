from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_PROFILE, Settings, load_profile
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        app_name="EasySchool",
        database_path=tmp_path / "test.db",
        profile=load_profile(DEFAULT_PROFILE),
        crawl_on_start=False,
    )


@pytest.fixture
def client(settings: Settings):
    with TestClient(create_app(settings)) as c:
        yield c
