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

from app.api import forecast, intelligence, private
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
        report = passing_report() | dict(
            interval90=[-0.02, 0.08], confidence=0.7, downside=0.02
        )
        db.execute(
            "insert into marketprism_quant.registry(series,origin,horizon,version,dataset,report,artifact_sha) values(%s,%s,1,%s,%s,%s,%s)",
            (SERIES, day, VERSION, digest(records[:-1]), Jsonb(report), sha),
        )
        assert release(db, SERIES, 1, tmp_path, day)
        assert not release(db, SERIES, 1, tmp_path, day)
        query = forecast.ForecastRequest(isin=ISIN, horizon="1D")
        db.execute("set local role marketprism_api")
        row = forecast.snapshot(db, query)
        assert row[1] == day
        assert (
            forecast.render(query, row, worker.today())["reason"] == "forecast_expired"
        )
        db.execute("set local role marketprism_worker")
        assert release(db, SERIES, 1, tmp_path, None, True)
        assert not release(db, SERIES, 1, tmp_path, None, True)
        db.execute("set local role marketprism_api")
        assert forecast.snapshot(db, query) is None
        db.execute("set local role marketprism_worker")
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
        lambda r: r.update(probability_up=True),
        lambda r: r["holdout"]["frequency"].update(n=2),
        lambda r: r["holdout"]["forest"].update(coverage=True),
        lambda r: r["walk_forward"][0].update(train_end=320.5),
        lambda r: r["walk_forward"][0].update(coverage=True),
        lambda r: r["walk_forward"][0]["baseline_brier"].update(frequency=True),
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


@pytest.fixture
def forecast_client(monkeypatch):
    import json
    from secrets import token_hex
    from uuid import uuid4

    token = token_hex(25)
    monkeypatch.setenv(
        "PRIVATE_USERS",
        json.dumps({str(uuid4()): hashlib.sha256(token.encode()).hexdigest()}),
    )
    return TestClient(app, headers={"Authorization": "Bearer " + token})


def snapshot_row(**updates):
    from datetime import UTC, datetime

    stamp = datetime.combine(DAY, datetime.min.time(), tzinfo=UTC)
    report = (
        passing_report()
        | dict(
            interval90=[-0.02, 0.08],
            confidence=0.7,
            downside=0.02,
            source="NSE EOD + verified factors",
            expires=(DAY + timedelta(days=3)).isoformat(),
        )
        | updates
    )
    return (
        ISIN,
        DAY,
        stamp,
        report,
        digest("fixture"),
        digest("artifact"),
        DAY,
        "TEST",
        100,
        stamp,
    )


def request_forecast(client, row, query=None, as_of=DAY):
    from unittest.mock import MagicMock

    connection = MagicMock()
    db = connection.return_value.__enter__.return_value
    db.execute.return_value.fetchone.return_value = row
    with (
        patch.object(forecast, "connection", connection),
        patch.object(forecast, "today", return_value=as_of),
    ):
        result = client.post(
            "/v1/forecast", json=query or {"isin": ISIN, "horizon": "1D"}
        )
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    assert db.execute.call_args_list[0].args == ("set transaction read only",)
    assert len(db.execute.call_args_list) == 2
    return result.json()


@pytest.mark.parametrize("identifier", [{"symbol": "test"}, {"isin": ISIN}])
@pytest.mark.parametrize("status", ["HISTORICAL", "DEMO", "RESEARCH_ONLY"])
def test_promoted_snapshot(forecast_client, identifier, status):
    result = request_forecast(
        forecast_client,
        snapshot_row(data_status=status),
        identifier | {"horizon": "1D"},
    )
    assert result["data_status"] == status and not result["abstained"]
    assert result["model_version"] == VERSION and result["source_timestamp"] == str(DAY)
    assert result["probability_up"] == result["confidence"] == 0.7
    assert result["interval90"] == [-0.02, 0.08] and result["downside_risk"] == 0.02
    assert result["expected_return"] == 0.03 and result["expected_return_pct"] == 3
    assert "artifact_sha" not in result and "holdout" not in result


@pytest.mark.parametrize(
    "query",
    [
        {"isin": "INVALID"},
        {"isin": ISIN, "symbol": "TEST"},
        {},
        {"symbol": "bad input"},
        {"symbol": "TEST", "horizon": "2D"},
        {"symbol": "TEST", "data_status": "LIVE"},
    ],
)
def test_forecast_validation(forecast_client, query):
    with patch.object(forecast, "connection") as db:
        assert (
            forecast_client.post(
                "/v1/forecast", json={"horizon": "1D"} | query
            ).status_code
            == 422
        )
        db.assert_not_called()


