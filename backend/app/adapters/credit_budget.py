"""Reserve an operator-reviewed worst-case credit ceiling per HTTP attempt."""

import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path


def reserve():
    path = Path(os.environ["ADAPTION_BUDGET_DB"])
    if not path.is_absolute() or not path.parent.is_dir():
        raise ValueError
    attempt, daily, total = [
        int(os.environ["ADAPTION_" + k + "_UNITS"])
        for k in ("REQUEST", "DAILY", "TOTAL")
    ]
    if not 0 < attempt <= daily <= total:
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
