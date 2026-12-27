import hashlib
import json
from datetime import date, timedelta
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from app.services.kaggle_research import DATASETS, FLAGS, benchmark, normalize
from app.workers import kaggle_cloud as cloud
from app.workers import kaggle_job as job

slug = next(iter(DATASETS))
day = date(2020, 1, 1)


def data(n):
    rng = np.random.default_rng(421)
    prices = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    return pd.DataFrame(
        [
            dict(
                date=str(day + timedelta(days=i)),
                symbol="TEST",
                open=p,
                high=p + 1,
                low=p - 1,
                close=p,
                volume=100,
                available_at=str(day + timedelta(days=i)),
                adjusted=True,
            )
            for i, p in enumerate(prices)
        ]
    )


def audit(df):
    return normalize(
        df, slug, {day + timedelta(days=i) for i in range(len(df))}, date.today()
    )


@pytest.mark.parametrize(
    "key,value",
    [
        ("low", 500),
        ("date", "2050-01-02"),
        ("available_at", "2021-01-01"),
        ("volume", 0),
        ("close", -1),
        ("date", "2020-01-02"),
    ],
)
def test_bad_rows(key, value):
    df = data(4)
    df.loc[0, key] = value
    with pytest.raises(ValueError):
        audit(df)


def test_validation():
    df = data(5)
    with pytest.raises(ValueError):
        audit(df.drop(columns=["open"]))
    assert audit(df.drop(columns=["adjusted"]))[1]["status"] == "PARTIAL"
    assert audit(df.iloc[::-1])[1]["status"] == "PASS"
    assert (
        normalize(
            df.iloc[1:], slug, {day + timedelta(days=i) for i in range(5)}, date.today()
        )[1]["coverage"]["TEST"]["missing"]
        == 1
    )


def settings():
    return dict(
        slug=slug,
        file="panel.csv",
        sha256="0" * 64,
        security="TEST",
        sessions=[str(day)],
        version=1,
        license="APPROVED_PRIVATE_RESEARCH",
    )


def test_private_bundle(monkeypatch):
    for flag in FLAGS:
        monkeypatch.setenv(flag, "true")
    cfg = settings()
    with pytest.raises(PermissionError):
        job.bundle(cfg | dict(license="unclear"))
    code = job.bundle(cfg)
    compile(code, "private", "exec")
    assert "KAGGLE_API_TOKEN=" not in code
    for flag in FLAGS:
        monkeypatch.delenv(flag)
        with pytest.raises(PermissionError):
            job.bundle(cfg)
        monkeypatch.setenv(flag, "true")


def test_fixture_only(monkeypatch):
    for flag in FLAGS:
        monkeypatch.setenv(flag, "true")
    groups, _ = audit(data(500))
    report = benchmark(groups["TEST"], width=0.00001)
    assert report["abstention_rate"] == 1 and len(report["horizons"]) == 4
    daily = report["horizons"]["1D"]
    assert "interval_too_wide" in daily["reasons"] and "interval90" not in daily
    assert 0 <= daily["holdout"]["logistic"]["ece"] <= 1
    assert sum(daily["ensemble_weights"].values()) == pytest.approx(1)
    assert "ensemble" in daily["baseline_deltas"]
    for model, deltas in daily["baseline_deltas"].items():
        metrics = daily["holdout"][model]
        assert 0 <= metrics["ece"] <= metrics["mce"] + 1e-12
        assert metrics["width"] > 0
        for base, delta in deltas.items():
            assert delta["brier_improvement"] == pytest.approx(
                daily["holdout"][base]["brier"] - metrics["brier"]
            )
    assert -1 < daily["holdout_asset_max_drawdown"] <= 0
    assert set(daily["intervals"]) == {"weighted", "aci", "cqr", "split"}
    assert report["horizons"]["60D"]["missing_fit"] > 0


def test_unverified_never_published(tmp_path):
    report = b"{}"
    manifest = json.dumps(
        dict(
            artifacts=[
                dict(
                    name="training_report.json",
                    bytes=2,
                    sha256=hashlib.sha256(b"no").hexdigest(),
                )
            ]
        )
    ).encode()

    def download(ref, path):
        from pathlib import Path

        (Path(path) / "manifest.json").write_bytes(manifest)
        (Path(path) / "training_report.json").write_bytes(report)

    fake = SimpleNamespace(
        kernels_list_files=lambda ref: [
            dict(name="manifest.json", total_bytes=len(manifest)),
            dict(name="training_report.json", total_bytes=2),
        ],
        kernels_output=download,
    )
    with pytest.raises(ValueError):
        cloud.retrieve_artifacts("owner/job", tmp_path, api=fake)
    assert not list(tmp_path.iterdir())
    for name in ("bad.pkl", "../out.json", "secret.log", "x.exe.json"):
        with pytest.raises(ValueError):
            cloud._safe_filename(name)
    status = cloud.wait_for_kernel(
        "owner/job",
        max_attempts=1,
        api=SimpleNamespace(kernels_status=lambda ref: {"status": "incomplete"}),
    )
    assert status["status"] == "timeout"


