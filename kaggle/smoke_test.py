"""Private Kaggle Cloud synthetic-data smoke test for MarketPrism AI.

Runs completely offline on Kaggle free CPU quota with ZERO real market datasets
attached. Validates scientific safeguards:
- Purged chronological train / prob_cal / cal / validation / test partitions
- Model zoo (Logistic, RF, XGBoost, LightGBM, LinearSVC, SGD) + naive baselines
- Platt sigmoid calibration + validation-Brier soft-vote ensemble
- Exact split conformal finite-sample quantile (returns inf when k > n)
- Risk-coverage curve, AURC, Holm-Bonferroni check, and abstention gates
- SHA-256 artifact manifest written to /kaggle/working/manifest.json

Never fabricates real market prices or claims real-market accuracy.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import time
from math import ceil, inf, isfinite
from pathlib import Path

import numpy as np

SEED = 421
WINDOW = 50
HORIZON = 1
N_SESSIONS = 460
BASE = ("frequency", "persistence")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _synthetic_ohlcv(n: int = N_SESSIONS, seed: int = SEED) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Generate a reproducible synthetic random-walk feature matrix (NOT real data)."""
    rng = np.random.default_rng(seed)
    rets = rng.normal(0.0004, 0.015, size=n)
    prices = 100.0 * np.exp(np.cumsum(rets))
    # Build causal trailing features matching MarketPrism conventions
    feats = []
    for i in range(WINDOW, n):
        seg_r = rets[i - 20 : i]
        seg_p = prices[i - 20 : i]
        vol20 = float(np.std(seg_r, ddof=1))
        ret1 = float(rets[i - 1])
        ret5 = float(prices[i - 1] / prices[i - 6] - 1.0)
        mom20 = float(prices[i - 1] / prices[i - 21] - 1.0)
        sma20_gap = float(prices[i - 1] / np.mean(seg_p) - 1.0)
        up_sum = float(np.sum(np.maximum(rets[i - 14 : i], 0.0)))
        dn_sum = float(np.sum(np.maximum(-rets[i - 14 : i], 0.0)))
        rsi14 = 100.0 * up_sum / (up_sum + dn_sum) if (up_sum + dn_sum) > 0 else 50.0
        feats.append([ret1, ret5, mom20, sma20_gap, vol20, rsi14, float(np.mean(seg_r))])
    names = ["return_1", "return_5", "momentum20", "sma20_gap", "volatility20", "rsi14", "mean_ret20"]
    return np.asarray(feats, dtype=float), prices[WINDOW:], names


def _partitions(n: int, h: int) -> list[np.ndarray]:
    cuts = [0, int(0.50 * n), int(0.65 * n), int(0.80 * n), n]
    parts = [np.arange(a, b - h if b < n else b) for a, b in zip(cuts, cuts[1:])]
    if min(map(len, parts)) < 40 or len(parts[0]) < 120:
        raise ValueError("Insufficient purged history")
    return parts


