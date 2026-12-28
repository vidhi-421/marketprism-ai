import json
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import timedelta
from hashlib import sha256
from os import getenv
from pathlib import Path
from threading import Lock

import psycopg
from fastapi import HTTPException
from psycopg.types.json import Jsonb

from app.adapters.demo import MASTER, bars
from app.adapters.provider import demo_mode
from app.config import EVENT, RECEIVED, VERSION
from app.db.target import target
from app.models.bar import Bar
from app.services.history import daily

active_batch: ContextVar[psycopg.Connection | None] = ContextVar(
    "active_batch", default=None
)
worker_session = ContextVar("worker_session", default=False)
SOURCE = "local synthetic fixture"


@contextmanager
def connection(*, migration=False, worker=False):
    batch = active_batch.get()
    if batch is not None and not migration:
        yield batch
        return
    if target() == "memory":
        raise HTTPException(503, "Database unavailable")
    try:
        options = (
            {"sslmode": "verify-full"}
            if target() == "supabase"
            or getenv("APP_ENV", "development") != "development"
            else {}
        )
        with psycopg.connect(
            getenv("DATABASE_URL", ""),
            connect_timeout=4,
            prepare_threshold=None,
            **options,
        ) as db:
            if target() == "supabase" and not migration:
                db.execute(
                    "set local role marketprism_worker"
                    if worker or worker_session.get()
                    else "set local role marketprism_api"
                )
            db.execute("set local statement_timeout='5s'")
            yield db
    except psycopg.Error:
        raise HTTPException(503, "Database unavailable") from None


def seed(db, *, directory_only=False):
    for isin, item in MASTER.items():
        db.execute(
            "insert into marketprism.securities(isin,name,sector,status) values(%s,%s,%s,'DEMO') on conflict do nothing",
            (isin, item["name"], item["sector"]),
        )
        for ex, symbol in item["listings"].items():
            db.execute(
                "insert into marketprism.exchange_listings values(%s,%s,%s) on conflict do nothing",
                (isin, ex, symbol),
            )
    if directory_only:
        return
    for (isin, ex, period, _), bar in bars.items():
        for b in daily(bar) if period == "1D" else [bar]:
            db.execute(
                "insert into marketprism.price_bars values(%s,%s,%s,%s,%s,%s,false,%s,%s,%s,%s,%s) on conflict do nothing",
                (
                    isin,
                    ex,
                    period,
                    b.timestamp,
                    SOURCE,
                    b.timestamp + timedelta(seconds=1),
                    b.open,
                    b.high,
                    b.low,
                    b.close,
                    b.volume,
                ),
            )


def snapshot():
    if not demo_mode():
        raise HTTPException(503, "No eligible replay")
    if target() == "memory":
        return MASTER, bars
    with connection() as db:
        master = {}
        for isin, name, sector, ex, symbol in db.execute(
            "select isin,name,sector,exchange,symbol from marketprism.securities join marketprism.exchange_listings using(isin) where status='DEMO'"
        ):
            master.setdefault(
                isin, dict(isin=isin, name=name, sector=sector, listings={})
            )["listings"][ex] = symbol
        if master != MASTER:
            raise HTTPException(503, "Demo directory mismatch")
        data = {}
        for isin, ex, period, time, received, o, h, low_price, c, v in db.execute(
            "select isin,exchange,timeframe,event_time,received_time,open,high,low,close,volume from marketprism.price_bars where source=%s and adjusted=false and event_time<=%s order by event_time desc limit 1000",
            (SOURCE, EVENT),
        ):
            if received != time + timedelta(seconds=1):
                raise HTTPException(503, "Invalid receipt time")
            try:
                data[isin, ex, period, time] = Bar(
                    timestamp=time, open=o, high=h, low=low_price, close=c, volume=v
                )
            except ValueError:
                raise HTTPException(503, "Invalid candle")
        return master, data


memory = {}
lock = Lock()


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def record(isin, exchange, horizon, decision, payload):
    if target() == "memory":
        key = (isin, exchange, horizon, EVENT, VERSION, decision)
        with lock:
            row = memory.setdefault(key, (len(memory) + 1, payload.copy(), RECEIVED))
            if row[1] != payload:
                raise HTTPException(503, "Conflicting prediction")
            return row[0]
    with connection() as db:
        key = (isin, exchange, horizon, EVENT, VERSION, decision)
        db.execute(
            "insert into marketprism.demo_predictions(isin,exchange,horizon,source_timestamp,model_version,decision,received_timestamp,payload) values(%s,%s,%s,%s,%s,%s,%s,%s) on conflict do nothing",
            (*key, RECEIVED, Jsonb(payload)),
        )
        row = db.execute(
            "select id,payload from marketprism.demo_predictions where isin=%s and exchange=%s and horizon=%s and source_timestamp=%s and model_version=%s and decision=%s",
            key,
        ).fetchone()
        if row[1] != payload:
            raise HTTPException(503, "Conflicting prediction")
        return row[0]


