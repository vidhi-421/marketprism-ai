from types import SimpleNamespace

import numpy as np
import pytest

from app.services.analytics import (
    adx,
    benchmark_stats,
    breakout_detection,
    compute_quant_suite,
    monte_carlo_scenarios,
    obv,
    risk_ratios,
    roc,
    stochastic,
    target_arrival_analysis,
    var_and_es,
    volume_sma,
    wma,
)


def make_bars(closes, volume=1000):
    bars = []
    for i, c in enumerate(closes):
        v = volume(i) if callable(volume) else volume
        bars.append(
            SimpleNamespace(
                open=c * 0.995,
                high=c * 1.015,
                low=c * 0.985,
                close=float(c),
                volume=int(v),
            )
        )
    return bars


def test_wma_roc_obv_volume_sma_reference():
    closes = [100, 102, 104, 106, 108]
    # (1*102 + 2*104 + 3*106 + 4*108) / 10 = 106.0
    assert wma(closes, 4) == pytest.approx(106.0)
    assert wma(closes, 10) is None
    assert roc(closes, 2) == pytest.approx(108 / 104 - 1.0)
    assert roc(closes, 10) is None

    bars = make_bars([100, 105, 103, 103, 110], volume=lambda i: 100 * (i + 1))
    # +200 -300 +0 +500 = 400
    assert obv(bars) == pytest.approx(400.0)
    assert volume_sma(bars, 3) == pytest.approx((300 + 400 + 500) / 3)


def test_adx_stochastic_and_breakout_no_lookahead():
    # Strictly rising series -> strong +DI, high ADX, breakout above prior channel
    bars = make_bars(
        [100 + i * 2 for i in range(44)] + [198],
        volume=lambda i: 1000 if i < 44 else 2500,
    )
    dmi = adx(bars, 14)
    assert dmi is not None and dmi["plus_di"] > dmi["minus_di"] and dmi["adx"] > 20
    st = stochastic(bars, 14, 3)
    assert st is not None and 0 <= st["k"] <= 100 and 0 <= st["d"] <= 100
    bo = breakout_detection(bars, 20)
    assert (
        bo is not None and bo["state"] == "breakout" and bo["volume_confirmed"] is True
    )

    # Flat prices -> midpoint returned cleanly without ZeroDivisionError
    flat = make_bars([100.0] * 35)
    assert stochastic(flat, 14, 3)["k"] == pytest.approx(50.0)
    assert breakout_detection(flat, 20)["state"] == "inside_range"


def test_risk_ratios_var_es_and_benchmark():
    rng = np.random.default_rng(421)
    asset = list(rng.normal(0.001, 0.015, 250))
    r = risk_ratios(asset, risk_free_annual=0.06, trading_days=252)
    assert r["sharpe"] is not None and r["sortino"] is not None
    assert r["annualized_volatility"] == pytest.approx(
        np.std(asset, ddof=1) * np.sqrt(252)
    )

    # Constant zero returns with zero risk-free rate -> zero vol handled safely
    zero_r = risk_ratios([0.0] * 20, risk_free_annual=0.0)
    assert zero_r["sharpe"] is None and zero_r["sortino"] is None

    v = var_and_es(asset, 0.95)
    assert v is not None and v["expected_shortfall"] >= v["var"] >= 0
    assert var_and_es([0.01, -0.02], 0.95) is None

    # Exact linear beta test: asset = 1.5 * bench
    exact_b = list(rng.normal(0.0, 0.02, 60))
    exact_a = [1.5 * x for x in exact_b]
    bs = benchmark_stats(exact_a, exact_b)
    assert bs["beta"] == pytest.approx(1.5, rel=1e-6)
    assert bs["correlation"] == pytest.approx(1.0, rel=1e-6)


def test_monte_carlo_reproducible_and_target_arrival_abstains():
    rng = np.random.default_rng(421)
    closes = list(100 * np.exp(np.cumsum(rng.normal(0.0005, 0.012, 120))))
    bars = make_bars(closes)

    mc1 = monte_carlo_scenarios(closes[-1], list(np.diff(np.log(closes))), 20, seed=421)
    mc2 = monte_carlo_scenarios(closes[-1], list(np.diff(np.log(closes))), 20, seed=421)
    assert mc1 == mc2
    assert mc1["evidence"] == "SCENARIO_ONLY"
    assert mc1["p05_price"] <= mc1["p50_price"] <= mc1["p95_price"]

    ta = target_arrival_analysis(bars, closes[-1] * 1.05, 20, seed=421)
    assert not ta["abstained"]
    assert ta["mc_hit_probability"] + ta["mc_miss_probability"] == pytest.approx(1.0)
    assert 0.0 <= ta["empirical_hit_probability"] <= 1.0

    short_bars = make_bars(closes[:10])
    ta_short = target_arrival_analysis(short_bars, closes[9] * 1.05, 20)
    assert ta_short["abstained"] and ta_short["evidence"] == "INSUFFICIENT_EVIDENCE"


def test_compute_quant_suite_end_to_end():
    rng = np.random.default_rng(421)
    closes = list(100 * np.exp(np.cumsum(rng.normal(0.0004, 0.01, 60))))
    bars = make_bars(closes)
    suite = compute_quant_suite(bars, benchmark_bars=bars)
    assert suite["sample_size"] == 60
    assert suite["statistics"]["benchmark"]["beta"] == pytest.approx(1.0, rel=1e-6)
    assert suite["monte_carlo20"]["abstained"] is False