def test_offline_package_and_private_api(monkeypatch, tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    from app.api.intelligence import kaggle_status

    for flag in FLAGS:
        monkeypatch.setenv(flag, "true")
    cfg = settings()
    folder = tmp_path / slug.split("/")[1]
    folder.mkdir()
    path = folder / cfg["file"]
    data(1).to_csv(path, index=False)
    cfg["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    # Rewrite the entry point only. Its embedded source also contains a
    # template with this path, and sandbox directory names can contain braces.
    code = job.bundle(cfg).replace("/kaggle/input", tmp_path.as_posix())
    prefix, suffix = code.rsplit("/kaggle/working", 1)
    code = prefix + tmp_path.as_posix() + suffix
    script = tmp_path / "runner.py"
    script.write_text(code, encoding="utf8")
    subprocess.run(
        [sys.executable, "-I", str(script)], check=True, cwd=tmp_path, timeout=60
    )
    original = (tmp_path / "training_report.json").read_bytes()
    path.write_bytes(path.read_bytes() + b"\n")
    failed = subprocess.run(
        [sys.executable, "-I", str(script)],
        cwd=tmp_path,
        timeout=60,
        capture_output=True,
    )
    assert failed.returncode != 0 and b"Source version mismatch" in failed.stderr
    assert (tmp_path / "training_report.json").read_bytes() == original
    report = json.loads((tmp_path / "training_report.json").read_text())
    assert report["status"] == "INSUFFICIENT_EVIDENCE"
    assert report["coverage"]["TEST"]["rows"] == 1
    assert (
        report["calendar_sha256"]
        == hashlib.sha256((str(day) + "\n").encode()).hexdigest()
    )
    assert report["calendar_sessions"] == 1
    checkpoint = Path(tmp_path) / "state.json"
    monkeypatch.setenv("KAGGLE_RESEARCH_STATE", str(checkpoint))
    request = SimpleNamespace(state=SimpleNamespace(uid="tester"))
    state = dict(
        status="complete",
        report=report,
        report_digest=hashlib.sha256(
            json.dumps(report, sort_keys=True).encode()
        ).hexdigest(),
    )
    cloud.save_checkpoint(checkpoint, state)
    assert kaggle_status(request)["data_status"] == "RESEARCH_ONLY"
    report["rows"] = 123
    cloud.save_checkpoint(checkpoint, state)
    assert kaggle_status(request)["data_status"] == "REAL_DATA_PENDING"


def test_synthetic_and_sector_leakage():
    from app.services.quant import matrix, partitions

    with pytest.raises(ValueError):
        audit(data(2).assign(data_status="DEMO"))
    groups, _ = audit(data(90).assign(sector_index=np.arange(90) + 10))
    bars, sector = zip(*groups["TEST"].values())
    names, x = matrix(bars, sector)
    assert "relative_sector20" in names
    np.testing.assert_array_equal(matrix(bars[:-10], sector[:-10])[1], x[:-10])
    for h in (1, 5, 20, 60):
        parts = partitions(2000, h)
        assert all(a[-1] + h < b[0] for a, b in zip(parts, parts[1:]))


@pytest.mark.parametrize(
    "sessions",
    [
        [],
        ["2020-01-01", "2020-01-01"],
        ["2020-01-02", "2020-01-01"],
        ["2099-01-01"],
        ["20200101"],
    ],
)
def test_calendar_rejected_before_submission(monkeypatch, sessions):
    for flag in FLAGS:
        monkeypatch.setenv(flag, "true")
    with pytest.raises(ValueError):
        job.spec(settings() | {"sessions": sessions})


def test_reject_mismatched_calendar_on_download(monkeypatch, tmp_path):
    for flag in FLAGS:
        monkeypatch.setenv(flag, "true")
    cfg = settings()
    fake = SimpleNamespace(
        kernels_push=lambda folder: {"ref": "tester/verified"},
        kernels_status=lambda ref: {"status": "complete"},
    )

    def retrieve(ref, folder, **kwargs):
        cloud.save_checkpoint(
            folder / "training_report.json",
            dict(
                **{k: cfg[k] for k in ("slug", "version", "sha256", "security")},
                source="Kaggle",
                license=DATASETS[slug],
                license_status="RESEARCH_ONLY",
                calendar_sha256=job.calendar_digest(cfg | {"sessions": ["2019-12-31"]}),
                calendar_sessions=1,
                interval_width_limit=0.2,
                promoted=False,
            ),
        )

    monkeypatch.setattr(job, "check_listing", lambda cfg: None)
    monkeypatch.setattr(cloud, "retrieve_artifacts", retrieve)
    with pytest.raises(ValueError, match="Unexpected benchmark"):
        job.submit(cfg, "tester", tmp_path, api=fake)
    state = cloud.load_checkpoint(tmp_path / "state.json")
    assert state["status"] == "pending" and "report" not in state


def test_action_evidence_and_vote_cutoff():
    from app.services.ensemble import validation_vote

    frame = data(3)
    frame["adjustment_factor"] = 2
    assert audit(frame)[1]["status"] == "PARTIAL"
    frame["action_known_on"] = "2020-01-02"
    with pytest.raises(ValueError, match="Future corporate action"):
        audit(frame)
    members = {"a": np.array([0.1, 0.8, 0.4]), "b": np.array([0.2, 0.6, 0.9])}
    first = validation_vote(members, np.array([0, 1, 1]), slice(0, 2))
    second = validation_vote(members, np.array([0, 1, 0]), slice(0, 2))
    assert first[1] == second[1]
    np.testing.assert_array_equal(first[0], second[0])


def test_sector_publication_required_for_benchmark():
    df = data(4).assign(sector_index=100)
    assert audit(df)[1]["status"] == "PARTIAL"
    df["sector_available_at"] = df["date"]
    assert audit(df)[1]["status"] == "PASS"
    df.loc[0, "sector_available_at"] = "2020-01-02"
    with pytest.raises(ValueError, match="Future sector"):
        audit(df)


@pytest.mark.parametrize("field", ["action_available_at", "sector_available_at"])
def test_same_session_disclosure_after_feature_cutoff(field):
    df = data(1).assign(available_at="2020-01-01T16:00:00+05:30", sector_index=100)
    df[field] = "2020-01-01T10:31:00Z"
    with pytest.raises(ValueError, match="Future"):
        audit(df)
    df[field] = "2020-01-01T10:30:00Z"
    assert audit(df)[0]["TEST"]


@pytest.mark.parametrize(
    "bad",
    [
        dict(isPrivate=True),
        dict(ref="other"),
        dict(currentVersionNumber=True),
        dict(currentVersionNumber=2),
        dict(licenseName="unknown"),
    ],
)
def test_listing_drift(bad):
    cfg = settings()
    original = dict(
        ref=slug, isPrivate=False, currentVersionNumber=1, licenseName=DATASETS[slug]
    )
    job.validate_listing(cfg, original)
    with pytest.raises(ValueError, match="listing"):
        job.validate_listing(cfg, original | bad)


def test_preflight_before_upload(monkeypatch, tmp_path):
    def changed(cfg):
        raise ValueError("listing drift")

    monkeypatch.setattr(job, "check_listing", changed)
    for flag in FLAGS:
        monkeypatch.delenv(flag, raising=False)
    with pytest.raises(PermissionError):
        job.submit(settings(), "tester", tmp_path, api=object())
    for flag in FLAGS:
        monkeypatch.setenv(flag, "true")
    with pytest.raises(ValueError, match="listing drift"):
        job.submit(settings(), "tester", tmp_path, api=object())
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "field", ["action_known_on", "action_available_at", "sector_available_at"]
)
def test_unknown_publication_time_cannot_precede_intraday_cutoff(field):
    df = data(1).assign(available_at="2020-01-01T16:00:00+05:30")
    df[field] = "2020-01-01"
    with pytest.raises(ValueError, match="Future"):
        audit(df)
    df[field] = "2020-01-01T10:30:00Z"
    assert audit(df)[1]["status"] == "PASS"


def test_purged_comparison_all_horizons_on_synthetic_history(monkeypatch):
    """Exercise even the 60D fit without approving a dataset or submitting a job."""
    from app.services.quant import BASE, models

    groups, audit_result = audit(data(1600))
    assert audit_result["status"] == "PASS"
    for flag in FLAGS:
        monkeypatch.setenv(flag, "true")
    result = benchmark(groups["TEST"])
    assert set(result["horizons"]) == {"1D", "5D", "20D", "60D"}
    assert (
        result["abstention_rate"]
        == sum(r["abstained"] for r in result["horizons"].values()) / 4
    )
    for label, report in result["horizons"].items():
        h = int(label[:-1])
        assert set(report["holdout"]) == set(BASE) | set(models()) | {"ensemble"}
        assert report["inner_logistic_search"]["research_only"]
        assert len(report["walk_forward"]) == 3
        for fold in report["walk_forward"]:
            assert fold["train_end"] + h < fold["probability_start"]
            assert fold["probability_end"] + h < fold["cal_start"]
            assert fold["cal_end"] + h < fold["test_start"]
        for metrics in report["holdout"].values():
            assert sum(v["n"] for v in metrics["regimes"].values()) == metrics["n"]
            screen = metrics["confidence_screen"]
            assert screen["acceptance"] + screen["abstention"] == pytest.approx(1)
            assert "accuracy_ci_block" in metrics
            assert 0 <= metrics["brier"] <= 1
            assert 0 <= metrics["ece"] <= metrics["mce"] + 1e-12 <= 1 + 1e-12
            assert 0 <= metrics["mae"] <= metrics["rmse"] + 1e-12
            assert 0 <= metrics["coverage"] <= 1 and metrics["width"] >= 0
        assert -1 < report["holdout_asset_max_drawdown"] <= 0
        for name in ("split", "weighted", "aci"):
            interval = report["intervals"][name]
            assert 0 <= interval["coverage"] <= 1 and interval["width"] > 0
        if h in (20, 60):
            assert (
                report["abstained"] and "missing_evidence_history" in report["reasons"]
            )
            assert "probability_up" not in report


def test_panel_cloud_audit(tmp_path):
    import runpy
    from pathlib import Path

    inspect = runpy.run_path(
        str(Path(__file__).resolve().parents[2] / "kaggle" / "audit_panel.py")
    )["audit"]
    frame = data(4).drop(index=2)
    frame.columns = [
        c.upper() if c in ("date", "symbol") else c.upper() + "_ADJ" for c in frame
    ]
    frame = frame.rename(columns={"VOLUME_ADJ": "QTY_ADJ"})
    frame["FWD_RET_5"] = 1
    frame["SEGMENT"] = 1
    extra = frame.iloc[[0]].copy()
    extra["SYMBOL"] = "SECOND"
    extra["DATE"] = str(day + timedelta(days=2))
    extra["LOW_ADJ"] = 0
    path = tmp_path / "prices_fixture.csv"
    pd.concat([frame, extra, extra]).to_csv(path, index=False)
    result = inspect(tmp_path)
    assert result["candidate_gaps"] == result["duplicate_keys"] == 1
    assert result["excluded_columns"] == ["FWD_RET_5"]
    assert result["files"][path.name]["invalid_ohlcv"] == 2
    assert (
        result["files"][path.name]["sha256"]
        == hashlib.sha256(path.read_bytes()).hexdigest()
    )
    assert not result["trained"]


def test_future_columns_stripped_before_records(monkeypatch):
    original = pd.DataFrame.itertuples

    def check(frame, **kwargs):
        assert not any(c.startswith(("fwd", "lead", "target")) for c in frame)
        return original(frame, **kwargs)

    monkeypatch.setattr(pd.DataFrame, "itertuples", check)
    audit(data(12).assign(FWD_RET_5=1, FWD_EXC_10=1, LEAD_PRICE=1, target=1))


def test_embargo_and_inner_search_isolation():
    from app.services.cross_sectional import date_grouped_purged_splits
    from app.services.kaggle_research import inner_logistic_search

    dates = [day + timedelta(days=i // 2) for i in range(400)]
    parts = date_grouped_purged_splits(dates, 5, embargo=2)
    blocks = list(parts.values())
    for a, b in zip(blocks, blocks[1:]):
        assert (dates[b[0]] - dates[a[-1]]).days == 8
    with pytest.raises(ValueError):
        date_grouped_purged_splits(dates, 5, embargo=-1)
    rng = np.random.default_rng(421)
    x, y = rng.normal(size=(300, 4)), rng.normal(size=300)
    idx = np.arange(200)
    first = inner_logistic_search(x, y, idx, 5)
    assert first["fit_end"] + 6 < first["validation_start"]
    assert len(first["brier"]) == 3
    x[200:] = 1e6
    y[200:] = 0
    assert first == inner_logistic_search(x, y, idx, 5)
