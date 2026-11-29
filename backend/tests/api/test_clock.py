import re
from datetime import timedelta

import pytest

from app.core import clock


@pytest.fixture
def live_clock(monkeypatch):
    """The real running clock (no APP_NOW), back to real time afterwards."""
    monkeypatch.delenv("APP_NOW", raising=False)
    yield
    clock.set_offset(timedelta(0))


def test_status_with_frozen_clock(client):
    body = client.get("/api/clock").json()
    assert body["now"] == "2026-11-29T20:00:00+01:00" and body["frozen"] is True
    assert (body["current_week"], body["weeks"]) == (10, 13), "Sunday still belongs to week 10"


def test_frozen_clock_cannot_travel(client):
    r = client.put("/api/clock", json={"week": 6})
    assert (r.status_code, r.json()["code"]) == (409, "clock_frozen")


def test_travel_to_a_week_and_back(client, live_clock):
    r = client.put("/api/clock", json={"week": 6})
    assert r.status_code == 200
    body = r.json()
    assert body["now"].startswith("2026-10-26T08:0"), "Monday 08:00 of week 6"
    assert body["current_week"] == 6 and body["offset_seconds"] != 0
    assert body["simulator"] == "unreachable" and body["sync"] is not None
    assert client.get("/api/health").json()["now"].startswith("2026-10-26T08:0")

    back = client.delete("/api/clock").json()
    assert back["offset_seconds"] == 0


def test_travel_to_an_exact_moment(client, live_clock):
    body = client.put("/api/clock", json={"now": "2026-12-02T09:30:00+01:00"}).json()
    assert body["now"].startswith("2026-12-02T09:30") and body["current_week"] == 11


@pytest.mark.parametrize("payload", [{}, {"week": 99}, {"week": 2, "now": "2026-10-01T08:00"}])
def test_bad_requests(client, live_clock, payload):
    r = client.put("/api/clock", json=payload)
    assert (r.status_code, r.json()["code"]) == (422, "validation_error")


def test_broken_json_gets_a_clear_message(client, live_clock):
    r = client.put(
        "/api/clock", content='{"week": 5,}', headers={"content-type": "application/json"}
    )
    body = r.json()
    assert (r.status_code, body["code"]) == (422, "validation_error")
    # Python 3.13+ points at the trailing comma (10), older versions at the brace after it (11)
    assert re.match(r"request body is not valid JSON \(character 1[01]: ", body["error"])


def test_offset_survives_a_restart(client, live_clock, settings):
    from app.services import clock as time_machine

    client.put("/api/clock", json={"week": 4})
    clock.set_offset(timedelta(0))
    time_machine.load(settings)
    assert time_machine.status(settings)["current_week"] == 4
