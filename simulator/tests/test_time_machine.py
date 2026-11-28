from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from app import clock


@pytest.fixture
def live(make_client: Callable[..., TestClient]) -> Iterator[TestClient]:
    """A simulator on the running clock (no SIM_NOW), back to real time afterwards."""
    client = make_client(now=None)
    yield client
    clock.travel_to(None)


def test_clock_moves_the_whole_world(live: TestClient):
    r = live.put("/admin/api/clock", json={"now": "2026-10-26T08:00:00+01:00"})
    assert r.status_code == 200
    body = r.json()
    assert body["now"].startswith("2026-10-26T08:00")
    assert body["base_monday"] == "2026-10-26", "the seed is rebuilt around the new week"
    assert live.get("/health").json()["base_monday"] == "2026-10-26"

    back = live.delete("/admin/api/clock").json()
    assert back["offset_seconds"] == 0


def test_time_keeps_running_after_a_jump(live: TestClient):
    live.put("/admin/api/clock", json={"now": "2026-10-26T08:00:00+01:00"})
    first = clock.now()
    assert clock.now() >= first


def test_frozen_clock_refuses_to_travel(client: TestClient):
    r = client.put("/admin/api/clock", json={"now": "2026-10-26T08:00:00+01:00"})
    assert r.status_code == 409


def test_bad_moment_is_rejected(live: TestClient):
    assert live.put("/admin/api/clock", json={"now": "next tuesday"}).status_code == 422
