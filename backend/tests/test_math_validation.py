"""Independent mathematical reference tests verifying Phase 4 supplement formulas."""

from math import sqrt
from types import SimpleNamespace

import numpy as np
import pytest

from app.services.analytics import adx, target_arrival_analysis
from app.services.quant import HORIZONS, WINDOW, partitions, readiness
from app.services.research_models import (
    arima_forecast,
    beta_calibration_fit,
    beta_calibration_predict,
    cci,
    champion_challenger,
    detect_market_regime,
    garch11_volatility,
    moving_block_bootstrap_interval,
    purged_stacking_oof,
    quantile_regression_bands,
    select_regularized_features,
    wilson_interval,
)
from app.services.technical import features


def _bars(closes):
    return [
        SimpleNamespace(
            open=c * 0.995, high=c * 1.02, low=c * 0.98, close=float(c), volume=1000
        )
        for c in closes
    ]


def test_macd_12_26_9_and_cci_and_adx_reference():
    rng = np.random.default_rng(421)
    closes = list(100 * np.exp(np.cumsum(rng.normal(0.001, 0.012, 60))))
    bars = _bars(closes)

    # Independent MACD(12, 26, 9) verification
    def ema_seq(vals, n):
        a = 2.0 / (n + 1.0)
        out = [float(np.mean(vals[:n]))]
        for v in vals[n:]:
            out.append(out[-1] + a * (v - out[-1]))
        return out

    e12 = ema_seq(closes, 12)
    e26 = ema_seq(closes, 26)
    macd_line = [x - y for x, y in zip(e12[-len(e26) :], e26)]
    sig9 = ema_seq(macd_line, 9)[-1]
    ind = features(bars[-50:])["indicators"]
    # Verify exact sign and close match using trailing 50 bars
    c50 = closes[-50:]
    e12_50 = ema_seq(c50, 12)
    e26_50 = ema_seq(c50, 26)
    m50 = [x - y for x, y in zip(e12_50[-len(e26_50) :], e26_50)]
    assert ind["macd"] == pytest.approx(m50[-1], rel=1e-9)
    assert ind["signal9"] == pytest.approx(ema_seq(m50, 9)[-1], rel=1e-9)
    _ = sig9

    # Independent CCI(20) using TP = (H+L+C)/3 and 0.015 * mean deviation
    tps = np.array([(b.high + b.low + b.close) / 3.0 for b in bars[-20:]])
    mad = np.mean(np.abs(tps - np.mean(tps)))
    expected_cci = (tps[-1] - np.mean(tps)) / (0.015 * mad)
    assert cci(bars, 20) == pytest.approx(expected_cci, rel=1e-9)
    assert cci(_bars([100.0] * 20), 20) == pytest.approx(0.0)

    # Wilder ADX bounded [0, 100]
    dmi = adx(bars, 14)
    assert dmi is not None and 0 <= dmi["adx"] <= 100


def test_target_arrival_boundary_condition():
    bars = _bars([100.0 + i * 0.2 for i in range(60)])
    last = bars[-1].close
    res = target_arrival_analysis(bars, last, 20)
    assert res["already_reached"] is True
    assert res["mc_hit_probability"] == 1.0
    assert res["mc_miss_probability"] == 0.0
    assert res["mc_time_to_hit"]["median_days"] == 0.0


def test_wilson_interval_and_horizon_minimums():
    wi = wilson_interval(30, 50)
    assert wi is not None and wi["lower"] < 0.6 < wi["upper"]
    assert wilson_interval(0, 0) is None

    r = readiness(0)
    assert r["1D"]["minimum_evidence"] == 374
    assert r["5D"]["minimum_evidence"] == 780
    assert r["20D"]["minimum_evidence"] == 2970
    assert r["60D"]["minimum_evidence"] == 8810
    for h in HORIZONS:
        n_ev = r[f"{h}D"]["minimum_evidence"] - WINDOW + 1 - h
        _, _, _, test = partitions(n_ev, h)
        assert len(test[::h]) >= 30


