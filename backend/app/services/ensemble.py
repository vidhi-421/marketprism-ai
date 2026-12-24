"""Additive ensemble ML evaluation, ECE calibration error, and regime analysis.

Reuses existing quant.py splits, models, and strict abstention thresholds
without weakening any promotion or evidence rule.
"""

from __future__ import annotations

from statistics import fmean

import numpy as np

from app.services.quant import (
    BASE,
    HORIZONS,
    SEED,
    calibration_split,
    models,
    partitions,
    scores,
)

VERSION = "daily-ensemble-v1"


def expected_calibration_error(
    y_true: np.ndarray, probs: np.ndarray, *, n_bins: int = 10
) -> float | None:
    """Weighted Expected Calibration Error in [0, 1]."""
    y = np.asarray(y_true, dtype=float)
    p = np.asarray(probs, dtype=float)
    if len(y) == 0 or len(y) != len(p) or n_bins < 2:
        return None
    if not np.isfinite(y).all() or not np.isfinite(p).all():
        return None
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = float(len(y))
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (p >= lo) & (p <= hi if i == n_bins - 1 else p < hi)
        count = int(mask.sum())
        if count == 0:
            continue
        ece += (count / n) * abs(float(p[mask].mean()) - float(y[mask].mean()))
    return float(ece)


def soft_vote_ensemble(
    prob_map: dict[str, np.ndarray], weights: dict[str, float] | None = None
) -> np.ndarray:
    """Combine calibrated model probabilities using normalized non-negative weights."""
    if not prob_map:
        raise ValueError("Empty probability map")
    keys = list(prob_map.keys())
    raw_w = [
        1.0 if weights is None else max(0.0, float(weights.get(k, 0.0))) for k in keys
    ]
    total = sum(raw_w)
    if total <= 0:
        raw_w = [1.0] * len(keys)
        total = float(len(keys))
    out = np.zeros_like(np.asarray(prob_map[keys[0]], dtype=float))
    for k, w in zip(keys, raw_w):
        out += (w / total) * np.asarray(prob_map[k], dtype=float)
    return np.clip(out, 0.0, 1.0)


def metrics_by_regime(
    actual: np.ndarray,
    probs: np.ndarray,
    est: np.ndarray,
    lo: np.ndarray,
    hi: np.ndarray,
    volatility: np.ndarray,
    low_q: float,
    high_q: float,
) -> dict[str, dict]:
    """Slice out-of-sample metrics using caller-supplied (train-only) volatility cutoffs."""
    vol = np.asarray(volatility, dtype=float)
    regimes = {
        "low_vol": vol <= low_q,
        "normal_vol": (vol > low_q) & (vol < high_q),
        "high_vol": vol >= high_q,
    }
    out: dict[str, dict] = {}
    up = (np.asarray(actual) > 0).astype(int)
    for name, mask in regimes.items():
        count = int(mask.sum())
        if count == 0:
            out[name] = dict(n=0)
            continue
        out[name] = dict(
            **scores(actual[mask], probs[mask], est[mask], lo[mask], hi[mask]),
            ece=expected_calibration_error(up[mask], probs[mask]),
        )
    return out


