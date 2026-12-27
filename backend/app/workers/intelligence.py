"""Explicit offline imports and per-series daily training. No demo storage."""

import argparse
import csv
import hashlib
import json
import os
import pickle
import re
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from math import isfinite
from pathlib import Path
from typing import LiteralString, cast

import numpy as np
from psycopg.types.json import Jsonb

from app.adapters.exchanges import Prices, field, identity, rows, today
from app.db.store import connection
from app.services.kaggle_research import approved
from app.services.quant import (
    HORIZONS,
    VERSION,
    adjusted,
    digest,
    experiment,
    matrix,
    readiness,
)
from app.services.releases import release, tracking


def parse(row):
    day = date.fromisoformat(field(row, "DAY"))
    if day > today():
        raise ValueError("Future observation")
    item = dict(source=field(row, "SOURCE"))
    if len(item["source"]) > 120 or re.search(
        "demo|synthetic|fixture", item["source"], re.I
    ):
        raise ValueError("Unsupported provenance")

    def positive(key):
        value = float(field(row, key))
        if not isfinite(value) or value <= 0:
            raise ValueError("Invalid value")
        return value

    if row.get("SCHEME"):
        scheme = field(row, "SCHEME")
        if not re.fullmatch("[A-Za-z0-9_-]{1,50}", scheme):
            raise ValueError("Invalid scheme")
        series = "NAV:" + scheme
        item.update(
            nav=positive("NAV"),
            benchmark=positive("BENCHMARK") if row.get("BENCHMARK") else None,
        )
    else:
        venue = field(row, "EXCHANGE")
        series = venue + ":" + identity(field(row, "ISIN"))
        action = field(row, "ACTION")
        price = positive("PRICE_FACTOR")
        share = positive("SHARE_FACTOR")
        if venue not in ("NSE", "BSE") or action not in (
            "none",
            "split",
            "bonus",
            "dividend",
        ):
            raise ValueError("Invalid session")
        if (
            action == "none"
            and (price != 1 or share != 1)
            or action == "dividend"
            and (price >= 1 or share != 1)
            or action in ("bonus", "split")
            and (abs(price - share) > 1e-7 or price == 1)
        ):
            raise ValueError("Inconsistent verified factors")
        if date.fromisoformat(field(row, "KNOWN_ON")) > day:
            raise ValueError("Future information")
        item.update(
            known_on=field(row, "KNOWN_ON"),
            action=action,
            price_factor=price,
            share_factor=share,
            sector_index=positive("SECTOR_INDEX") if row.get("SECTOR_INDEX") else None,
        )
    return series, day, item


def amfi(stream):
    """Authorized semicolon NAV exports. Do not infer plan or option from names."""
    fields = {}
    for row in csv.reader(stream, delimiter=";"):
        if not row or len(row) == 1:
            continue
        if row[0].strip().lower() == "scheme code":
            fields = {name.strip().lower(): i for i, name in enumerate(row)}
            if not {"scheme code", "net asset value", "date"} <= fields.keys():
                raise ValueError("Unknown AMFI columns")
            continue
        if (
            not fields
            or not row[0].strip().isdigit()
            or len(row) <= max(fields.values())
        ):
            raise ValueError("Malformed NAV row")
        day = datetime.strptime(row[fields["date"]].strip(), "%d-%b-%Y").date()
        yield dict(
            SCHEME=row[0].strip(),
            DAY=str(day),
            NAV=row[fields["net asset value"]].strip(),
            SOURCE="AMFI NAV",
        )


@contextmanager
def inputs(path):
    if path.suffix.lower() == ".txt":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            yield amfi(stream)
    else:
        with rows(path) as stream:
            yield stream


def ingest(db, path, checksum):
    if (
        os.getenv("QUANT_IMPORT_AUTHORIZED") != "true"
        or path.stat().st_size > 128 * 1024**2
    ):
        raise ValueError("Authorization or size")
    if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
        raise ValueError("Digest mismatch")
    n = 0
    keys = set()
    with inputs(path) as stream:
        for row in stream:
            series, day, item = parse(row)
            if (series, day) in keys:
                raise ValueError("Duplicate observation in file")
            keys.add((series, day))
            cur = db.execute(
                "insert into marketprism_quant.observations(series,day,payload,digest) values(%s,%s,%s,%s) on conflict do nothing",
                (series, day, Jsonb(item), checksum),
            )
            if (
                not cur.rowcount
                and db.execute(
                    "select payload from marketprism_quant.observations where series=%s and day=%s",
                    (series, day),
                ).fetchone()[0]
                != item
            ):
                raise ValueError("Revision conflict")
            n += 1
    if not n or hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
        raise ValueError("Empty or changed input")
    return n


