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
        admin_email="admin",
        admin_password="admin",
        sim_base_url="http://127.0.0.1:9",
        simulator_enabled=False,  # never reach a simulator a developer runs
    )


@pytest.fixture(autouse=True)
def frozen_now(monkeypatch):
    # Sunday evening, still semester week 10 (week 11 starts on Monday 30.11.)
    monkeypatch.setenv("APP_NOW", "2026-11-29T20:00:00+01:00")


@pytest.fixture
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture
def anonymous(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def client(anonymous):
    """Logged in as the admin seeded from settings, with the (simulated) portals connected."""
    r = anonymous.post("/api/auth/login", json={"email": "admin", "password": "admin"})
    assert r.status_code == 200, r.text
    from app.scrapers.portals import simulator as portals

    real = portals.enrolled_courses
    portals.enrolled_courses = lambda settings: []
    try:
        assert anonymous.put("/api/portals").status_code == 200
    finally:
        portals.enrolled_courses = real
    return anonymous


@pytest.fixture
def make_student(app, client):
    """make_student("a@b.sk") -> a client logged in as a new student (needs the app started)."""
    opened = []

    def make(email: str, password: str = "secret") -> TestClient:
        c = TestClient(app)
        r = c.post("/api/auth/register", json={"email": email, "password": password})
        assert r.status_code == 201, r.text
        opened.append(c)
        return c

    yield make
    for c in opened:
        c.close()


@pytest.fixture
def db(client, settings: Settings):
    conn = connect(settings.database_path)
    yield conn
    conn.close()
