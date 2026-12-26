"""All generated prices are isolated test fixtures."""

import hashlib
import os
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from app.api import intelligence, private
from app.db.store import local_demo
from app.main import app
from app.services.nav import metrics
from app.services.quant import VERSION, adjusted, digest
from app.services.releases import eligible, release, research_view, tracking
from app.workers import intelligence as worker
from app.workers.verify_staging import verify_quant_ledger

ISIN = "INE002A01018"
SERIES = "NSE:" + ISIN
DAY = date(2025, 1, 1)


def test_sip_and_drawdown():
    rows = [
        (DAY + timedelta(days=i), dict(nav=v, benchmark=None, source="test"))
        for i, v in enumerate([100, 50, 75])
    ]
    result = metrics(rows, 1000, 500)
    assert result["maximum_drawdown"] == -0.5 and result["cagr"] is None
    assert result["benchmark_cagr"] is None and result["volatility"] is None
    assert result["hypothetical_sip"]["ending_value"] == 750
    with pytest.raises(ValueError):
        metrics(rows[::-1], 1000, None)
    rows = [
        (DAY + timedelta(days=i), dict(nav=100 + i, benchmark=200, source="test"))
        for i in range(366)
    ]
    result = metrics(rows, 1000, 9000)
    assert result["rolling_1y"]["latest"] == pytest.approx(3.65)
    assert result["cagr"] == pytest.approx(4.65 ** (365.25 / 365) - 1)
    assert result["benchmark_cagr"] == 0
    assert result["hypothetical_sip"]["contributions"] == 13


def test_amfi_parser():
    lines = [
        "Scheme Code;Scheme Name;Net Asset Value;Date",
        "Test AMC",
        "123;Test;12.34;01-Jan-2025",
    ]
    series, day, item = worker.parse(next(worker.amfi(lines)))
    assert (series, day, item["nav"]) == ("NAV:123", DAY, 12.34)
    with pytest.raises(ValueError):
        worker.parse(next(worker.amfi(lines[:1] + ["123;Test;N.A.;01-Jan-2025"])))


def test_factors():
    row = dict(
        ISIN=ISIN,
        EXCHANGE="NSE",
        SOURCE="test",
        DAY=str(DAY),
        KNOWN_ON=str(DAY),
        ACTION="split",
        PRICE_FACTOR=".5",
        SHARE_FACTOR=".5",
    )
    _, _, event = worker.parse(row)

    def raw(v, volume):
        return dict(open=v, high=v, close=v, low=v, volume=volume)

    bars, _ = adjusted(
        [
            (
                DAY,
                raw(100, 100),
                dict(price_factor=1, share_factor=1, sector_index=None),
            ),
            (DAY + timedelta(days=1), raw(50, 200), event),
        ]
    )
    assert bars[0].close == bars[1].close and bars[0].volume == bars[1].volume
    for change in [
        dict(KNOWN_ON="2025-01-02"),
        dict(ACTION="dividend"),
        dict(SOURCE="DEMO"),
        dict(PRICE_FACTOR="nan"),
    ]:
        with pytest.raises(ValueError):
            worker.parse(row | change)


def test_private_endpoints():
    client = TestClient(app)
    url = f"/v1/securities/{ISIN}/models?exchange=NSE"
    assert client.get(url).status_code == 401
    with patch.object(
        private, "identify", side_effect=lambda r: setattr(r.state, "uid", "test")
    ):
        result = client.get(url).json()
        assert result["abstained"] and result["data_status"] == "UNAVAILABLE"
        assert (
            client.post(
                "/v1/mutual-funds/123/history", json={"monthly": -1}
            ).status_code
            == 422
        )
        with patch.object(intelligence, "read", return_value={"abstained": True}):
            assert client.post(
                "/v1/mutual-funds/123/history", json={"monthly": 500}
            ).json()["abstained"]


