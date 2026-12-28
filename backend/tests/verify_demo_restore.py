"""Compare two disposable local DEMO databases without printing rows or URLs."""

import hashlib
import os

import psycopg
from psycopg import sql

from app.db.catalog import SCHEMAS
from app.db.store import local_demo
from app.workers.verify_staging import verify_catalog


def inventory(name):
    if not local_demo():
        raise ValueError("Local DEMO connection required")
    result = {}
    with psycopg.connect(os.environ["DATABASE_URL"], dbname=name) as db:
        db.execute("set transaction isolation level repeatable read read only")
        db.execute("set local time zone interval '00:00' hour to minute")
        tables = db.execute(
            """
            select schemaname,tablename from pg_tables
            where schemaname::text=any(%s) order by 1,2
        """,
            ([*SCHEMAS, "marketprism_budget"],),
        ).fetchall()
        if {s for s, _ in tables} != {*SCHEMAS, "marketprism_budget"}:
            raise ValueError("Incomplete schema inventory")
        for schema, table in tables:
            # Stable row ordering, including relations without a common key shape.
            statement = sql.SQL(
                "select to_jsonb(t)::text as row_data from {} t order by 1"
            ).format(sql.Identifier(schema, table))
            digest = hashlib.sha256()
            count = 0
            for (row,) in db.execute(statement):
                digest.update(row.encode("utf8") + b"\n")
                count += 1
            result[schema, table] = (count, digest.digest())
        db.execute("set local role marketprism_api")
        verify_catalog(db)
    return result


def main():
    original = inventory("prism_test")
    restored = inventory("restored")
    if not original["marketprism", "price_bars"][0] or original != restored:
        raise ValueError("Empty DEMO data or restore mismatch")
    print(
        "Read-only catalog and content comparison passed for", len(original), "tables"
    )


if __name__ == "__main__":
    main()
