import hashlib
import json
import os
import secrets
import uuid
from contextlib import contextmanager
from pathlib import Path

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
    monkeypatch.setenv("DATABASE_URL", url)
    if not store.local_demo():
        pytest.fail("Disposable local database required")
    with psycopg.connect(url) as db:
        assert db.execute("select to_regnamespace('marketprism')").fetchone()[0] is None
    monkeypatch.setenv("DATABASE_URL", url)
    store.initialize()
    store.initialize()
    assert store.health() == "connected"
    with psycopg.connect(url) as db:
        db.execute(Path(store.__file__).with_name("runtime_roles.sql").read_text())
        assert db.execute("select count(*) from marketprism.migrations").fetchone()[
            0
        ] == len(store.MIGRATIONS)
        assert (
            db.execute("""select count(*) from pg_index i join pg_class c on c.oid=i.indrelid
            where c.relnamespace='marketprism'::regnamespace and indisprimary and indisvalid""").fetchone()[
                0
            ]
            == len(store.TABLES)
        )
        for role in ("marketprism_api", "marketprism_worker"):
            assert db.execute(
                "select rolcanlogin,rolsuper,rolbypassrls from pg_roles where rolname=%s",
                (role,),
            ).fetchone() == (False, False, False)
            for table in ["demo_predictions", "demo_results"]:
                assert not db.execute(
                    "select has_table_privilege(%s,%s,'DELETE,UPDATE,TRUNCATE')",
                    (role, "marketprism." + table),
                ).fetchone()[0]
        assert not db.execute(
            "select has_table_privilege('marketprism_worker','marketprism.watchlists','SELECT')"
        ).fetchone()[0]
        assert not db.execute(
            "select has_table_privilege('marketprism_api','marketprism.demo_results','INSERT')"
        ).fetchone()[0]
    connect = psycopg.connect
    role = "marketprism_api"

    @contextmanager
    def restricted(*args, **kwargs):
        with connect(*args, **kwargs) as session:
            session.execute(
                psycopg.sql.SQL("set local role {}").format(
                    psycopg.sql.Identifier(role)
                )
            )
            yield session

    with monkeypatch.context() as scoped:
        scoped.setattr(psycopg, "connect", restricted)
        for path in [
            "/health",
            "/ready",
            "/v1/monitor/database",
            "/v1/monitor/automation",
            "/v1/reliability/status",
            root + "/forecast",
        ]:
            response = client.get(path)
            assert (
                response.status_code == 200 and response.json()["data_status"] == "DEMO"
            )
    with connect(url) as db:
        assert db.execute(
            "select count(*) from pg_tables where schemaname='marketprism' and rowsecurity"
        ).fetchone()[0] == len(store.TABLES)
        db.execute("set local role marketprism_api")
        assert (
            db.execute("select count(*) from marketprism.securities").fetchone()[0] == 1
        )
        db.execute("reset role")
        db.execute("set local role marketprism_worker")
        assert (
            db.execute("select count(*) from marketprism.price_bars").fetchone()[0]
            == 134
        )
        scoped.setenv("RESEARCH_CHAT_MODE", "demo")
        chat = client.post("/v1/chat/research", json={"question": "market overview"})
        assert chat.status_code == 200
        with connect(url) as owner:
            details = owner.execute(
                "select details from marketprism.audit_events where request_id=%s",
                (chat.json()["request_id"],),
            ).fetchone()[0]
            assert details["action"] == "research_chat"
            assert set(details) == {
                "action",
                "request_id",
                "data_status",
                "locale",
                "tool",
                "reason",
                "received_timestamp",
            }
    with psycopg.connect(url) as db:
        for sql in ("009_notifications.sql", "notification_access.sql"):
            db.execute(Path(store.__file__).with_name(sql).read_text())
        assert not db.execute(
            "select has_column_privilege('marketprism_api','marketprism.notification_profiles','phone_e164','SELECT')"
        ).fetchone()[0]
    from app.workers.verify_staging import verify_catalog, verify_staging_login

    with restricted(url) as probe:
        probe.execute("set transaction read only")
        verify_catalog(probe)
        # Switching a local owner to the API group cannot qualify as staging.
        with pytest.raises(ValueError, match="Unsafe staging session"):
            verify_staging_login(probe)
    with connect(url) as owner:
        owner.execute(
            "grant update on marketprism.demo_predictions to marketprism_worker"
        )
        owner.execute("set local role marketprism_api")
        owner.execute("set transaction read only")
        with pytest.raises(ValueError, match="Unsafe table access"):
            verify_catalog(owner)
        owner.rollback()
    with connect(url) as owner:
        owner.execute(
            "alter policy own_watchlist on marketprism.watchlists using (true)"
        )
        owner.execute("set local role marketprism_api")
        owner.execute("set transaction read only")
        with pytest.raises(ValueError, match="isolation policy"):
            verify_catalog(owner)
        owner.rollback()
    for change, reason in [
        (
            "alter policy own_watchlist on marketprism.watchlists to marketprism_worker",
            "isolation policy",
        ),
        ("grant marketprism_api to marketprism_worker", "Excess runtime"),
        ("grant create on schema marketprism to marketprism_api", "Excess runtime"),
        (
            "grant select(phone_verified) on marketprism.notification_profiles to marketprism_api",
            "Notification protection",
        ),
        (
            "drop index marketprism.worker_runs_latest; create index worker_runs_latest on marketprism.worker_runs(finished_at asc)",
            "index definition",
        ),
    ]:
        with connect(url) as owner:
            owner.execute(change)
            owner.execute("set local role marketprism_api")
            owner.execute("set transaction read only")
            with pytest.raises(ValueError, match=reason):
                verify_catalog(owner)
            owner.rollback()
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
    with restricted(url) as db:
        db.execute("select set_config('marketprism.uid',%s,true)", (users[1],))
        assert not db.execute("select * from marketprism.watchlists").fetchall()
    with pytest.raises(psycopg.errors.InsufficientPrivilege), restricted(url) as db:
        db.execute("select set_config('marketprism.uid',%s,true)", (users[1],))
        db.execute("insert into marketprism.watchlists values(%s,%s)", (users[0], ISIN))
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
    assert (
        client.put(pref, headers=headers[0], json={"consent": True}).status_code == 200
    )
    with monkeypatch.context() as scoped:
        scoped.setattr(psycopg, "connect", restricted)
        profile = "/v1/notifications/preferences"
        assert (
            client.put(profile, headers=headers[0], json={"consent": True}).status_code
            == 200
        )
        assert client.get(profile, headers=headers[0]).json()["consent"]
        assert not client.get(profile, headers=headers[1]).json()["consent"]
        assert (
            client.post("/v1/notifications/unsubscribe", headers=headers[0]).status_code
            == 200
        )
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
        role = "marketprism_worker"
        with patch("psycopg.connect", restricted):
            result = once()
            assert once()["status"] in ("duplicate", "DEMO")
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
        db.execute(
            "update marketprism.worker_runs set finished_at=now()-interval '5 minutes'"
        )
    assert client.get("/v1/monitor/automation").json()["status"] == "stale"
    with psycopg.connect(url) as db:
        db.execute("drop index marketprism.worker_runs_latest")
    assert client.get("/v1/monitor/database").status_code == 503
    with psycopg.connect(url) as db:
        db.execute(
            "create index worker_runs_latest on marketprism.worker_runs(finished_at desc)"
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


def test_render_origin_is_service_specific(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "marketprism-ai.onrender.com")
    assert allowed_origins() == ["https://marketprism-ai-frontend.vercel.app"]
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "other.onrender.com")
    assert allowed_origins() == []
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "marketprism-ai.onrender.com")
    monkeypatch.setenv("CORS_ORIGINS", "")
    assert allowed_origins() == []
