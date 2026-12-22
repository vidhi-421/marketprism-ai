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
