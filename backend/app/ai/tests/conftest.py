import pytest

from app.ai import extract as extract_mod


@pytest.fixture(autouse=True)
def perun_not_cooling_down(monkeypatch):
    """Each test starts with PERUN 'up' (the outage cool-down is process-global)."""
    monkeypatch.setattr(extract_mod, "_down_until", 0.0)
    monkeypatch.setattr(extract_mod, "_down_reason", "")
