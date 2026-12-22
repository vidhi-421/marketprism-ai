from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_probes():
    for path, status in [("/health", "ok"), ("/ready", "ready")]:
        assert client.get(path).json()["status"] == status
