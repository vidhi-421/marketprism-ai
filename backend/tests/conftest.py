import pytest


@pytest.fixture(autouse=True)
def isolate_replay(monkeypatch):
    # Never write test forecasts to a developer's configured database.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("PRIVATE_USERS", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("HOOK_USERS", raising=False)
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "demo")
    monkeypatch.delenv("MARKET_DATA_API_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
