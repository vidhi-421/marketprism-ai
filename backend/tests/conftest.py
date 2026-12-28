import pytest


@pytest.fixture(autouse=True)
def isolate_replay(monkeypatch):
    for setting in (
        "ADAPTION_API_KEY",
        "ADAPTION_MODEL",
        "ADAPTION_ENABLED",
        "ADAPTION_TIMEOUT_SECONDS",
        "EXPLANATION_LOCAL_ENABLED",
    ):
        monkeypatch.delenv(setting, raising=False)
    monkeypatch.setenv("MARKETPRISM_TEST_FIXTURES", "true")
    # Never write test forecasts to a developer's configured database.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("PRIVATE_USERS", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("HOOK_USERS", raising=False)
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "demo")
    monkeypatch.delenv("MARKET_DATA_API_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