def metrics(horizon):
    if not demo_mode():
        return dict(
            sample_size=0, accuracy=None, abstained=True, reason="INSUFFICIENT_EVIDENCE"
        )
    result = dict(
        sample_size=0, accuracy=None, abstained=True, reason="No evaluated outcomes"
    )
    if target() == "memory":
        return result
    with connection() as db:
        rows = db.execute(
            """select payload,actual from marketprism.demo_predictions p join marketprism.demo_results r on p.id=r.prediction_id
  where decision='issued' and model_version=%s and horizon=%s and observed_at=source_timestamp+
  case horizon when '5m' then interval '5 minutes' when '15m' then interval '15 minutes' when '1D' then interval '24 hours' when '1W' then interval '168 hours' end""",
            (VERSION, horizon),
        ).fetchall()
    if not rows:
        return result
    errors = [abs(p["base"]["price"] - float(a)) for p, a in rows]
    hits = sum(
        p["forecast_range"][0] <= float(a) <= p["forecast_range"][1] for p, a in rows
    )
    return dict(
        sample_size=len(rows),
        mae=sum(errors) / len(rows),
        interval_coverage=hits / len(rows),
        accuracy=None,
        abstained=True,
        reason="Persistence has no directional call",
    )


TABLES = {"delivery_events", "migrations", "worker_runs", "demo_indicators"} | set(
    "securities exchange_listings price_bars fundamentals evidence feature_snapshots forecasts forecast_outcomes watchlists notification_preferences automation_jobs audit_events demo_predictions demo_results".split()
)


MIGRATIONS = [
    ("securities", "schema.sql"),
    ("demo_predictions", "ledger.sql"),
    (None, "003_outcomes.sql"),
    (None, "004_access.sql"),
    (None, "005_delivery.sql"),
    (None, "006_worker.sql"),
    (None, "007_monitoring.sql"),
    (None, "008_internal_rls.sql"),
]


def verify(db):
    expected = {
        file: sha256(
            Path(__file__).with_name(file).read_text().strip().encode()
        ).hexdigest()
        for _, file in MIGRATIONS
    }
    if (
        dict(
            db.execute("select version,checksum from marketprism.migrations").fetchall()
        )
        != expected
    ):
        raise HTTPException(503, "Migration drift")

    present = {
        r[0]
        for r in db.execute(
            "select tablename from pg_tables where schemaname='marketprism'"
        )
    }
    if not TABLES <= present:
        raise HTTPException(503, "Database migration incomplete")

    secured = {
        r[0]
        for r in db.execute(
            "select tablename from pg_tables where schemaname='marketprism' and rowsecurity"
        )
    }
    if not TABLES <= secured:
        raise HTTPException(503, "Internal RLS incomplete")
    indexes = {
        r[0]
        for r in db.execute("""select i.relname from pg_index x join pg_class i on i.oid=x.indexrelid
        where i.relnamespace='marketprism'::regnamespace and x.indisvalid and x.indisready""")
    }
    if (
        not {"worker_runs_latest", "replay_bars_source_time", "issued_by_model_horizon"}
        <= indexes
    ):
        raise HTTPException(503, "Missing monitoring index")
    protected = {
        r[0]
        for r in db.execute("""select c.relname from pg_trigger t join pg_class c on c.oid=t.tgrelid
      where c.relnamespace='marketprism'::regnamespace and t.tgname='immutable' and t.tgenabled in ('O','A')
      and t.tgfoid='marketprism.deny_change()'::regprocedure""")
    }
    if (
        not {
            "forecasts",
            "forecast_outcomes",
            "demo_predictions",
            "demo_results",
            "delivery_events",
            "audit_events",
        }
        <= protected
    ):
        raise HTTPException(503, "Ledger protection unavailable")
    isolated = {
        r[0]
        for r in db.execute("""select relname from pg_class where relnamespace='marketprism'::regnamespace
        and relrowsecurity and relforcerowsecurity""")
    }
    if not {"watchlists", "notification_preferences", "delivery_events"} <= isolated:
        raise HTTPException(503, "Row protection unavailable")


def health():
    if target() == "memory":
        return "in-memory"
    with connection() as db:
        verify(db)
    return "connected"


def local_demo():
    try:
        return getenv("APP_ENV", "development") == "development" and target() == "local"
    except HTTPException:
        return False


def initialize():
    if target() == "memory":
        raise SystemExit("Set DATABASE_URL first")
    with connection(migration=True) as db:
        migrate(db)
        if demo_mode() and local_demo():
            seed(db)


def migrate(db):
    db.execute("select pg_advisory_xact_lock(307133)")
    db.execute("create schema if not exists marketprism")
    db.execute(
        "create table if not exists marketprism.migrations(version text primary key,checksum text not null,applied_at timestamptz default now())"
    )
    for table, file in MIGRATIONS:
        sql = Path(__file__).with_name(file).read_text().strip()
        digest = sha256(sql.encode()).hexdigest()
        old = db.execute(
            "select checksum from marketprism.migrations where version=%s", (file,)
        ).fetchone()
        if old:
            if old[0] != digest:
                raise RuntimeError("Migration checksum mismatch")
            continue
        if (
            table
            and db.execute(
                "select to_regclass(%s)", ("marketprism." + table,)
            ).fetchone()[0]
        ):
            raise RuntimeError("Unregistered schema requires verified baseline")
        db.execute(
            sql.removeprefix("begin;")
            .removesuffix("commit;")
            .replace("create schema marketprism;", "")
        )
        db.execute(
            "insert into marketprism.migrations(version,checksum) values(%s,%s)",
            (file, digest),
        )
    verify(db)


if __name__ == "__main__":
    initialize()
