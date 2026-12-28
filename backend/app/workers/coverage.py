"""Load a complete master snapshot or append one or more authorized EOD files."""

import argparse
from datetime import UTC, date, datetime
from pathlib import Path

from psycopg.types.json import Jsonb

from app.adapters import exchanges as ex
from app.adapters import upstox
from app.db.store import connection


def replace_master(db, venue, items, as_of, source, *, received=None):
    if not as_of or as_of > ex.today():
        raise ValueError("Provide the actual master publication date")
    listings = {}
    for item in items:
        if item is None:
            continue
        if item.exchange != venue or item.isin in listings:
            raise ValueError("Conflicting listing")
        listings[item.isin] = item
    if not listings:
        raise ValueError("No eligible securities")
    if source == "Upstox instruments":
        last = db.execute(
            "select max(as_of) from marketprism_coverage.instruments where exchange=%s",
            (venue,),
        ).fetchone()[0]
        if last and last > as_of:
            raise ValueError("Older instrument snapshot")
        db.execute(
            "delete from marketprism_coverage.instruments where exchange=%s", (venue,)
        )
        received = datetime.now(UTC)
        with db.cursor() as cur:
            cur.executemany(
                "insert into marketprism_coverage.instruments values(%s,%s,%s,%s,%s,%s,%s)",
                [
                    (i.isin, venue, i.instrument_key, i.code, i.symbol, as_of, received)
                    for i in listings.values()
                ],
            )
        return len(listings)
    newest = db.execute(
        "select max(as_of) from marketprism_coverage.listings where exchange=%s",
        (venue,),
    ).fetchone()[0]
    if newest and newest > as_of:
        raise ValueError("Older master snapshot")
    db.execute("delete from marketprism_coverage.listings where exchange=%s", (venue,))
    received = received or datetime.now(UTC)
    with db.cursor() as cur:
        # Keep the watchlist FK valid without granting the API master write access.
        cur.executemany(
            "insert into marketprism.securities(isin,name,sector,status) values(%s,%s,%s,'HISTORICAL') on conflict (isin) do nothing",
            [(i.isin, i.name, i.sector) for i in listings.values()],
        )
        cur.executemany(
            "insert into marketprism_coverage.listings values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            [
                (
                    i.isin,
                    venue,
                    i.symbol,
                    i.code,
                    i.name,
                    i.industry,
                    i.sector,
                    source,
                    as_of,
                    received,
                )
                for i in listings.values()
            ],
        )
    return len(listings)


def import_file(db, kind, venue, path, as_of=None):
    if kind == "instruments":
        with path.open("rb") as stream:
            return replace_master(
                db,
                venue,
                upstox.instruments(venue, stream),
                as_of,
                "Upstox instruments",
            )
    with ex.rows(path) as rows:
        if kind == "master":
            return replace_master(
                db,
                venue,
                (ex.master(r, venue) for r in rows),
                as_of,
                venue + " security master",
            )
        received = datetime.now(UTC)
        if kind == "tags":
            if not as_of or as_of > ex.today():
                raise ValueError("Invalid classification date")
            previous = db.execute(
                "select max(as_of) from marketprism_coverage.tags"
            ).fetchone()[0]
            if previous and previous > as_of:
                raise ValueError("Older classification snapshot")
            batch = [(*ex.tags(r), as_of, received) for r in rows]
            if not batch:
                raise ValueError("No classifications")
            db.execute("delete from marketprism_coverage.tags")
            with db.cursor() as cur:
                cur.executemany(
                    "insert into marketprism_coverage.tags values(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    batch,
                )
            return len(batch)
        if kind != "eod":
            raise ValueError
        return append_daily(db, (ex.eod(row, venue) for row in rows), received)


def append_daily(db, observations, received):
    batch = []
    for result in observations:
        if result:
            isin, exchange, day, symbol, prices = result
            batch.append((isin, exchange, day, symbol, Jsonb(prices), received))
    if not batch:
        raise ValueError("No eligible bars")
    with db.cursor() as cur:
        cur.executemany(
            """insert into marketprism_coverage.daily as d values(%s,%s,%s,%s,%s,%s)
    on conflict (isin,exchange,day) do update set symbol=d.symbol
    where d.prices=excluded.prices and d.symbol=excluded.symbol""",
            batch,
        )
        if cur.rowcount != len(batch):
            raise ValueError("Conflicting EOD revision")
    return len(batch)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "kind",
        choices=[
            "install",
            "master",
            "tags",
            "eod",
            "instruments",
            "download-instruments",
        ],
    )
    parser.add_argument("--exchange", choices=["NSE", "BSE"])
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("files", type=Path, nargs="*")
    args = parser.parse_intermixed_args()
    if args.kind not in ("install", "tags") and not args.exchange:
        parser.error("Exchange required")
    with connection(migration=True) as db:
        db.execute("set local statement_timeout='60s'")
        db.execute("select pg_advisory_xact_lock(307135)")
        if args.kind == "install":
            db.execute((Path(__file__).parents[1] / "db" / "coverage.sql").read_text())
            return
        if args.kind == "download-instruments":
            count = replace_master(
                db,
                args.exchange,
                upstox.instruments(args.exchange),
                args.as_of,
                "Upstox instruments",
            )
        else:
            if not args.files or (args.kind != "eod" and len(args.files) != 1):
                parser.error("Expected a single snapshot or EOD files")
            count = sum(
                import_file(db, args.kind, args.exchange, path, args.as_of)
                for path in args.files
            )
    print("Accepted rows", count)


if __name__ == "__main__":
    main()
