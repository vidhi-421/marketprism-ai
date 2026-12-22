import pytest


@pytest.fixture(autouse=True)
def isolate_replay(monkeypatch):
    # Never write test forecasts to a developer's configured database.
    monkeypatch.delenv("DATABASE_URL", raising=False)
