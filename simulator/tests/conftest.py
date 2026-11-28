from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

SUNDAY_EVENING = "2026-11-29T20:00:00"  # demo day; base_monday = 2026-11-30 (semester week 11)
TOKEN = "demo-moodle-token"
WS_URL = "/moodle/webservice/rest/server.php"


@pytest.fixture
def make_client(monkeypatch: pytest.MonkeyPatch) -> Callable[..., TestClient]:
    def factory(now: str | None = SUNDAY_EVENING) -> TestClient:
        if now is None:
            monkeypatch.delenv("SIM_NOW", raising=False)
        else:
            monkeypatch.setenv("SIM_NOW", now)
        monkeypatch.delenv("SIM_MOODLE_TOKEN", raising=False)
        return TestClient(create_app())

    return factory


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client()


def ws(client: TestClient, function: str, method: str = "get", token: str = TOKEN, **params: Any):
    """Call the Moodle-sim REST endpoint like a real Moodle client would."""
    data = {"wstoken": token, "wsfunction": function, "moodlewsrestformat": "json", **params}
    if method == "post":
        response = client.post(WS_URL, data=data)
    else:
        response = client.get(WS_URL, params=data)
    assert response.status_code == 200
    return response.json()