def test_forecast_authentication(forecast_client):
    with patch.object(forecast, "connection") as db:
        assert (
            TestClient(app)
            .post("/v1/forecast", json={"isin": ISIN, "horizon": "1D"})
            .status_code
            == 401
        )
        db.assert_not_called()


@pytest.mark.parametrize("horizon", ["1D", "5D", "20D", "60D"])
def test_forecast_missing_promotion(forecast_client, horizon):
    result = request_forecast(
        forecast_client, None, {"symbol": "TEST", "exchange": "BSE", "horizon": horizon}
    )
    assert result["reason"] == "no_active_promotion" and result["abstained"]


@pytest.mark.parametrize(
    "changes,age,reason",
    [
        ({}, 4, "forecast_expired"),
        ({}, -1, "future_observation"),
        ({"interval90": [0.1, -0.2]}, 0, "inconsistent_forecast"),
        ({"abstained": True}, 0, "release_evidence_failed"),
        ({"walk_forward": []}, 0, "release_evidence_failed"),
        ({"data_status": "LIVE"}, 0, "unverified_source"),
        ({"expires": "2020-01-01"}, 0, "invalid_expiry"),
    ],
)
def test_forecast_withholds_payload(forecast_client, changes, age, reason):
    result = request_forecast(
        forecast_client, snapshot_row(**changes), as_of=DAY + timedelta(days=age)
    )
    assert result["abstained"] and result["reason"] == reason
    assert result["evidence"] == "INSUFFICIENT_EVIDENCE"
    assert "probability_up" not in result and "expected_return" not in result


def test_promoted_symbol_with_restricted_role():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Disposable PostgreSQL required")
    sql = Path(worker.__file__).parents[1] / "db"
    with psycopg.connect(url) as db:
        for role in ("marketprism_api", "marketprism_worker"):
            if not db.execute(
                "select 1 from pg_roles where rolname=%s", (role,)
            ).fetchone():
                db.execute("create role " + role + " nologin")
        for file in ("coverage.sql", "intelligence.sql", "releases.sql"):
            db.execute((sql / file).read_text())
        _, _, stamp, report, dataset, sha, *_ = snapshot_row(data_status="DEMO")
        db.execute(
            """insert into marketprism_coverage.listings
            (isin,exchange,symbol,name,source,as_of,received)
            values(%s,'NSE','TEST','Fixture','DEMO',%s,%s)""",
            (ISIN, DAY, stamp),
        )
        db.execute(
            "insert into marketprism_coverage.daily values(%s,'NSE',%s,'TEST',%s,%s)",
            (ISIN, DAY, Jsonb(dict(close=100)), stamp),
        )
        db.execute(
            """insert into marketprism_quant.registry
            (series,origin,horizon,version,dataset,report,artifact_sha,created)
            values(%s,%s,1,%s,%s,%s,%s,%s)""",
            (SERIES, DAY, VERSION, dataset, Jsonb(report), sha, stamp),
        )
        db.execute("set local role marketprism_api")
        query = forecast.ForecastRequest(symbol="test", horizon="1D")
        assert forecast.snapshot(db, query) is None
        db.execute("set local role marketprism_worker")
        db.execute(
            """insert into marketprism_quant.releases(series,origin,horizon,version,action)
            values(%s,%s,1,%s,'promote')""",
            (SERIES, DAY, VERSION),
        )
        db.execute("set local role marketprism_api")
        result = forecast.render(query, forecast.snapshot(db, query), DAY)
        assert result["isin"] == ISIN and result["data_status"] == "DEMO"
        assert result["probability_up"] == 0.7 and result["reference_price"] == 100
        assert (
            forecast.snapshot(db, query.model_copy(update={"exchange": "BSE"})) is None
        )
        db.rollback()


def test_forecast_sanitizes_incomplete_archive(forecast_client):
    row = snapshot_row()
    del row[3]["interval90"]
    result = request_forecast(forecast_client, row)
    assert result["reason"] == "snapshot_unavailable"
    assert "probability_up" not in result


@pytest.mark.parametrize(
    "bad",
    [
        {},
        dict(interval90=[0.04, 0.05]),
        dict(confidence=0.9),
        dict(downside=0.3),
        dict(interval90=[-0.02, float("inf")]),
    ],
)
def test_no_release_of_inconsistent_snapshot(tmp_path, bad):
    from unittest.mock import MagicMock

    model = b"fixture"
    sha = hashlib.sha256(model).hexdigest()
    (tmp_path / (sha + ".model")).write_bytes(model)
    report = passing_report()
    if bad:
        report.update(interval90=[-0.02, 0.08], confidence=0.7, downside=0.02)
        report.update(bad)
    db = MagicMock()
    db.execute.return_value.fetchall.return_value = []
    db.execute.return_value.fetchone.return_value = (report, sha)
    assert not release(db, SERIES, 1, tmp_path, DAY)
    assert db.execute.call_count == 2
