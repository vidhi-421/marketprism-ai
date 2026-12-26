"""FIXTURE ONLY. Never report these outputs as exchange performance."""

from datetime import date, timedelta

import numpy as np
import pytest

from app.services.quant import (
    HORIZONS,
    adjusted,
    digest,
    experiment,
    matrix,
    partitions,
)


def fixture(n=1000):
    rng = np.random.default_rng(421)
    prices = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    return [
        (
            date(2010, 1, 1) + timedelta(days=i),
            dict(open=p, high=p * 1.02, low=p * 0.98, close=p, volume=100 + i % 20),
            dict(price_factor=1.0, share_factor=1.0, sector_index=100 + i / 100),
        )
        for i, p in enumerate(prices)
    ]


@pytest.fixture(scope="module")
def inputs():
    bars, sector = adjusted(fixture())
    names, x = matrix(bars, sector)
    return names, x, np.array([b.close for b in bars])[-len(x) :]


def test_no_future_input(inputs):
    names, x, _ = inputs
    bars, sector = adjusted(fixture()[:120])
    labels, early = matrix(bars, sector)
    assert labels == names
    np.testing.assert_array_equal(early, x[: len(early)])
    assert "relative_sector20" in names
    assert digest(fixture(100)) != digest(fixture(101))


@pytest.mark.parametrize("h", HORIZONS)
def test_fixture(h, inputs):
    pytest.importorskip("lightgbm")
    names, x, prices = inputs
    if h == 60:
        # The original long-horizon probability block contains only up labels.
        with pytest.raises(ValueError, match="Insufficient class support"):
            experiment(x, prices, names, h)
        bars, sector = adjusted(fixture(2400))
        names, x = matrix(bars, sector)
        prices = np.array([b.close for b in bars])[-len(x) :]
    parts = partitions(len(prices) - h, h)
    for a, b in zip(parts, parts[1:]):
        assert a[-1] + h < b[0]
    result, artifact = experiment(x, prices, names, h)
    bounds = list(result["split_bounds"].values())
    assert all(a[1] + h < b[0] for a, b in zip(bounds, bounds[1:]))
    assert artifact["names"] == names and result["abstained"]
    assert "probability_up" not in result
    assert len(result["holdout"]) == 6 and len(result["walk_forward"]) == 3
    for fold in result["walk_forward"]:
        if not fold.get("abstained"):
            assert fold["train_end"] + h < fold["cal_start"]
            assert fold["cal_end"] + h < fold["test_start"]
    print("FIXTURE ONLY", h, result["selected"], result["holdout"][result["selected"]])
    if h == 1:
        changed = prices.copy()
        changed[parts[-1]] *= 1.001
        replay, _ = experiment(x, changed, names, h)
        assert replay["validation"] == result["validation"]
        assert replay["selected"] == result["selected"]


def test_worker_persists_fitted_fixture(tmp_path, monkeypatch):
    pytest.importorskip("lightgbm")
    import json
    from hashlib import sha256
    from unittest.mock import MagicMock

    from app.workers import intelligence

    records = fixture(500)
    db = MagicMock()
    db.execute.return_value.fetchone.return_value = (None,)
    db.execute.return_value.fetchall.return_value = []
    monkeypatch.setattr(intelligence, "today", lambda: records[-1][0])
    monkeypatch.setattr(intelligence, "dataset", lambda *_: records)
    monkeypatch.setattr(intelligence, "approved", lambda: True)
    intelligence.run(db, "NSE:FIXTURE", tmp_path)
    writes = [
        args
        for args, _ in db.execute.call_args_list
        if "insert into marketprism_quant.registry" in args[0]
    ]
    assert len(writes) == 4
    for _, params in writes:
        json.dumps(params[-2].obj, allow_nan=False)
    sha = writes[0][1][-1]
    assert sha and sha256((tmp_path / (sha + ".model")).read_bytes()).hexdigest() == sha


def test_rolling_reference():
    from app.services.technical import features

    bars, _ = adjusted(fixture(50))
    close = np.array([b.close for b in bars])
    rolling = features(bars)["rolling"]
    assert rolling["sma20"] == pytest.approx(np.mean(close[-20:]))
    assert rolling["bollinger_upper"] == pytest.approx(
        close[-20:].mean() + 2 * close[-20:].std()
    )
    assert rolling["volatility20"] == pytest.approx(
        np.diff(np.log(close[-21:])).std(ddof=1)
    )
    assert rolling["maximum_drawdown50"] == pytest.approx(
        min(close / np.maximum.accumulate(close) - 1)
    )


def test_minimum_observations():
    from app.services.quant import WINDOW, calibration_split, readiness

    for h in HORIZONS:
        counts = readiness(0)[f"{h}D"]
        for key in ("fit", "evidence"):
            n = counts["minimum_" + key] - WINDOW + 1 - h
            train, _, _, test = partitions(n, h)
            calibration_split(train, h)
            if key == "evidence":
                assert len(test[::h]) >= 30
            assert readiness(n + WINDOW + h - 2)[f"{h}D"]["missing_" + key] == 1


def test_short_input():
    with pytest.raises(ValueError):
        partitions(70, 20)
