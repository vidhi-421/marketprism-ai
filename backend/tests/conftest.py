import pytest


@pytest.fixture(autouse=True)
def isolate_replay(monkeypatch):
    # Never write test forecasts to a developer's configured database.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("PRIVATE_USERS", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("HOOK_USERS", raising=False)
