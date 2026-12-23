"""Import operator-verified exchange notices and compute private EOD summaries."""

import argparse
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal

from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, BaseModel, Field, TypeAdapter

from app.adapters.exchanges import IST, identity, today
from app.db.store import connection
from app.models.bar import Exchange
from app.services import archive


class Filing(BaseModel, extra="forbid", str_strip_whitespace=True, allow_inf_nan=False):
    isin: str
    exchange: Exchange
    reference: str = Field(pattern=r"^[A-Za-z0-9_./-]{1,100}$")
    published: AwareDatetime


class Notice(Filing):
    kind: Literal["news", "action"]
    headline: str = Field(min_length=3, max_length=400)
    effective: date | None = None


class Accounts(Filing):
    kind: Literal["fundamentals"]
    period_end: date
    period: Literal["quarter", "year"]
    basis: Literal["standalone", "consolidated"]
    revenue_inr: float = Field(ge=0.01, le=1e20, strict=True)
    net_income_inr: float = Field(ge=-1e20, le=1e20, strict=True)
    eps_inr: float | None = Field(default=None, strict=True)


def ingest(db, lines):
    parser = TypeAdapter(Notice | Accounts)
    inserted = 0
    for line in lines:
        doc = parser.validate_json(line)
        if identity(doc.isin) != doc.isin or doc.published > datetime.now(UTC):
            raise ValueError("Invalid filing identity or publication time")
        if (
            isinstance(doc, Accounts)
            and doc.period_end > doc.published.astimezone(IST).date()
        ):
            raise ValueError("Invalid reporting period")
        if not db.execute(
            "select 1 from marketprism_coverage.listings where isin=%s and exchange=%s",
            (doc.isin, doc.exchange),
        ).fetchone():
            raise ValueError("Unlisted issuer")
        key = (doc.isin, doc.exchange, doc.kind, doc.reference)
        payload = doc.model_dump(
            mode="json", exclude={"isin", "exchange", "kind", "reference", "published"}
        )
        if db.execute(
            """insert into marketprism_coverage.disclosures
        (isin,exchange,kind,reference,published,payload) values(%s,%s,%s,%s,%s,%s)
        on conflict do nothing""",
            (*key, doc.published, Jsonb(payload)),
        ).rowcount:
            inserted += 1
        elif db.execute(
            """select published,payload from marketprism_coverage.disclosures
            where (isin,exchange,kind,reference)=(%s,%s,%s,%s)""",
            key,
        ).fetchone() != (doc.published, payload):
            raise ValueError("Conflicting filing")
    return inserted


def scan(db):
    if not db.execute("select pg_try_advisory_xact_lock(307136)").fetchone()[0]:
        return 0
    cutoff = today()
    count = 0
    for isin, venue in db.execute(
        "select isin,exchange from marketprism_coverage.listings order by isin,exchange"
    ).fetchall():
        records = archive.window(db, isin, venue, cutoff)
        if not records or (cutoff - records[0][0]).days > 3:
            continue
        key = (isin, venue, records[0][0], max(r[2] for r in records), archive.MODEL)
        if db.execute(
            """select 1 from marketprism_coverage.scans
          where (isin,exchange,day,received,model)=(%s,%s,%s,%s,%s)""",
            key,
        ).fetchone():
            continue
        try:
            days, rows = archive.validate(records)
            info = archive.evaluate(days, rows, cutoff)
        except ValueError:
            info = {"abstained": True, "reason": "invalid_data"}
        valid = [f for f in info.get("forecasts", {}).values() if not f["abstained"]]
        summary = dict(
            abstained=not valid,
            trend=info.get("trend"),
            confidence=max((f["confidence"] for f in valid), default=None),
            reason=None if valid else info.get("reason", "no_qualified_horizon"),
            patterns=[p["name"] for p in info.get("patterns", [])],
            volume_confirmed=info.get("volume_confirmed"),
        )
        count += db.execute(
            """insert into marketprism_coverage.scans
          (isin,exchange,day,received,model,summary) values(%s,%s,%s,%s,%s,%s)
          on conflict do nothing""",
            (*key, Jsonb(summary)),
        ).rowcount
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("job", choices=["install", "scan", "monitor"])
    parser.add_argument("files", nargs="*", type=Path)
    args = parser.parse_args()
    if bool(args.files) != (args.job == "monitor"):
        parser.error("Only monitor requires one or more JSONL files")
    install = args.job == "install"
    with connection(migration=install, worker=not install) as db:
        if install:
            db.execute((Path(__file__).parents[1] / "db" / "research.sql").read_text())
        elif args.job == "scan":
            print("New summaries", scan(db))
        else:
            for path in args.files:
                with path.open(encoding="utf-8") as stream:
                    try:
                        print("New disclosures", ingest(db, stream))
                    except ValueError:
                        raise SystemExit(
                            "Invalid or conflicting filing. Batch rolled back."
                        ) from None


if __name__ == "__main__":
    main()
