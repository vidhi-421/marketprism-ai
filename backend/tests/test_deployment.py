import pytest
from fastapi.testclient import TestClient

from app.config import validate_environment
from app.main import app


def test_prod(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(ValueError):
        validate_environment()


def test_origin_and_logs(caplog):
    with caplog.at_level("INFO", logger="uvicorn.error"):
        client = TestClient(app)
        r = client.get("/health", headers={"Origin": "http://localhost:3000"})
        assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
        assert r.json()["request_id"] in caplog.text
        assert (
            "access-control-allow-origin"
            not in client.get(
                "/ready", headers={"Origin": "https://unknown.example"}
            ).headers
        )


def test_staging_fails_closed(monkeypatch, capsys):
    from unittest.mock import patch

    from app.workers import verify_staging as stage

    target = "a" * 20
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("MARKETPRISM_STAGING_REF", target)
    monkeypatch.setenv("SUPABASE_URL", f"https://{target}.supabase.co")
    monkeypatch.setenv(
        "DATABASE_URL", f"postgresql://db.{target}.supabase.co:5432/postgres"
    )
    monkeypatch.delenv("ALLOW_STAGING_VERIFICATION", raising=False)
    with patch("psycopg.connect") as connect:
        assert stage.main() == 2
        monkeypatch.setenv("ALLOW_STAGING_VERIFICATION", "true")
        assert stage.approved_target()
        monkeypatch.setenv("APP_ENV", "production")
        assert stage.main() == 2
        monkeypatch.setenv("APP_ENV", "staging")
        monkeypatch.setenv("MARKETPRISM_STAGING_REF", "jfqtnyhptkoltrywiqvo")
        monkeypatch.setenv("SUPABASE_URL", "https://jfqtnyhptkoltrywiqvo.supabase.co")
        monkeypatch.setenv(
            "DATABASE_URL",
            "postgresql://db.jfqtnyhptkoltrywiqvo.supabase.co:5432/postgres",
        )
        assert stage.main() == 2
        connect.assert_not_called()
    assert capsys.readouterr().out.splitlines() == ["HOSTED_VERIFICATION_BLOCKED"] * 3


def test_private_errors_do_not_echo_input_or_credentials(caplog, monkeypatch):
    import hashlib
    import json
    import secrets
    from uuid import uuid4

    client = TestClient(app)
    token = secrets.token_urlsafe(32)
    marker = secrets.token_hex(16)
    monkeypatch.setenv(
        "PRIVATE_USERS",
        json.dumps({str(uuid4()): hashlib.sha256(token.encode()).hexdigest()}),
    )
    with caplog.at_level("INFO", logger="uvicorn.error"):
        denied = client.get(
            "/v1/private/watchlist", headers={"Authorization": "Bearer " + marker}
        )
        invalid = client.put(
            "/v1/notifications/preferences",
            headers={"Authorization": "Bearer " + token},
            json={"categories": [marker]},
        )
    assert denied.status_code == 401 and invalid.status_code == 422
    for response in (denied, invalid):
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-request-id"] in caplog.text
        assert all(
            value not in response.text + caplog.text for value in (marker, token)
        )
