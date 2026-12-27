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


def test_private_index_snapshot(monkeypatch, tmp_path):
    import hashlib
    from secrets import token_hex
    from uuid import uuid4

    path = "/v1/desk/indices"
    token = token_hex()
    monkeypatch.setenv(
        "PRIVATE_USERS",
        json.dumps({str(uuid4()): hashlib.sha256(token.encode()).hexdigest()}),
    )
    headers = {"Authorization": "Bearer " + token}
    assert client.get(path).status_code == 401

    def get():
        result = client.get(path, headers=headers)
        assert result.status_code == 200
        return result.json()

    monkeypatch.delenv("INDEX_SNAPSHOT_AUTHORIZED", raising=False)
    assert get()["abstained"]
    monkeypatch.setenv("INDEX_SNAPSHOT_AUTHORIZED", "true")
    file = tmp_path / "index.json"
    monkeypatch.setenv("INDEX_SNAPSHOT_PATH", str(file))
    now = datetime.now(UTC)
    row = dict(
        name="SENSEX",
        close=100,
        source="BSE",
        source_timestamp=now.isoformat(),
        received_timestamp=now.isoformat(),
    )

    def publish(rows):
        file.write_bytes(json.dumps(rows).encode())
        monkeypatch.setenv(
            "INDEX_SNAPSHOT_SHA256", hashlib.sha256(file.read_bytes()).hexdigest()
        )
        return get()

    assert publish([row])["items"][0]["close"] == 100
    file.write_bytes(b"[]")
    assert get()["reason"] == "index_checksum_mismatch"
    assert publish([row, row])["abstained"]
    for delta in [-2, 2]:
        result = publish(
            [dict(row, source_timestamp=(now + timedelta(days=delta)).isoformat())]
        )
        assert result["abstained"] and all(x["close"] is None for x in result["items"])