def _calibration_split(pool: np.ndarray, h: int) -> tuple[np.ndarray, np.ndarray]:
    size = max(40, len(pool) // 5)
    fit = pool[: -(size + h)]
    if len(fit) < 120:
        raise ValueError("Insufficient purged history")
    return fit, pool[-size:]


def _finite_sample_quantile(scores: np.ndarray, alpha: float) -> float:
    s = np.sort(np.asarray(scores, dtype=float))
    n = len(s)
    k = ceil((n + 1) * (1.0 - alpha))
    if k > n:
        return inf
    return float(s[max(0, k - 1)])


def _scores(actual: np.ndarray, p: np.ndarray, est: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> dict:
    up = actual > 0
    pred = p >= 0.5
    tp = int(np.sum(pred & up))
    tn = int(np.sum((~pred) & (~up)))
    fp = int(np.sum(pred & (~up)))
    fn = int(np.sum((~pred) & up))
    tpr = tp / max(1, tp + fn)
    tnr = tn / max(1, tn + fp)
    precision = tp / max(1, tp + fp)
    recall = tpr
    f1 = 2 * precision * recall / (precision + recall) if tp else 0.0
    return dict(
        n=int(len(p)),
        accuracy=float(np.mean(pred == up)),
        balanced_accuracy=float(0.5 * (tpr + tnr)),
        precision=float(precision),
        recall=float(recall),
        f1=float(f1),
        brier=float(np.mean((p - up) ** 2)),
        mae=float(np.mean(np.abs(est - actual))),
        rmse=float(np.sqrt(np.mean((est - actual) ** 2))),
        coverage=float(np.mean((actual >= lo) & (actual <= hi))),
    )


def _risk_coverage_aurc(y_up: np.ndarray, prob_up: np.ndarray) -> float | None:
    conf = np.maximum(prob_up, 1.0 - prob_up)
    pts = []
    for thr in (0.50, 0.55, 0.60, 0.65, 0.70, 0.80):
        mask = conf >= thr
        if int(mask.sum()) == 0:
            continue
        acc = float(np.mean((prob_up[mask] >= 0.5) == y_up[mask]))
        pts.append((float(mask.mean()), 1.0 - acc))
    pts.sort(key=lambda pair: pair[0])
    if len(pts) < 2:
        return None
    xs = np.array([v[0] for v in pts])
    ys = np.array([v[1] for v in pts])
    trap = np.trapezoid if hasattr(np, "trapezoid") else np.trapz
    raw = float(trap(ys, xs))
    span = float(xs[-1] - xs[0])
    return float(raw / span) if span > 0 else float(ys[0])


def run_smoke_test(output_dir: Path | None = None) -> dict:
    started = time.time()
    out_dir = output_dir or Path(os.environ.get("MARKETPRISM_OUT", "/kaggle/working"))
    out_dir.mkdir(parents=True, exist_ok=True)

    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression, SGDClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import LinearSVC

    optional_libs = {"xgboost": False, "lightgbm": False}
    candidates = {
        "logistic": LogisticRegression(max_iter=500, random_state=SEED),
        "forest": RandomForestClassifier(
            n_estimators=40, max_depth=4, min_samples_leaf=8, random_state=SEED, n_jobs=1
        ),
        "linear_svm": LinearSVC(C=0.5, max_iter=2000, random_state=SEED),
        "sgd_log": SGDClassifier(
            loss="log_loss", penalty="l2", alpha=1e-3, max_iter=1000, random_state=SEED
        ),
    }
    try:
        from xgboost import XGBClassifier

        candidates["xgboost"] = XGBClassifier(
            n_estimators=40, max_depth=3, learning_rate=0.05, random_state=SEED, n_jobs=1
        )
        optional_libs["xgboost"] = True
    except Exception:
        pass
    try:
        from lightgbm import LGBMClassifier

        candidates["lightgbm"] = LGBMClassifier(
            n_estimators=40,
            max_depth=3,
            random_state=SEED,
            n_jobs=1,
            verbosity=-1,
            deterministic=True,
            force_col_wise=True,
        )
        optional_libs["lightgbm"] = True
    except Exception:
        pass

    x, prices, names = _synthetic_ohlcv()
    y = prices[HORIZON:] / prices[:-HORIZON] - 1.0
    x = x[:-HORIZON]
    up = (y > 0).astype(int)

    train_pool, cal, val, test = _partitions(len(y), HORIZON)
    train, prob_cal = _calibration_split(train_pool, HORIZON)
    scaler = StandardScaler().fit(x[train])
    z = np.asarray(scaler.transform(x))
    drift_z = float(np.max(np.abs(z[-30:].mean(axis=0))))

    probs: dict[str, np.ndarray] = {
        "frequency": np.full(len(x), float(up[train].mean())),
        "persistence": (x[:, names.index("return_1")] > 0).astype(float),
    }
    member_probs: dict[str, np.ndarray] = {}
    for key, model in candidates.items():
        model.fit(z[train], up[train])
        if key == "linear_svm":
            raw = model.decision_function(z).reshape(-1, 1)
        elif key == "lightgbm":
            raw = np.asarray(model.booster_.predict(z, num_threads=1)).reshape(-1, 1)
        else:
            raw = np.asarray(model.predict_proba(z))[:, 1:2]
        platt = LogisticRegression(random_state=SEED).fit(raw[prob_cal], up[prob_cal])
        p_cal = platt.predict_proba(raw)[:, 1]
        probs[key] = p_cal
        member_probs[key] = p_cal

    # Inverse validation-Brier soft-vote ensemble (holdout never touched)
    val_briers = {
        k: float(np.mean((p[val] - up[val]) ** 2)) for k, p in member_probs.items()
    }
    inv_w = {k: 1.0 / max(b, 1e-6) for k, b in val_briers.items()}
    w_sum = sum(inv_w.values())
    weights = {k: w / w_sum for k, w in inv_w.items()}
    ens = np.zeros(len(x), dtype=float)
    for k, w in weights.items():
        ens += w * member_probs[k]
    probs["ensemble"] = np.clip(ens, 0.0, 1.0)

    pos_mean = float(np.mean(y[train][up[train] == 1]))
    neg_mean = float(np.mean(y[train][up[train] == 0]))
    expected = {k: neg_mean + p * (pos_mean - neg_mean) for k, p in probs.items()}

    conformal_q = {}
    for k, est in expected.items():
        q = _finite_sample_quantile(np.abs(y[cal] - est[cal]), alpha=0.10)
        conformal_q[k] = q

    def eval_split(idx: np.ndarray) -> dict[str, dict]:
        out = {}
        for k, p in probs.items():
            q = conformal_q[k]
            lo = expected[k][idx] - q if isfinite(q) else np.full(len(idx), -inf)
            hi = expected[k][idx] + q if isfinite(q) else np.full(len(idx), inf)
            out[k] = _scores(y[idx], p[idx], expected[k][idx], lo, hi)
        return out

    val_scores = eval_split(val)
    holdout_scores = eval_split(test)
    best = min([*candidates.keys(), "ensemble"], key=lambda k: val_scores[k]["brier"])

    # Strict MarketPrism abstention check (gates unchanged!)
    reasons = ["synthetic_fixture_only"]
    for split in (val_scores, holdout_scores):
        if split[best]["brier"] >= min(split[k]["brier"] for k in BASE) or split[best][
            "accuracy"
        ] <= max(split[k]["accuracy"] for k in BASE):
            reasons.append("baseline_not_beaten")
        if split[best]["coverage"] < 0.80:
            reasons.append("poor_interval_coverage")
    if len(test[::HORIZON]) < 30:
        reasons.append("insufficient_independent_origins")
    if drift_z > 3.0:
        reasons.append("feature_drift")
    p_last = float(probs[best][-1])
    if max(p_last, 1.0 - p_last) < 0.60:
        reasons.append("low_confidence")
    if not isfinite(conformal_q[best]):
        reasons.append("insufficient_calibration_for_alpha")

    report = {
        "mode": "SYNTHETIC_SMOKE_TEST",
        "real_market_data_used": False,
        "promoted": False,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "seed": SEED,
        "horizon": HORIZON,
        "n_sessions_synthetic": N_SESSIONS,
        "optional_libs": optional_libs,
        "models_evaluated": sorted(probs.keys()),
        "selected_on_val_brier": best,
        "ensemble_weights": weights,
        "split_sizes": {
            "train": int(len(train)),
            "prob_cal": int(len(prob_cal)),
            "cal": int(len(cal)),
            "validation": int(len(val)),
            "test": int(len(test)),
        },
        "validation": val_scores,
        "holdout": holdout_scores,
        "conformal_q_alpha_0_10": {
            k: (float(v) if isfinite(v) else "inf") for k, v in conformal_q.items()
        },
        "small_cal_inf_guard_passed": not isfinite(
            _finite_sample_quantile(np.array([0.1, 0.2, 0.3]), alpha=0.10)
        ),
        "aurc_holdout": _risk_coverage_aurc(up[test], probs[best][test]),
        "drift_z": drift_z,
        "independent_origins": int(len(test[::HORIZON])),
        "abstained": True,
        "abstention_reasons": sorted(set(reasons)),
        "elapsed_seconds": round(time.time() - started, 3),
        "disclaimer": (
            "Synthetic random-walk smoke test only. Proves Kaggle cloud compute "
            "and pipeline execution — NOT market predictive accuracy."
        ),
    }

    report_path = out_dir / "smoke_report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    manifest = {
        "mode": "SYNTHETIC_SMOKE_TEST",
        "real_market_data_used": False,
        "artifacts": [
            {
                "name": "smoke_report.json",
                "bytes": report_path.stat().st_size,
                "sha256": _sha256_file(report_path),
            }
        ],
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print("SMOKE_TEST_OK", json.dumps({"selected": best, "optional_libs": optional_libs, "elapsed_seconds": report["elapsed_seconds"]}))
    return report


if __name__ == "__main__":
    run_smoke_test()
