"""Reserve an operator-reviewed worst-case credit ceiling per HTTP attempt."""

import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path


def _reserve_postgres(daily, total):
    from app.db.store import active_batch, connection

    # Commit independently of any outer request transaction, before HTTP.
    token = active_batch.set(None)
    try:
        with connection() as db:
            db.execute("select pg_advisory_xact_lock(471209, 1)")
            row = db.execute(
                """with usage as (
                    select count(*) as lifetime, count(*) filter (
                        where utc_day=(clock_timestamp() at time zone 'UTC')::date
                    ) as today from marketprism_budget.reservations
                )
                insert into marketprism_budget.reservations(slot,day_slot)
                select lifetime+1,today+1 from usage where today < %s and lifetime < %s
                returning slot""",
                (daily, total),
            ).fetchone()
            if not row:
                raise PermissionError("Budget exhausted")
    finally:
        active_batch.reset(token)


def reserve():
    ledger = os.environ["ADAPTION_BUDGET_DB"]
    attempt, daily, total = [
        int(os.environ["ADAPTION_" + k + "_UNITS"])
        for k in ("REQUEST", "DAILY", "TOTAL")
    ]
    if not 0 < attempt <= daily <= total:
        raise ValueError
    if ledger == "postgres":
        if attempt != 1 or daily > 10 or total > 100:
            raise ValueError
        return _reserve_postgres(daily, total)
    path = Path(ledger)
    if (
        os.getenv("RENDER_EXTERNAL_HOSTNAME")
        or not path.is_absolute()
        or not path.parent.is_dir()
    ):
        raise ValueError
    day = datetime.now(UTC).date().isoformat()
    with closing(sqlite3.connect(path, timeout=1)) as db, db:
        db.execute("begin immediate")
        db.execute(
            "create table if not exists reservations(day text primary key, units integer not null, attempts integer not null)"
        )
        used, lifetime = db.execute(
            "select coalesce(sum(case when day=? then units else 0 end),0),coalesce(sum(units),0) from reservations",
            (day,),
        ).fetchone()
        if used + attempt > daily or lifetime + attempt > total:
            raise PermissionError("Budget exhausted")
        db.execute(
            "insert into reservations values(?,?,1) on conflict(day) do update set units=units+excluded.units,attempts=attempts+1",
            (day, attempt),
        )
