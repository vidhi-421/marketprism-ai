"""Phase 6 independent audit tests locking down confirmed defect fixes."""

from math import sqrt
from types import SimpleNamespace

import numpy as np
import pytest

from app.adapters.provider import HistoricalBackfillProvider
from app.services.analytics import (
    arithmetic_returns,
    compute_quant_suite,
    log_returns,
    risk_ratios,
    var_and_es,
)
from app.services.conformal import cqr_fit, cqr_predict
from app.services.research_models import holm_bonferroni


def _make_bars(closes):
    return [
        SimpleNamespace(
            open=c * 0.995,
            high=c * 1.015,
            low=c * 0.985,
            close=float(c),
            volume=1000,
        )
        for c in closes
    ]


def test_quant_suite_arithmetic_sharpe_and_log_vol_separation():
    rng = np.random.default_rng(421)
    closes = list(100.0 * np.exp(np.cumsum(rng.normal(0.001, 0.02, 100))))
    bars = _make_bars(closes)
    suite = compute_quant_suite(bars)

    arith = arithmetic_returns(closes)
    logs = log_returns(closes)
    expected_ratios = risk_ratios(arith)
    assert suite["statistics"]["sharpe"] == pytest.approx(
        expected_ratios["sharpe"], rel=1e-9
    )
    assert suite["statistics"]["annualized_return"] == pytest.approx(
        expected_ratios["annualized_return"], rel=1e-9
    )
    assert suite["volatility"]["annualized_log_volatility"] == pytest.approx(
        float(np.std(logs, ddof=1)) * sqrt(252.0), rel=1e-9
    )
    # Var/ES positive-loss convention explicit
    v = var_and_es([0.01, 0.02, 0.03, 0.04, 0.05], 0.95)
    assert v["convention"] == "positive_loss_fraction"
    assert v["var"] == 0.0 and v["expected_shortfall"] == 0.0
    assert v["tail_return_quantile"] > 0.0


def test_signed_cqr_midpoint_collapse_on_severe_overcoverage():
    # Raw interval [-5, 5] around y=0 -> signed q_hat = -5.0
    cal = cqr_fit(np.zeros(20), np.full(20, -5.0), np.full(20, 5.0), alpha=0.10)
    assert cal["q_hat"] == pytest.approx(-5.0)
    # Test interval [-1, 1] shrinks past zero width -> collapses to midpoint [0, 0]
    lo, hi = cqr_predict(cal, np.array([-1.0, -8.0]), np.array([1.0, 8.0]))
    assert lo[0] == pytest.approx(0.0) and hi[0] == pytest.approx(0.0)
    assert lo[1] == pytest.approx(-3.0) and hi[1] == pytest.approx(3.0)


def test_holm_bonferroni_step_down():
    res = holm_bonferroni([0.01, 0.04, 0.03, 0.20], alpha=0.05)
    assert res["assumption"] == "arbitrary_dependence_valid"
    # Sorted: 0.01 (*4=0.04 <= 0.05 rej), 0.03 (*3=0.09 > 0.05 stop), 0.04, 0.20
    assert res["rejected"] == [True, False, False, False]
    assert res["adjusted_p_values"][0] == pytest.approx(0.04)
    assert res["adjusted_p_values"][2] == pytest.approx(0.09)
    assert res["adjusted_p_values"][1] == pytest.approx(0.09)
    assert res["adjusted_p_values"][3] == pytest.approx(0.20)
    with pytest.raises(ValueError):
        holm_bonferroni([1.2])


def test_historical_backfill_provider_contract():
    for method in (
        "history",
        "listings",
        "announcements",
        "actions",
        "entitled",
        "fetch_daily_chunk",
        "fetch_corporate_actions",
    ):
        assert hasattr(HistoricalBackfillProvider, method)
