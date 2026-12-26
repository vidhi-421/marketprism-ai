"""Connection contract tests and rollback-only local catalog probes."""

import os
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import psycopg
import pytest
from fastapi import HTTPException

from app.db import store
from app.db.catalog import verify_storage


def test_session_pool_contract(monkeypatch):
    # Validate session-pool configuration without resolving or contacting a host.
    ref = "a" * 20
    for key in ("PGHOSTADDR", "PGSERVICE", "SUPABASE_SERVICE_ROLE_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("SUPABASE_URL", f"https://{ref}.supabase.co")
    prefix = f"postgresql://reader.{ref}@fixture.pooler.supabase.com:"
    monkeypatch.setenv("DATABASE_URL", prefix + "5432/postgres")
    spy = MagicMock()
    monkeypatch.setattr(store.psycopg, "connect", spy)
    with store.connection() as db:
        assert spy.call_args.kwargs == dict(
            connect_timeout=4, prepare_threshold=None, sslmode="verify-full"
        )
        assert [call.args[0] for call in db.execute.call_args_list] == [
            "set local role marketprism_api",
            "set local statement_timeout='5s'",
        ]
    spy.side_effect = psycopg.OperationalError("internal diagnostic")
    with pytest.raises(HTTPException) as error:
        with store.connection():
            pytest.fail("Unreachable")
    assert (
        error.value.status_code == 503 and error.value.detail == "Database unavailable"
    )
    monkeypatch.setenv("DATABASE_URL", prefix + "6543/postgres")
    with pytest.raises(HTTPException):
        store.target()


def test_local_archive_integrity(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires disposable local PostgreSQL")
    monkeypatch.setenv("DATABASE_URL", url)
    assert store.local_demo()
    root = Path(store.__file__).parent
    with psycopg.connect(url) as db:
        try:
            store.migrate(db)
            store.migrate(db)
            for name in (
                "runtime_roles",
                "009_notifications",
                "notification_access",
                "010_kapso_sandbox",
                "coverage",
                "research",
                "nse",
                "intelligence",
                "releases",
                "funds",
            ):
                db.execute((root / (name + ".sql")).read_text())
            verify_storage(db)
            with pytest.raises(ValueError, match="Sandbox privilege"), db.transaction():
                db.execute(
                    "grant update on marketprism.kapso_events to marketprism_sandbox"
                )
                verify_storage(db)
            with pytest.raises(ValueError, match="Foreign key drift"), db.transaction():
                db.execute(
                    "alter table marketprism.feature_snapshots rename column exchange to other_exchange"
                )
                verify_storage(db)
            with (
                pytest.raises(ValueError, match="Missing extension index"),
                db.transaction(),
            ):
                db.execute(
                    "alter index marketprism_quant.quant_recent rename to other_index"
                )
                verify_storage(db)
            verify_storage(db)
            # Owner fixture. Verify an atomic snapshot, prediction and outcome chain.
            isin = "INDEMO000001"
            db.execute(
                "insert into marketprism.securities(isin,name) values(%s,'fixture')",
                (isin,),
            )
            db.execute(
                "insert into marketprism.exchange_listings values(%s,'NSE','FIXTURE')",
                (isin,),
            )
            snapshot = db.execute(
                "insert into marketprism.feature_snapshots(isin,exchange,as_of,features) values(%s,'NSE',now(),'{}') returning id",
                (isin,),
            ).fetchone()[0]
            forecast = db.execute(
                "insert into marketprism.forecasts(snapshot,horizon,model_version,status) values(%s,'1D','fixture','DEMO') returning id",
                (snapshot,),
            ).fetchone()[0]
            db.execute(
                "insert into marketprism.forecast_outcomes(forecast_id,evaluation_time) values(%s,now())",
                (forecast,),
            )
            with pytest.raises(psycopg.errors.UniqueViolation), db.transaction():
                db.execute(
                    "insert into marketprism.forecast_outcomes(forecast_id,evaluation_time) values(%s,now())",
                    (forecast,),
                )
            with pytest.raises(psycopg.errors.ForeignKeyViolation), db.transaction():
                db.execute(
                    "insert into marketprism.forecasts(snapshot,horizon,model_version,status) values(-1,'1D','fixture','DEMO')"
                )
            with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
                db.execute(
                    "insert into marketprism.forecasts(snapshot,horizon,model_version,status,probability_up) values(%s,'1D','fixture','DEMO',2)",
                    (snapshot,),
                )
            with pytest.raises(psycopg.errors.InsufficientPrivilege), db.transaction():
                db.execute("set local role marketprism_api")
                db.execute("select * from marketprism.kapso_events")
            with pytest.raises(psycopg.errors.InsufficientPrivilege), db.transaction():
                db.execute("set local role marketprism_sandbox")
                db.execute(
                    "update marketprism.notification_profiles set phone_verified=true"
                )
        finally:
            db.rollback()
    # Reuse one physical session. Transaction-local identity must not leak.
    with psycopg.connect(url, autocommit=True) as db:
        uid = str(uuid4())
        with db.transaction():
            db.execute("select set_config('marketprism.uid',%s,true)", (uid,))
            assert (
                db.execute("select current_setting('marketprism.uid')").fetchone()[0]
                == uid
            )
        with db.transaction():
            assert not db.execute(
                "select current_setting('marketprism.uid',true)"
            ).fetchone()[0]
        with pytest.raises(psycopg.errors.QueryCanceled), db.transaction():
            db.execute("set local statement_timeout='25ms'")
            db.execute("select pg_sleep(0.3)")
        assert db.execute("select 1").fetchone()[0] == 1
