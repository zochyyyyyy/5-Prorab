from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.storage.db import connect


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        crawl_enabled=False,
        demo_mode=True,
        sim_base_url="http://127.0.0.1:9",  # never reach a simulator a developer runs
    )


@pytest.fixture(autouse=True)
def frozen_now(monkeypatch):
    # Sunday evening of semester week 10: the coming week (from Monday 30.11.) is week 11
    monkeypatch.setenv("APP_NOW", "2026-11-29T20:00:00+01:00")


@pytest.fixture
def client(settings: Settings):
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def db(client, settings: Settings):
    conn = connect(settings.database_path)
    yield conn
    conn.close()
