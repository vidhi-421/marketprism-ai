from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_probes():
    for path, status in [("/health", "ok"), ("/ready", "ready")]:
        assert client.get(path).json()["status"] == status


def test_directory():
    isin = client.get("/v1/securities").json()["securities"][0]["isin"]
    assert client.get(f"/v1/securities/{isin}/candles").json()["candles"]
