"""Analytical fixtures only. No performance claims or external connections."""

import math

import numpy as np
import pytest

from app.services import conformal as cf
from app.services.analytics import var_and_es
from app.services.post_upstox_pipeline import (
    POST_UPSTOX_STEPS,
    partial_publish_horizons,
    run_post_upstox_pipeline,
)


def test_empirical_shortfall_fractional_atom():
    # Worst 1.5 observations contain the outlier and half a tied observation.
    result = var_and_es([0, -0.02, -0.02, -0.02, -0.11], 0.70)
    assert result["var"] == pytest.approx(0.02)
    assert result["expected_shortfall"] == pytest.approx(0.08)
    gains = var_and_es([0.02] * 5)
    assert gains["signed_expected_shortfall"] == -0.02
    assert gains["expected_shortfall"] == 0
    assert var_and_es([0] * 4 + [math.nan]) is None


def test_weighted_test_mass_and_rank():
    scores = np.arange(10.0)
    assert cf.weighted_conformal_quantile(scores, decay=1) == 9
    assert math.isinf(cf.weighted_conformal_quantile(scores[:8], decay=1))
    assert math.isinf(cf.weighted_conformal_quantile(scores, decay=0.8))
    assert cf.weighted_conformal_quantile(scores, alpha=0.4, decay=0.8) == 8
    with pytest.raises(ValueError):
        cf.weighted_conformal_quantile(scores + math.inf)


def test_delayed_feedback_cannot_change_earlier_predictions():
    def run(first):
        return cf.adaptive_conformal_sequence(
            np.r_[first, np.zeros(8)], np.zeros(9), np.ones(50), horizon=5
        )

    before, after = run(0), run(10)
    for field in ("alphas", "lowers", "uppers"):
        assert before[field][:5] == after[field][:5]
    assert before["alphas"][5] > after["alphas"][5]


@pytest.mark.parametrize(
    "y,p", [([0.1], [0]), ([1], [1.01]), ([0], [math.nan]), ([0], [[0]])]
)
def test_malformed_calibration_rejected(y, p):
    for fn in (cf.compute_classification_report, cf.risk_coverage_curve):
        with pytest.raises(ValueError):
            fn(np.array(y), np.array(p))


def test_reliability_and_tied_selective_risk():
    y = np.array([1, 0, 1, 0])
    p = np.array([1.0, 0.0, 0.75, 0.75])
    rep = cf.compute_classification_report(y, p, n_bins=4)
    assert rep["mce"] == pytest.approx(1 / 6)
    assert rep["ece"] == pytest.approx(1 / 8)
    assert sum(b["n"] for b in rep["reliability_bins"]) == 4
    for order in ([0, 1, 2, 3], [1, 0, 3, 2]):
        curve = cf.risk_coverage_curve(y[order], p[order], thresholds=(0.9,))
        assert curve["aurc"] == pytest.approx(1 / 8)
        assert curve["points"][0]["withheld"] == 2
    assert cf.compute_classification_report(y[:1], p[:1])["balanced_accuracy"] is None


def test_missing_or_failed_stage_halts_without_logging_inputs():
    def fail(_):
        raise ValueError("private input")

    for handlers in (
        {},
        {POST_UPSTOX_STEPS[0]: fail},
        {POST_UPSTOX_STEPS[0]: lambda _: {"status": "BLOCKED"}},
        {POST_UPSTOX_STEPS[0]: lambda _: {"ok": "false"}},
        {POST_UPSTOX_STEPS[0]: lambda _: {"ok": False}},
    ):
        output = run_post_upstox_pipeline("fixture", handlers)
        assert output["status"] == "failed" and output["completed_steps"] == 0
        assert len(output["steps"]) == 1
        assert "private input" not in str(output)
    cards = {
        "1D": {"abstained": None},
        "5D": {"abstained": False, "abstention_reasons": ["stale"]},
    }
    assert not partial_publish_horizons(cards)["published"]
