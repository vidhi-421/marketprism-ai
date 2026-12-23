import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.workers.research import ingest

client = TestClient(app)


def test_browser_preflight_does_not_grant_read_access(monkeypatch):
    monkeypatch.setenv("PRIVATE_USERS", "{}")
    path = "/v1/desk/scanner"
    response = client.options(
        path,
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert response.status_code == 200
    assert client.get(path).json()["abstained"]


@pytest.mark.parametrize(
    "suffix",
    [
        "scanner",
        "filters",
        "INE002A01018/alert?exchange=NSE&level=100",
        "INE002A01018/backtest?exchange=BSE&as_of=2025-01-01",
        "INE002A01018/disclosures?exchange=NSE&kind=news",
    ],
)
def test_private_desk(suffix):
    r = client.get("/v1/desk/" + suffix)
    assert r.status_code == 401 and r.json()["abstained"]
    assert r.headers["Cache-Control"] == "no-store"
    assert r.json()["data_status"] == "UNAVAILABLE"


@pytest.mark.parametrize(
    "change",
    [
        dict(exchange="US"),
        dict(kind="unknown"),
        dict(headline=""),
        dict(isin="invalid"),
        dict(published=(datetime.now(UTC) + timedelta(days=1)).isoformat()),
        dict(published="2025-01-01"),
        dict(unexpected="x"),
    ],
)
def test_reject_invalid_before_database(change):
    item = dict(
        isin="INE002A01018",
        exchange="NSE",
        kind="news",
        published="2025-01-01T09:30:00+05:30",
        reference="fixture",
        headline="Test only",
    )
    with pytest.raises(ValueError):
        ingest(None, [json.dumps(item | change)])
