"""Offline regressions for private regime transfer. No provider calls."""

from pathlib import Path

import numpy as np
import pytest

from app.services.quant import experiment, research_weights


def test_class_and_volatility_weighting():
    y = np.array([0] * 8 + [1] * 2)
    weights = research_weights(y, np.ones(len(y)))
    assert weights.mean() == pytest.approx(1)
    assert weights[-1] > weights[0] > 0
    with pytest.raises(ValueError):
        research_weights(y[:6], np.arange(6))


def test_regime_transfer_cutoffs(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "kaggle"))
    import raw_close as raw

    assert not set(raw.TRANSFER).intersection(raw.COHORT)
    prices = 100 * np.exp(np.random.default_rng(124).normal(0, 0.01, 815).cumsum())
    names, x, p = raw.regime_design(prices)
    assert len(names) == x.shape[1] and len(x) == len(prices) - 50
    changed = prices.copy()
    changed[650:] *= 1.03
    assert np.array_equal(x[:601], raw.regime_design(changed)[1][:601])
    assert np.isfinite(raw.regime_design(np.ones(100))[1]).all()
    a, _ = experiment(x, p, names, 5, research_balance=True)
    b, _ = experiment(x, np.r_[p[:-40], p[-40:][::-1]], names, 5, research_balance=True)
    assert a["selected"] == b["selected"] and a["validation"] == b["validation"]
    assert a["abstained"] and "evaluation_only" in a["reasons"]
    for fold in a["walk_forward"]:
        assert fold["train_end"] + 5 < fold["probability_start"]
        assert fold["probability_end"] + 5 < fold["cal_start"]
        assert fold["cal_end"] + 5 < fold["test_start"]
