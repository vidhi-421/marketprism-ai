"""Phase 4 tests: legacy Bhavcopy, turnover, pilot CLI, AMFI check, ensemble ML, ECE."""

import csv
from datetime import date, timedelta

import numpy as np
import pytest

from app.services.ensemble import (
    evaluate_ensemble_experiment,
    expected_calibration_error,
    soft_vote_ensemble,
)
from app.services.history_pipeline import parse_eod_batch
from app.services.quant import adjusted, matrix
from app.workers.pilot import inspect_amfi_file, run_pilot

VALID_ISIN = "INE002A01018"


def test_legacy_nse_and_bse_bhavcopy_and_turnover(tmp_path):
    nse_legacy = tmp_path / "cm02JAN2024bhav.csv"
    with nse_legacy.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "SYMBOL",
                "SERIES",
                "OPEN",
                "HIGH",
                "LOW",
                "CLOSE",
                "TOTTRDQTY",
                "TOTTRDVAL",
                "TIMESTAMP",
                "ISIN",
            ]
        )
        w.writerow(
            [
                "ALPHA",
                "EQ",
                "100",
                "106",
                "99",
                "104",
                "5000",
                "515000.5",
                "02-JAN-2024",
                VALID_ISIN,
            ]
        )
    b_nse = parse_eod_batch(
        nse_legacy, "NSE", source_label="NSE Legacy Archive", as_of_max=date(2025, 1, 1)
    )
    assert b_nse["accepted_count"] == 1
    assert b_nse["formats_detected"] == ["legacy_nse"]
    assert b_nse["turnover_count"] == 1
    assert b_nse["turnover_map"][f"{VALID_ISIN}:NSE:2024-01-02"] == pytest.approx(
        515000.5
    )

    bse_legacy = tmp_path / "EQ020124.CSV"
    with bse_legacy.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "SC_CODE",
                "SC_NAME",
                "OPEN",
                "HIGH",
                "LOW",
                "CLOSE",
                "NO_OF_SHRS",
                "NET_TURNOV",
                "ISIN_CODE",
            ]
        )
        w.writerow(
            ["500325", "ALPHA", "100", "105", "98", "103", "2000", "206000", VALID_ISIN]
        )
    b_bse = parse_eod_batch(
        bse_legacy,
        "BSE",
        source_label="BSE Legacy Archive",
        session_date=date(2024, 1, 2),
        as_of_max=date(2025, 1, 1),
    )
    assert b_bse["accepted_count"] == 1
    assert b_bse["formats_detected"] == ["legacy_bse"]
    assert b_bse["turnover_map"][f"{VALID_ISIN}:BSE:2024-01-02"] == pytest.approx(
        206000.0
    )


def test_pilot_cli_and_amfi_validation(tmp_path):
    data_dir = tmp_path / "eod"
    data_dir.mkdir()
    with (data_dir / "udiff.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "SRC",
                "SGMT",
                "FININSTRMTP",
                "SCTYSRS",
                "TRADDT",
                "ISIN",
                "TCKRSYMB",
                "OPNPRIC",
                "HGHPRIC",
                "LWPRIC",
                "CLSPRIC",
                "TTLTRADGVOL",
                "TTLTRFVAL",
            ]
        )
        w.writerow(
            [
                "NSE",
                "CM",
                "STK",
                "EQ",
                "2024-01-02",
                VALID_ISIN,
                "ALPHA",
                "100",
                "105",
                "99",
                "103",
                "4000",
                "410000",
            ]
        )

    amfi_txt = tmp_path / "NAVAll.txt"
    amfi_txt.write_text(
        "\n".join(
            [
                "Scheme Code;ISIN Div Payout;Scheme Name;Net Asset Value;Date",
                "120503;INF846K01EW2;Sample Direct Growth;145.32;02-Jan-2024",
                "120504;INF846K01EX0;Sample Bad Row;N.A.;02-Jan-2024",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    amfi_res = inspect_amfi_file(amfi_txt)
    assert amfi_res["status"] == "ok"
    assert amfi_res["valid_rows"] == 1 and amfi_res["invalid_rows"] == 1

    report = run_pilot(
        data_dir,
        "NSE",
        source_label="NSE UDiFF Archive",
        amfi_file=amfi_txt,
        run_quant=True,
    )
    assert report["network_used"] is False and report["upstox_used"] is False
    assert report["eod_manifest"]["files_processed"] == 1
    assert report["quant_sample"][VALID_ISIN]["status"] == "INSUFFICIENT_EVIDENCE"


def test_ece_soft_vote_and_ensemble_smoke():
    assert expected_calibration_error(
        np.array([0, 1]), np.array([0.0, 1.0])
    ) == pytest.approx(0.0)
    assert expected_calibration_error(
        np.array([0, 1]), np.array([1.0, 0.0])
    ) == pytest.approx(1.0)
    ens = soft_vote_ensemble(
        {"a": np.array([0.2, 0.8]), "b": np.array([0.6, 0.4])},
        {"a": 3.0, "b": 1.0},
    )
    np.testing.assert_allclose(ens, [0.3, 0.7])

    pytest.importorskip("lightgbm")
    rng = np.random.default_rng(421)
    prices = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 600)))
    records = [
        (
            date(2015, 1, 1) + timedelta(days=i),
            dict(open=p, high=p * 1.02, low=p * 0.98, close=p, volume=100 + i % 20),
            dict(price_factor=1.0, share_factor=1.0, sector_index=100 + i / 100),
        )
        for i, p in enumerate(prices)
    ]
    bars, sector = adjusted(records)
    names, x = matrix(bars, sector)
    out = evaluate_ensemble_experiment(
        x, np.array([b.close for b in bars])[-len(x) :], names, 1
    )
    assert "ensemble" in out["holdout"] and "ece" in out["holdout"]["ensemble"]
    assert sum(out["weights"].values()) == pytest.approx(1.0)
    assert out["regimes"] and out["abstained"] is True
