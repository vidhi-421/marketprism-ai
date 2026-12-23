"""Opt-in one-shot NSE archive import. No automatic polling or fallback requests."""

import argparse
import asyncio
import json
import re
from datetime import date, datetime, time
from os import getenv
from pathlib import Path

import httpx
from fastapi import HTTPException

from app.adapters import nse_files as files
from app.adapters.exchanges import IST
from app.db.store import connection
from app.workers.coverage import append_daily, replace_master


def reserve(db):
    # Commit separately from ingestion so malformed responses and timeouts consume a slot.
    if not db.execute("""update marketprism_coverage.nse_gate
        set next_request=clock_timestamp()+interval '5 minutes'
        where singleton and next_request<=clock_timestamp() returning singleton""").fetchone():
        raise files.Abstain("rate_limited")


def receipt(db, kind, day, expected=None):
    record = db.execute(
        """select source_url,last_modified,received,sha256,accepted
        from marketprism_coverage.nse_receipts where kind=%s and source_day=%s""",
        (kind, day),
    ).fetchone()
    if not record:
        return None
    source, modified, received, digest, count = record
    if expected and expected != digest:
        raise files.Abstain("conflicting_checksum")
    return dict(
        source=source,
        source_timestamp=day,
        last_modified=modified,
        received_timestamp=received,
        sha256=digest,
        accepted=count,
        duplicate=True,
    )


def persist(db, kind, meta, items):
    db.execute("set local statement_timeout='60s'")
    db.execute("select pg_advisory_xact_lock(307135)")
    day = meta["source_timestamp"]
    previous = receipt(db, kind, day, meta["sha256"])
    if previous:
        return previous
    received = meta["received_timestamp"]
    if kind == "master":
        old_count = db.execute(
            "select count(*) from marketprism_coverage.listings where exchange='NSE'"
        ).fetchone()[0]
        if len(items) < 0.95 * old_count:
            raise files.Abstain("unexpected_master_shrinkage")
        count = replace_master(
            db, "NSE", items, day, "NSE security master", received=received
        )
    else:
        count = append_daily(db, items, received)
    db.execute(
        """insert into marketprism_coverage.nse_receipts
        (kind,source_day,source_url,last_modified,received,sha256,accepted)
        values(%s,%s,%s,%s,%s,%s,%s)""",
        (
            kind,
            day,
            meta["source"],
            meta["last_modified"],
            received,
            meta["sha256"],
            count,
        ),
    )
    return dict(**meta, accepted=count, duplicate=False)


def retrieve(kind, day=None, expected=None):
    if getenv("NSE_ARCHIVE_AUTHORIZED") != "true":
        raise files.Abstain("authorization_required")
    if expected is not None and not re.fullmatch("[0-9a-f]{64}", expected):
        raise files.Abstain("invalid_checksum")
    now = datetime.now(IST)
    if kind == "eod":
        day = day or now.date()
        if day > now.date() or day == now.date() and now.time() < time(16, 30):
            raise files.Abstain("session_not_complete")
    files.url(kind, day)
    with connection(migration=True) as db:
        if day:
            previous = receipt(db, kind, day, expected)
            if previous:
                return previous
        reserve(db)
    try:
        data, meta = asyncio.run(files.download(kind, day, expected))
    except files.Abstain as exc:
        if exc.delay:
            with connection(migration=True) as db:
                db.execute(
                    """update marketprism_coverage.nse_gate
                    set next_request=greatest(next_request,clock_timestamp()+%s*interval '1 second')
                    where singleton""",
                    (min(exc.delay, 31536000),),
                )
        raise
    items = files.parse(kind, meta["source_timestamp"], data)
    with connection(migration=True) as db:
        return persist(db, kind, meta, items)


def run(kind, day=None, expected=None):
    result = dict(
        exchange="NSE",
        kind=kind,
        source="NSE official archive",
        source_timestamp=None,
        received_timestamp=None,
        data_status="UNAVAILABLE",
        abstained=True,
    )
    try:
        result.update(retrieve(kind, day, expected))
        result.update(data_status="HISTORICAL", abstained=False)
    except files.Abstain as exc:
        result["reason"] = str(exc)
    except (TimeoutError, httpx.TimeoutException):
        result["reason"] = "timeout"
    except httpx.HTTPError:
        result["reason"] = "transport_failure"
    except HTTPException:
        result["reason"] = "database_unavailable_or_conflict"
    except Exception:
        # Never print provider bodies, database details or raw validation errors.
        result["reason"] = "invalid_or_conflicting_input"
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["install", "master", "eod"])
    parser.add_argument("--day", type=date.fromisoformat)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    if args.day and args.kind != "eod":
        parser.error("--day is only supported for eod")
    if args.kind == "install":
        with connection(migration=True) as db:
            db.execute((Path(__file__).parents[1] / "db" / "nse.sql").read_text())
        return
    result = run(args.kind, args.day, args.sha256)
    print(json.dumps(result, default=lambda t: t.isoformat()))
    if result["abstained"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