def test_experimental_arima_garch_beta_mbb_qr_stacking_regime():
    rng = np.random.default_rng(421)
    # AR(1) synthetic returns for pipeline verification
    ar_ret = [0.0]
    for _ in range(199):
        ar_ret.append(0.35 * ar_ret[-1] + rng.normal(0.0, 0.01))
    ar_res = arima_forecast(ar_ret, p=1, d=0, q=1, steps=3)
    assert ar_res["experimental"] is True and not ar_res["abstained"]
    assert len(ar_res["forecasts"]) == 3

    g_res = garch11_volatility(ar_ret, steps=2)
    assert g_res["experimental"] is True and not g_res["abstained"]
    assert 0.0 < g_res["persistence"] < 1.0
    assert g_res["forecast_annual_vol"][0] == pytest.approx(
        g_res["forecast_daily_vol"][0] * sqrt(252.0)
    )

    # Beta calibration monotonicity check
    raw_p = rng.uniform(0.05, 0.95, 120)
    y_bin = (rng.uniform(0, 1, 120) < raw_p).astype(int)
    bc = beta_calibration_fit(raw_p, y_bin)
    grid = np.array([0.1, 0.3, 0.5, 0.7, 0.9])
    cal_grid = beta_calibration_predict(bc, grid)
    assert np.all(np.diff(cal_grid) >= -1e-9)

    # Moving-block bootstrap interval
    mbb = moving_block_bootstrap_interval(
        np.array(ar_ret), alpha=0.10, block_size=5, seed=421
    )
    assert mbb["lower"] < mbb["upper"] and mbb["nominal_coverage"] == pytest.approx(
        0.90
    )

    # Quantile regression non-crossing bands
    x = rng.normal(size=(120, 4))
    y = 0.2 * x[:, 0] - 0.1 * x[:, 1] + rng.normal(0, 0.5, 120)
    bands = quantile_regression_bands(x[:90], y[:90], x[90:])
    assert bands.shape == (30, 3)
    assert np.all(bands[:, 0] <= bands[:, 1]) and np.all(bands[:, 1] <= bands[:, 2])

    # Training-only regularized feature screening
    selected = select_regularized_features(
        x[:90], y[:90], ["f0", "f1", "f2", "f3"], max_features=2
    )
    assert 1 <= len(selected) <= 2

    # Leakage-safe purged stacking (abstains cleanly on 120, fits on 200)
    assert (
        purged_stacking_oof(x, (y > 0).astype(int), horizon=1, n_splits=3)["abstained"]
        is True
    )
    x_lg = rng.normal(size=(200, 4))
    y_lg = (0.3 * x_lg[:, 0] - 0.2 * x_lg[:, 1] + rng.normal(0, 0.5, 200) > 0).astype(
        int
    )
    st = purged_stacking_oof(x_lg, y_lg, horizon=1, n_splits=3)
    assert st["experimental"] is True and not st["abstained"] and st["oof_samples"] > 0

    # Regime classification
    reg = detect_market_regime(list(100 * np.exp(np.cumsum(ar_ret[-40:]))))
    assert reg["trend"] in ("bull", "bear", "sideways")

    # Champion / challenger strict gates
    champ = {
        "validation": {"brier": 0.24, "accuracy": 0.55, "coverage": 0.85},
        "holdout": {"brier": 0.24, "accuracy": 0.55, "coverage": 0.85},
    }
    better = {
        "validation": {"brier": 0.22, "accuracy": 0.58, "coverage": 0.88},
        "holdout": {"brier": 0.22, "accuracy": 0.58, "coverage": 0.88},
    }
    worse_cov = {
        "validation": {"brier": 0.20, "accuracy": 0.60, "coverage": 0.70},
        "holdout": {"brier": 0.20, "accuracy": 0.60, "coverage": 0.85},
    }
    assert champion_challenger(champ, better)["promote"] is True
    assert champion_challenger(champ, worse_cov)["promote"] is False
