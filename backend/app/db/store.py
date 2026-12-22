from contextlib import contextmanager
from datetime import timedelta
from os import getenv
from pathlib import Path

import psycopg
from fastapi import HTTPException
from psycopg.types.json import Jsonb

from app.adapters.demo import MASTER, bars
from app.config import EVENT, RECEIVED, VERSION
from app.models.bar import Bar
from app.services.history import daily

SOURCE = "local synthetic fixture"


@contextmanager
def connection():
    try:
        options = (
            {"sslmode": "verify-full"}
            if getenv("APP_ENV", "development") != "development"
            else {}
        )
        with psycopg.connect(
            getenv("DATABASE_URL", ""),
            connect_timeout=4,
            prepare_threshold=None,
            **options,
        ) as db:
            db.execute("set local statement_timeout='5s'")
            yield db
    except psycopg.Error as exc:
        raise HTTPException(503, "Database unavailable") from exc


def seed(db):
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
    if not getenv("DATABASE_URL"):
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


def record(isin, exchange, horizon, decision, payload):
    if not getenv("DATABASE_URL"):
        return None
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
    result = dict(
        sample_size=0, accuracy=None, abstained=True, reason="No evaluated outcomes"
    )
    if not getenv("DATABASE_URL"):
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


def initialize():
    if not getenv("DATABASE_URL"):
        raise SystemExit("Set DATABASE_URL first")
    with connection() as db:
        for table, file in [
            ("securities", "schema.sql"),
            ("demo_predictions", "ledger.sql"),
        ]:
            if not db.execute(
                "select to_regclass(%s)", ("marketprism." + table,)
            ).fetchone()[0]:
                sql = Path(__file__).with_name(file).read_text().strip()
                db.execute(sql.removeprefix("begin;").removesuffix("commit;"))
        seed(db)


if __name__ == "__main__":
    initialize()