def dataset(db, series, *, quality=False):
    venue, isin = series.split(":")
    if venue not in ("NSE", "BSE") or identity(isin) != isin:
        raise ValueError("Invalid series")
    data = db.execute(
        """select day,d.prices,o.payload from
      (select day,prices from marketprism_coverage.daily where isin=%s and exchange=%s) d
      full join (select day,payload from marketprism_quant.observations where series=%s) o using(day)
      order by day""",
        (isin, venue, series),
    ).fetchall()
    missing = sum(1 for _, raw, event in data if not event or not raw)
    gaps = sum((b[0] - a[0]).days > 5 for a, b in zip(data, data[1:]))
    if quality:
        print(
            json.dumps(
                dict(
                    missing_prices=[str(d) for d, r, _ in data if not r],
                    missing_factors=[str(d) for d, _, e in data if not e],
                    gaps=gaps,
                    horizons=readiness(len(data) - missing),
                )
            )
        )
    if missing or gaps or not data:
        raise ValueError(f"Unmatched sessions={missing}, gaps={gaps}, rows={len(data)}")
    for day, raw, _ in data:
        if day > today() or not Prices.model_validate(raw, strict=True).volume:
            raise ValueError("Invalid observation")
    return data


def record_outcomes(db, series, records, bars):
    positions = {r[0]: i for i, r in enumerate(records)}
    pending = db.execute(
        """select origin,horizon,version,report,dataset from marketprism_quant.registry r
      where series=%s and report ? 'probability_up' and not exists (
       select 1 from marketprism_quant.outcomes o where (o.series,o.origin,o.horizon,o.version)=(r.series,r.origin,r.horizon,r.version))""",
        (series,),
    ).fetchall()
    for origin, h, version, report, stamp in pending:
        i = positions.get(origin)
        if i is None or i + h >= len(bars) or digest(records[: i + 1]) != stamp:
            continue
        actual = bars[i + h].close / bars[i].close - 1
        db.execute(
            "insert into marketprism_quant.outcomes values(%s,%s,%s,%s,%s,%s,%s) on conflict do nothing",
            (
                series,
                origin,
                h,
                version,
                records[i + h][0],
                actual,
                (actual > 0) == (report["probability_up"] >= 0.5),
            ),
        )


def confirm_archive(series, records):
    """Match provider candles against verified archive inputs without relabelling them."""
    from app.adapters.exchanges import IST
    from app.adapters.upstox_backfill import UpstoxBackfillAdapter

    venue, isin = series.split(":")
    end = today() - timedelta(days=1)
    start = end - timedelta(days=13)
    archive = {d: p for d, p, _ in records if start <= d <= end}
    if not archive or records[-1][0] > end or (end - max(archive)).days > 3:
        raise ValueError("No fresh completed observations")
    adapter = UpstoxBackfillAdapter(
        license_reference=os.getenv("UPSTOX_LICENSE_REFERENCE", "")
    )
    try:
        result = adapter.backfill_series(
            isin, venue, start, end, expected_days=set(archive)
        )
    except Exception:
        raise ValueError("Provider verification unavailable") from None
    if result["incomplete"] or len(result["quotes"]) != len(archive):
        raise ValueError("Provider session mismatch")
    for q in result["quotes"]:
        bar = archive[q.source_timestamp.astimezone(IST).date()]
        if any(
            bar[k] != getattr(q.bar, k)
            for k in ("open", "high", "low", "close", "volume")
        ):
            raise ValueError("Provider OHLCV mismatch")


