"""Install the private catalog or import one authorised, SHA-256 verified JSON array."""

import argparse
from hashlib import sha256
from os import getenv
from pathlib import Path

from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from app.adapters.funds import Scheme
from app.db.store import connection


def ingest(db, data: bytes, digest: str):
    if getenv("FUND_IMPORT_AUTHORIZED") != "true" or sha256(data).hexdigest() != digest:
        raise ValueError("Permission or digest missing")
    items = TypeAdapter(list[Scheme]).validate_json(data)
    if (
        not items
        or len({s.scheme_id for s in items}) != len(items)
        or any(not s.fresh() for s in items)
    ):
        raise ValueError("Empty, duplicate or stale snapshot")
    db.execute("select pg_advisory_xact_lock(307137)")
    current = {
        k: (stamp, payload)
        for k, stamp, payload in db.execute(
            "select scheme_id,source_timestamp,payload from marketprism_funds.schemes"
        )
    }
    batch = []
    for s in items:
        payload = s.model_dump(mode="json")
        old = current.get(s.scheme_id)
        if old and (
            s.source_timestamp < old[0]
            or s.source_timestamp == old[0]
            and payload != old[1]
        ):
            raise ValueError("Older or conflicting scheme")
        batch.append((s.scheme_id, s.source_timestamp, digest, Jsonb(payload)))
    if db.execute(
        "select 1 from marketprism_funds.schemes where digest=%s limit 1", (digest,)
    ).fetchone():
        return 0
    db.execute("delete from marketprism_funds.schemes")
    with db.cursor() as cur:
        cur.executemany(
            "insert into marketprism_funds.schemes(scheme_id,source_timestamp,digest,payload) values(%s,%s,%s,%s)",
            batch,
        )
    return len(batch)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["install", "import"])
    parser.add_argument("--file", type=Path)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    with connection(migration=True) as db:
        if args.command == "install":
            db.execute((Path(__file__).parents[1] / "db" / "funds.sql").read_text())
            return
        if not args.file or not args.sha256 or args.file.stat().st_size > 32 * 1024**2:
            parser.error("Provide a complete bounded snapshot and trusted checksum")
        try:
            count = ingest(db, args.file.read_bytes(), args.sha256)
        except ValueError:
            raise SystemExit(
                "Import rejected. Verify permission, checksum and snapshot."
            ) from None
    print("Imported schemes", count)


if __name__ == "__main__":
    main()