def test_quant_db(monkeypatch, tmp_path):
    monkeypatch.setattr(worker, "approved", lambda: True)
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Disposable PostgreSQL required")
    monkeypatch.setenv("DATABASE_URL", url)
    assert local_demo()
    sql = Path(worker.__file__).parents[1] / "db"
    with psycopg.connect(url) as db:
        for role in ("marketprism_api", "marketprism_worker"):
            if not db.execute(
                "select 1 from pg_roles where rolname=%s", (role,)
            ).fetchone():
                db.execute("create role " + role + " nologin")
        db.execute((sql / "coverage.sql").read_text())
        db.execute((sql / "intelligence.sql").read_text())
        db.execute((sql / "releases.sql").read_text())
        verify_quant_ledger(db)
        with pytest.raises(ValueError, match="ledger integrity"), db.transaction():
            db.execute(
                "grant insert (report) on marketprism_quant.registry to marketprism_api"
            )
            verify_quant_ledger(db)
        with pytest.raises(ValueError, match="ledger integrity"), db.transaction():
            db.execute(
                "alter table marketprism_quant.outcomes rename column version to wrong_version"
            )
            verify_quant_ledger(db)
        verify_quant_ledger(db)
        file = tmp_path / "data.zip"
        with ZipFile(file, "w") as z:
            z.writestr("nav.csv", "SCHEME,DAY,NAV,SOURCE\n123,2025-01-01,15,test\n")
        sha = hashlib.sha256(file.read_bytes()).hexdigest()
        monkeypatch.setenv("QUANT_IMPORT_AUTHORIZED", "true")
        with pytest.raises(ValueError):
            worker.ingest(db, file, "bad")
        start = worker.today() - timedelta(days=99)
        for i in range(100):
            day = start + timedelta(days=i)
            price = 100 + i % 7
            raw = dict(
                open=price, high=price + 1, low=price - 1, close=price, volume=100
            )
            db.execute(
                "insert into marketprism_coverage.daily values(%s,'NSE',%s,'TEST',%s,now())",
                (ISIN, day, Jsonb(raw)),
            )
        db.execute("set local role marketprism_worker")
        with pytest.raises(ValueError, match="Unmatched"):
            worker.dataset(db, SERIES)
        for i in range(100):
            db.execute(
                "insert into marketprism_quant.observations(series,day,payload,digest) values(%s,%s,%s,%s)",
                (
                    SERIES,
                    start + timedelta(days=i),
                    Jsonb(dict(price_factor=1, share_factor=1, sector_index=None)),
                    sha,
                ),
            )
        records = worker.dataset(db, SERIES)
        db.execute(
            "insert into marketprism_quant.registry(series,origin,horizon,version,dataset,report) values(%s,%s,1,'test',%s,%s)",
            (
                SERIES,
                records[-2][0],
                digest(records[:-1]),
                Jsonb(dict(probability_up=0.6)),
            ),
        )
        for _ in range(2):
            worker.ingest(db, file, sha)
            worker.run(db, SERIES, tmp_path)
        db.execute("set local role marketprism_api")
        assert (
            db.execute(
                "select count(*) from marketprism_quant.observations"
            ).fetchone()[0]
            == 101
        )
        assert (
            db.execute("select count(*) from marketprism_quant.registry").fetchone()[0]
            == 5
        )
        assert (
            db.execute("select count(*) from marketprism_quant.outcomes").fetchone()[0]
            == 1
        )
        for table in ("registry", "observations", "outcomes", "releases"):
            name = "marketprism_quant." + table
            assert db.execute(
                "select relrowsecurity from pg_class where oid=%s::regclass", (name,)
            ).fetchone()[0]
            assert not db.execute(
                "select has_table_privilege(current_user,%s,'INSERT,UPDATE,DELETE,TRUNCATE')",
                (name,),
            ).fetchone()[0]
        from contextlib import nullcontext
        from types import SimpleNamespace

        request = SimpleNamespace(state=SimpleNamespace(uid="test"))
        with patch.object(intelligence, "connection", return_value=nullcontext(db)):
            current = intelligence.models(request, ISIN, "NSE")
            assert current["ledger"] == {}  # Other model versions are excluded
            assert current["abstained"] and set(current["models"]) == {
                "1D",
                "5D",
                "20D",
                "60D",
            }
            with patch.object(
                intelligence, "today", return_value=worker.today() + timedelta(days=4)
            ):
                assert (
                    intelligence.models(request, ISIN, "NSE")["data_status"]
                    == "UNAVAILABLE"
                )
        db.execute("set local role marketprism_worker")
        (tmp_path / (sha + ".model")).write_bytes(file.read_bytes())
        day = records[-2][0]
        report = passing_report()
        db.execute(
            "insert into marketprism_quant.registry(series,origin,horizon,version,dataset,report,artifact_sha) values(%s,%s,1,%s,%s,%s,%s)",
            (SERIES, day, VERSION, digest(records[:-1]), Jsonb(report), sha),
        )
        assert release(db, SERIES, 1, tmp_path, day)
        assert not release(db, SERIES, 1, tmp_path, day)
        assert release(db, SERIES, 1, tmp_path, None, True)
        assert not release(db, SERIES, 1, tmp_path, None, True)
        worker.record_outcomes(db, SERIES, records, adjusted(records)[0])
        tracker = tracking(db, SERIES)["1D"]
        assert tracker["rmse"] == pytest.approx(tracker["mae"])
        assert tracker["last_target"] == records[-1][0].isoformat()
        assert tracker["n"] == 1 and tracker["mean_expected_pct"] == pytest.approx(3)
        assert tracker["mean_uncertainty"] == pytest.approx(0.3)
        db.rollback()


