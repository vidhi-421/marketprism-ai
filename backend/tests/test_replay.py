import hashlib
import json
import os
import secrets
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.adapters.demo import ISIN
from app.config import allowed_origins
from app.db import store
from app.main import app
from app.workers.evaluate import evaluate

client = TestClient(app)
root = "/v1/securities/" + ISIN


def test_origins(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert allowed_origins() == []
    for invalid in ["*", "http://example.org", "https://example.org/path"]:
        monkeypatch.setenv("CORS_ORIGINS", invalid)
        with pytest.raises(ValueError):
            allowed_origins()


def test_history():
    rows = client.get(root + "/candles?limit=60").json()["candles"]
    assert len({r["timestamp"] for r in rows}) == 60
    assert all(r["volume"] > 0 for r in rows)
    out = client.get(root + "/indicators").json()
    assert out["data_status"] == "DEMO"
    values = out["indicators"]
    assert values["sma20"] == sum(r["close"] for r in rows[-20:]) / 20
    assert 0 <= values["rsi14_simple"] <= 100
    assert client.get(root + "/candles?limit=61").status_code == 422
    assert client.get("/v1/market/overview").json()["listing_count"] == 2


def test_unavailable(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://127.0.0.1:1/unavailable")
    response = client.get("/ready")
    assert response.status_code == 503 and response.json()["abstained"]
    assert client.get("/health").status_code == 200


def test_database(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires empty disposable PostgreSQL database")
    with psycopg.connect(url) as db:
        assert db.execute("select to_regnamespace('marketprism')").fetchone()[0] is None
    monkeypatch.setenv("DATABASE_URL", url)
    store.initialize()
    store.initialize()
    assert store.health() == "connected"
    users = [str(uuid.uuid4()) for _ in range(2)]
    tokens = [secrets.token_urlsafe(32) for _ in users]
    monkeypatch.setenv(
        "PRIVATE_USERS",
        json.dumps(
            {u: hashlib.sha256(t.encode()).hexdigest() for u, t in zip(users, tokens)}
        ),
    )
    headers = [{"Authorization": "Bearer " + t} for t in tokens]
    path = "/v1/private/watchlist"
    assert client.get(root).status_code == 401
    assert client.put(path + "/" + ISIN, headers=headers[0]).status_code == 200
    assert client.get(path, headers=headers[0]).json()["items"] == [ISIN]
    assert client.get(path, headers=headers[1]).json()["items"] == []
    hook = secrets.token_urlsafe(32)
    monkeypatch.setenv(
        "HOOK_USERS", json.dumps({users[0]: hashlib.sha256(hook.encode()).hexdigest()})
    )
    auth = {"Authorization": "Bearer " + hook}
    pref = "/v1/private/notifications"
    route = "/v1/hooks/news-event"
    assert (
        client.post(
            route, headers=headers[0], json={"event_id": str(uuid.uuid4())}
        ).status_code
        == 401
    )
    assert (
        client.post(
            route, headers=auth, json={"event_id": str(uuid.uuid4())}
        ).status_code
        == 403
    )
    assert (
        client.put(pref, headers=headers[0], json={"consent": True}).status_code == 200
    )
    for kind in [
        "morning-market-summary",
        "evening-market-summary",
        "watchlist-event",
        "forecast-update",
        "news-event",
        "prediction-evaluation-completed",
    ]:
        payload = {"event_id": str(uuid.uuid4())}
        result = client.post("/v1/hooks/" + kind, headers=auth, json=payload).json()
        assert result["status"] == "dry_run" and not result["sent"]
    assert (
        client.post(route, headers=auth, json=payload).json()["status"] == "duplicate"
    )
    client.put(pref, headers=headers[0], json={"consent": False})
    assert (
        client.post(
            route, headers=auth, json={"event_id": str(uuid.uuid4())}
        ).status_code
        == 403
    )
    monkeypatch.delenv("PRIVATE_USERS")
    assert client.get("/ready").status_code == 200
    assert client.get(root + "/indicators").status_code == 200
    pid = client.get(root + "/forecast").json()["prediction_id"]
    assert pid and client.get(root + "/research").json()["prediction_id"] == pid
    with psycopg.connect(url) as db:
        db.execute(
            "insert into marketprism.price_bars select isin,exchange,horizon,source_timestamp+interval '24 hours','local synthetic fixture',received_timestamp+interval '24 hours',false,100,103,99,102,50 from marketprism.demo_predictions"
        )
        db.execute(
            "delete from marketprism.price_bars where timeframe='1D' and exchange='NSE' and event_time=(select min(event_time) from marketprism.price_bars)"
        )
    assert evaluate() == 1 and evaluate() == 0
    with psycopg.connect(url) as db:
        outcome = db.execute(
            "select direction_correct,absolute_error,percentage_error,interval_hit from marketprism.demo_results"
        ).fetchone()
        assert outcome[:2] == (False, 2) and outcome[2] > 0 and outcome[3]
        payload = db.execute(
            "select payload from marketprism.demo_predictions"
        ).fetchone()[0]
        assert payload["disclaimer"] and payload[
            "data_snapshot_id"
        ] == store.fingerprint(payload["data"])
    with pytest.raises(psycopg.errors.RaiseException), psycopg.connect(url) as db:
        db.execute("delete from marketprism.demo_predictions")
    assert client.get(root + "/indicators").status_code == 503
    metrics = client.get("/v1/accuracy").json()
    assert (
        metrics["mae"] == 2
        and metrics["interval_coverage"] == 1
        and metrics["accuracy"] is None
    )

    from unittest.mock import patch

    from app.adapters.provider import Replay
    from app.workers.schedule import once, pipeline

    with patch(
        "socket.socket.connect", side_effect=AssertionError("External connection")
    ):
        result = once()
        assert result["forecasts_checked"] == 8 and result["bars"] == 134
        assert pipeline(Replay())["evaluated"] == 0
    assert client.get("/v1/monitor/automation").json()["status"] == "DEMO"
    with psycopg.connect(url) as db:
        assert (
            db.execute("select count(*) from marketprism.demo_predictions").fetchone()[
                0
            ]
            == 8
        )
        assert (
            db.execute("select count(*) from marketprism.demo_indicators").fetchone()[0]
            == 2
        )
        db.execute("update marketprism.migrations set checksum='changed'")
    assert client.get("/ready").status_code == 503


def test_local_seeding(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://db.example.org/prism")
    assert not store.local_demo()
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/prism")
    monkeypatch.setenv("APP_ENV", "production")
    assert not store.local_demo()


def test_snapshot_ids():
    a = client.get(root + "/forecast").json()
    b = client.get(root + "/forecast?exchange=BSE").json()
    assert (
        a["data_snapshot_id"] != b["data_snapshot_id"]
        and a["feature_snapshot_id"] != b["feature_snapshot_id"]
    )


def test_limits():
    from fastapi import HTTPException

    from app.api.private import throttle

    uid = str(uuid.uuid4())
    throttle(uid, 1)
    with pytest.raises(HTTPException) as exc:
        throttle(uid, 1)
    assert exc.value.status_code == 429


def test_hooks_disabled():
    assert client.post("/v1/hooks/news-event").status_code == 503
