"""Evaluate only exact, already-ingested synthetic closes. Never interpolate."""

from os import getenv

from app.db.store import SOURCE, connection


def evaluate():
    if not getenv("DATABASE_URL"):
        raise RuntimeError("DATABASE_URL required")
    with connection(worker=True) as db:
        return db.execute(
            """insert into marketprism.demo_results(prediction_id,observed_at,actual,source)
  select p.id,b.event_time,b.close,b.source
  from marketprism.demo_predictions p join marketprism.price_bars b
  on p.isin=b.isin and p.exchange=b.exchange and b.timeframe=p.horizon
  and b.event_time=p.source_timestamp+
  case p.horizon when '5m' then interval '5 minutes' when '15m' then interval '15 minutes'
  when '1D' then interval '24 hours' when '1W' then interval '168 hours' end
  where p.decision='issued' and b.source=%s and not b.adjusted and b.received_time>=b.event_time
  on conflict do nothing""",
            (SOURCE,),
        ).rowcount


if __name__ == "__main__":
    print(evaluate())
