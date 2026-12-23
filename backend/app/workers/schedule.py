"""One scheduled process per deployment. No outbound delivery."""

import argparse
import json
import logging
import subprocess
import sys
import time
from typing import get_args

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from app.adapters.demo import MASTER, bars
from app.adapters.provider import Provider, configured
from app.api.routes import publish
from app.config import EVENT, MAX_AGE, RECEIVED, VERSION
from app.db import store
from app.models.bar import Interval
from app.services.history import daily, indicators
from app.services.quality import ingest, retrieve
from app.services.research import Horizon
from app.workers.evaluate import evaluate


def collect(provider: Provider):
    series = {}
    for isin, item in MASTER.items():
        for exchange in item["listings"]:
            for period in get_args(Interval):
                last = bars.get((isin, exchange, period, EVENT))
                if not last:
                    raise HTTPException(503, "Missing replay snapshot")
                expected = daily(last) if period == "1D" else [last]
                quotes = retrieve(
                    lambda: provider.history(
                        isin, exchange, period, expected[0].timestamp, EVENT
                    )
                )
                if any(
                    (q.isin, q.exchange, q.interval, q.source, q.data_status)
                    != (isin, exchange, period, store.SOURCE, "DEMO")
                    for q in quotes
                ):
                    raise HTTPException(503, "Invalid replay source")
                ingest({}, quotes, [b.timestamp for b in expected], RECEIVED, MAX_AGE)
                if [q.bar for q in quotes] != expected:
                    raise HTTPException(503, "Replay mismatch")
                series[isin, exchange, period] = quotes
    return series


def persist(series):
    with store.connection() as db:
        for (isin, exchange, period), quotes in series.items():
            with db.cursor() as cursor:
                cursor.executemany(
                    """insert into marketprism.price_bars
    (isin,exchange,timeframe,event_time,source,received_time,adjusted,open,high,low,close,volume)
    values(%s,%s,%s,%s,%s,%s,false,%s,%s,%s,%s,%s) on conflict do nothing""",
                    [
                        (
                            isin,
                            exchange,
                            period,
                            q.source_timestamp,
                            q.source,
                            q.received_timestamp,
                            q.bar.open,
                            q.bar.high,
                            q.bar.low,
                            q.bar.close,
                            q.bar.volume,
                        )
                        for q in quotes
                    ],
                )
            if period == "1D":
                values = indicators([q.bar for q in quotes])
                db.execute(
                    "insert into marketprism.demo_indicators values(%s,%s,%s,%s,%s) on conflict do nothing",
                    (isin, exchange, EVENT, VERSION, Jsonb(values)),
                )


def pipeline(provider):
    series = collect(provider)
    persist(series)
    snapshot = store.snapshot()
    for (isin, exchange, period), quotes in series.items():
        if any(
            snapshot[1].get((isin, exchange, period, q.source_timestamp)) != q.bar
            for q in quotes
        ):
            raise HTTPException(503, "Stored candle conflict")
    issued = abstained = 0
    for isin, item in snapshot[0].items():
        for exchange in item["listings"]:
            for horizon in get_args(Horizon):
                try:
                    publish(isin, exchange, horizon, "english", snapshot)
                    issued += 1
                except HTTPException as exc:
                    if not exc.headers or "X-Reliability" not in exc.headers:
                        raise
                    abstained += 1
    return dict(
        status="ABSTAINED" if abstained else "DEMO",
        bars=sum(map(len, series.values())),
        forecasts_checked=issued,
        abstained=abstained,
        evaluated=evaluate(),
    )


def once(*, hosted_demo=False):
    provider = configured()
    if hosted_demo:
        if store.target() != "supabase":
            raise RuntimeError("Dedicated Supabase database required")
    elif not store.local_demo():
        raise RuntimeError("Local replay database required")
    token = store.worker_session.set(True)
    try:
        return run_slot(provider)
    finally:
        store.worker_session.reset(token)


def run_slot(provider):
    store.health()
    with store.connection() as db:
        if not db.execute("select pg_try_advisory_xact_lock(307134)").fetchone()[0]:
            return {"status": "busy"}
        slot = db.execute(
            "select floor(extract(epoch from now())/60)::bigint"
        ).fetchone()[0]
        if db.execute(
            "select 1 from marketprism.worker_runs where slot=%s", (slot,)
        ).fetchone():
            return {"status": "duplicate"}
        try:
            # A savepoint rolls back partial batches while retaining the failure summary.
            with db.transaction():
                token = store.active_batch.set(db)
                try:
                    result = pipeline(provider)
                finally:
                    store.active_batch.reset(token)
        except Exception as exc:
            result = dict(
                status="ABSTAINED"
                if isinstance(exc, (ValueError, HTTPException))
                else "UNAVAILABLE",
                failure=type(exc).__name__,
            )
        db.execute(
            "insert into marketprism.worker_runs(slot,summary) values(%s,%s)",
            (slot, Jsonb(result)),
        )
    if "failure" in result:
        logging.error(json.dumps(result))
        raise RuntimeError("Worker failed")
    return result


def schedule():
    while True:
        start = time.monotonic()
        try:
            subprocess.run(
                [sys.executable, "-m", "app.workers.schedule", "--once"],
                check=True,
                timeout=50,
            )
        except (subprocess.SubprocessError, OSError) as exc:
            logging.error("worker failure %s", type(exc).__name__)
        time.sleep(max(0, 60 - (time.monotonic() - start)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--hosted-demo", action="store_true")
    args = parser.parse_args()
    if args.hosted_demo and not args.once:
        parser.error("Hosted replay is one-shot only")
    if args.once:
        try:
            print(json.dumps(once(hosted_demo=args.hosted_demo)))
        except Exception as exc:
            logging.error("worker stopped %s", type(exc).__name__)
            sys.exit(1)
    else:
        schedule()