def evaluate_ensemble_experiment(
    x: np.ndarray,
    prices: np.ndarray,
    names: list[str],
    h: int,
) -> dict:
    """Chronological purged evaluation comparing individual models, baselines, and ensemble."""
    if (
        h not in HORIZONS
        or len(x) != len(prices)
        or not np.isfinite(x).all()
        or not np.isfinite(prices).all()
        or np.any(prices <= 0)
    ):
        raise ValueError("Invalid feature matrix")
    y = prices[h:] / prices[:-h] - 1.0
    train, cal, validation, test = partitions(len(y), h)
    train, prob_cal = calibration_split(train, h)
    up = (y > 0).astype(int)
    for idx in (train, prob_cal, cal):
        if min(np.bincount(up[idx], minlength=2)) < 10:
            raise ValueError("Insufficient class support")

    from lightgbm import LGBMClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler().fit(x[train])
    z = np.asarray(scaler.transform(x))
    drift = float(max(abs(z[-30:].mean(axis=0))))

    candidates = models()
    prob_all: dict[str, np.ndarray] = {
        "frequency": np.full(len(x), up[train].mean()),
        "persistence": (x[:, names.index("return_1")] > 0).astype(float),
    }
    member_probs: dict[str, np.ndarray] = {}
    for key, model in candidates.items():
        model.fit(z[train], up[train])
        raw = (
            np.asarray(model.booster_.predict(z, num_threads=1)).reshape(-1, 1)
            if isinstance(model, LGBMClassifier)
            else np.asarray(model.predict_proba(z))[:, 1:2]
        )
        mapping = LogisticRegression(random_state=SEED).fit(raw[prob_cal], up[prob_cal])
        p_cal = mapping.predict_proba(raw)[:, 1]
        prob_all[key] = p_cal
        member_probs[key] = p_cal

    # Weight ensemble strictly using inverse validation Brier (never peeks at holdout!)
    val_briers = {
        k: float(np.mean((p[validation] - up[validation]) ** 2))
        for k, p in member_probs.items()
    }
    weights = {k: 1.0 / max(b, 1e-6) for k, b in val_briers.items()}
    prob_all["ensemble"] = soft_vote_ensemble(member_probs, weights)

    pos_mean = fmean(y[train][up[train] == 1])
    neg_mean = fmean(y[train][up[train] == 0])
    expected = {k: neg_mean + p * (pos_mean - neg_mean) for k, p in prob_all.items()}
    bounds = {
        k: np.quantile(y[cal] - r[cal], [0.05, 0.95]) for k, r in expected.items()
    }

    def eval_split(idx):
        return {
            k: dict(
                **scores(
                    y[idx],
                    p[idx],
                    expected[k][idx],
                    expected[k][idx] + bounds[k][0],
                    expected[k][idx] + bounds[k][1],
                ),
                ece=expected_calibration_error(up[idx], p[idx]),
            )
            for k, p in prob_all.items()
        }

    val_scores = eval_split(validation)
    holdout_scores = eval_split(test)
    best = min([*candidates.keys(), "ensemble"], key=lambda k: val_scores[k]["brier"])
    p_last = float(prob_all[best][-1])
    reasons = []
    for split in (val_scores, holdout_scores):
        if split[best]["brier"] >= min(split[k]["brier"] for k in BASE) or split[best][
            "accuracy"
        ] <= max(split[k]["accuracy"] for k in BASE):
            reasons.append("baseline_not_beaten")
        if split[best]["coverage"] < 0.8:
            reasons.append("poor_interval_coverage")
    if len(test[::h]) < 30:
        reasons.append("insufficient_independent_origins")
    if drift > 3:
        reasons.append("feature_drift")
    if max(p_last, 1.0 - p_last) < 0.6:
        reasons.append("low_confidence")

    vol_idx = names.index("volatility20") if "volatility20" in names else None
    regimes = {}
    if vol_idx is not None:
        low_q, high_q = map(float, np.quantile(x[train, vol_idx], [0.33, 0.67]))
        regimes = metrics_by_regime(
            y[test],
            prob_all[best][test],
            expected[best][test],
            expected[best][test] + bounds[best][0],
            expected[best][test] + bounds[best][1],
            x[test, vol_idx],
            low_q,
            high_q,
        )

    return dict(
        version=VERSION,
        horizon=h,
        selected=best,
        weights={k: w / sum(weights.values()) for k, w in weights.items()},
        validation=val_scores,
        holdout=holdout_scores,
        regimes=regimes,
        drift_z=drift,
        independent_origins=len(test[::h]),
        reasons=sorted(set(reasons)),
        abstained=bool(reasons),
        evidence="INSUFFICIENT_EVIDENCE" if reasons else "HISTORICAL_ONLY",
    )