def run(db, series, root, evaluate_only=False, *, verify_provider=False):
    if not evaluate_only and not approved():
        raise PermissionError("REAL_TRAINING_BLOCKED")
    records = dataset(db, series)
    if verify_provider:
        confirm_archive(series, records)
    bars, sectors = adjusted(records)
    origin = records[-1][0]
    record_outcomes(db, series, records, bars)
    if evaluate_only:
        return
    if not 0 <= (today() - origin).days <= 3:
        raise ValueError("Stale archive")
    stamp = digest(records)
    last = db.execute(
        "select max(origin) from marketprism_quant.registry where series=%s and version=%s",
        (series, VERSION),
    ).fetchone()[0]
    if last and origin == last:
        if db.execute(
            "select 1 from marketprism_quant.registry where series=%s and origin=%s and version=%s and dataset<>%s",
            (series, last, VERSION, stamp),
        ).fetchone():
            raise ValueError("Dataset changed for registered origin")
        return
    drifted = (
        last
        and db.execute(
            """select 1 from marketprism_quant.registry where series=%s and origin=%s
        and version=%s and (report->>'drift_z')::float8 >3 limit 1""",
            (series, last, VERSION),
        ).fetchone()
    )
    if (
        last
        and not drifted
        and (origin - last).days < max(1, int(os.getenv("QUANT_RETRAIN_DAYS", "1")))
    ):
        return
    names, x = matrix(bars, sectors)
    prices = np.array([b.close for b in bars])[-len(x) :]
    for h in HORIZONS:
        report: dict
        sha = None
        try:
            report, artifact = experiment(x, prices, names, h)
        except ValueError as exc:
            if str(exc) not in (
                "Insufficient purged history",
                "Insufficient class support",
            ):
                raise
            report = dict(
                abstained=True, evidence="INSUFFICIENT_EVIDENCE", reasons=[str(exc)]
            )
        else:
            blob = pickle.dumps(artifact)
            sha = hashlib.sha256(blob).hexdigest()
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = root / (sha + ".model")
            if not path.exists():
                with path.open("xb") as stream:
                    stream.write(blob)
            if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
                raise ValueError("Artifact mismatch")
        report.update(
            rows=len(bars),
            source=series.split(":")[0] + " EOD + verified factors",
            sector_adjusted=sectors is not None,
            expires=(origin + timedelta(days=3)).isoformat(),
        )
        db.execute(
            "insert into marketprism_quant.registry(series,origin,horizon,version,dataset,report,artifact_sha) values(%s,%s,%s,%s,%s,%s,%s) on conflict do nothing",
            (series, origin, h, VERSION, stamp, Jsonb(report), sha),
        )
        print(
            json.dumps(
                dict(
                    worker="quant",
                    horizon=h,
                    rows=len(bars),
                    status=report["evidence"],
                    drift=report.get("drift_z", 0) > 3,
                )
            )
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=(
            "install-releases",
            "promote",
            "rollback",
            "metrics",
            "cycle",
            "install",
            "import",
            "train",
            "evaluate",
            "quality",
        ),
    )
    parser.add_argument("--series")
    parser.add_argument("--horizon", type=int, choices=HORIZONS)
    parser.add_argument("--file", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--verify-provider", action="store_true")
    args = parser.parse_args()
    if args.verify_provider and args.command not in ("quality", "train"):
        parser.error(
            "Provider verification is restricted to explicit quality or training runs"
        )
    if args.command in ("train", "cycle", "promote") and not approved():
        raise SystemExit("REAL_TRAINING_BLOCKED")
    with connection(
        migration=args.command in ("install", "install-releases"), worker=True
    ) as db:
        db.execute("set local statement_timeout='60s'")
        db.execute("select pg_advisory_xact_lock(307145)")
        root = Path(os.getenv("QUANT_MODEL_DIR", ".models"))
        if args.command == "install-releases":
            db.execute(
                cast(
                    LiteralString,
                    (Path(__file__).parents[1] / "db/releases.sql").read_text(),
                )
            )
        elif args.command in ("promote", "rollback") and args.series and args.horizon:
            origin = None
            if args.command == "promote":
                data = dataset(db, args.series)
                origin = data[-1][0]
                if (
                    not 0 <= (today() - origin).days <= 3
                    or not db.execute(
                        "select 1 from marketprism_quant.registry where series=%s and horizon=%s and version=%s and origin=%s and dataset=%s",
                        (args.series, args.horizon, VERSION, origin, digest(data)),
                    ).fetchone()
                ):
                    raise ValueError("Stale or unmatched candidate")
            print(
                "Changed",
                release(
                    db,
                    args.series,
                    args.horizon,
                    root,
                    origin,
                    args.command == "rollback",
                ),
            )
        elif args.command == "metrics" and args.series:
            print(json.dumps(tracking(db, args.series)))
        elif args.command == "cycle":
            series_list = db.execute(
                "select distinct series from marketprism_quant.observations where series like 'NSE:%%' or series like 'BSE:%%' order by series"
            ).fetchall()
            for (series,) in series_list:
                try:
                    with db.transaction():
                        run(db, series, root)
                except ValueError:
                    print(
                        json.dumps(dict(series=series, status="INSUFFICIENT_EVIDENCE"))
                    )
        elif args.command == "install":
            db.execute(
                cast(
                    LiteralString,
                    (Path(__file__).parents[1] / "db/intelligence.sql").read_text(),
                )
            )
        elif args.command == "import" and args.file:
            print("Verified observations", ingest(db, args.file, args.sha256))
        elif args.command == "quality" and args.series:
            data = dataset(db, args.series, quality=True)
            if args.verify_provider:
                confirm_archive(args.series, data)
            adjusted(data)
            print("Matched sessions", len(data), data[0][0], data[-1][0])
        elif args.command in ("train", "evaluate") and args.series:
            run(
                db,
                args.series,
                Path(os.getenv("QUANT_MODEL_DIR", ".models")),
                args.command == "evaluate",
                verify_provider=args.verify_provider,
            )
        else:
            parser.error("Missing required inputs")


if __name__ == "__main__":
    main()