def passing_report():
    # Explicit synthetic evidence for release mechanics, never a benchmark.
    def split(n):
        return dict(
            forest=dict(
                n=n, brier=0.18, accuracy=0.65, coverage=0.9, width=0.1, ece=0.04
            ),
            logistic=dict(
                n=n, brier=0.22, accuracy=0.61, coverage=0.9, width=0.1, ece=0.04
            ),
            frequency=dict(brier=0.25, accuracy=0.5),
            persistence=dict(brier=0.5, accuracy=0.5),
        )

    return dict(
        selected="forest",
        version=VERSION,
        horizon=1,
        reasons=[],
        independent_origins=120,
        abstained=False,
        drift_z=0,
        evidence="HISTORICAL_ONLY",
        validation=split(89),
        holdout=split(120),
        probability_up=0.7,
        expected_return=0.03,
        split_bounds=dict(
            train=[0, 238],
            probability=[240, 298],
            residual=[300, 388],
            validation=[390, 478],
            test=[480, 599],
        ),
        walk_forward=[
            dict(
                n=40,
                train_end=start - 160,
                probability_start=start - 158,
                probability_end=start - 92,
                cal_start=start - 90,
                cal_end=start - 2,
                test_start=start,
                brier=0.18,
                accuracy=0.65,
                coverage=0.9,
                baseline_brier=dict(frequency=0.25, persistence=0.5),
            )
            for start in (480, 520, 560)
        ],
    )


def test_release_policy():
    report = passing_report()
    assert eligible(report, "logistic")
    assert not eligible(report | dict(selected="logistic"), "forest")
    assert not eligible(report | dict(drift_z=4), None)
    assert not eligible(report | dict(abstained=True), None)
    assert "probability_up" not in research_view(report, False)
    assert research_view(report, True) == report


@pytest.mark.parametrize(
    "mutation",
    [
        lambda r: r.pop("walk_forward"),
        lambda r: r.update(independent_origins=29),
        lambda r: r["split_bounds"].update(residual=[299, 388]),
        lambda r: r["walk_forward"][1].update(cal_end=519),
        lambda r: r["walk_forward"][0].update(brier=0.25),
        lambda r: r["holdout"]["forest"].update(ece=0.11),
        lambda r: r["holdout"]["forest"].update(brier=float("nan")),
        lambda r: r["validation"]["forest"].update(coverage=0.79),
        lambda r: r["validation"]["frequency"].update(accuracy=0.65),
        lambda r: r.update(reasons=["expired"]),
    ],
)
def test_ineligible_despite_passing_summary(mutation):
    report = passing_report()
    mutation(report)
    assert not eligible(report, None)


def test_no_training_without_approval(monkeypatch, tmp_path):
    monkeypatch.delenv("REAL_DATASET_LICENSE_APPROVED", raising=False)
    with pytest.raises(PermissionError, match="REAL_TRAINING_BLOCKED"):
        worker.run(None, SERIES, tmp_path)
