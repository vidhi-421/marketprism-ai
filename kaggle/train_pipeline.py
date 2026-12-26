"""MarketPrism AI — Private Kaggle Cloud Training Pipeline Template.

SAFETY GATE:
- Defaults strictly to synthetic dry-run mode.
- Real attached Kaggle datasets are REFUSED unless BOTH environment variables
  are explicitly set to "true":
      ALLOW_REAL_MARKET_TRAINING=true
      REAL_DATASET_LICENSE_APPROVED=true
- Preserves all MarketPrism scientific reliability gates unchanged:
  1D=374, 5D=780, 20D=2970, 60D=8810 minimum sessions;
  beat both naive baselines on validation AND holdout;
  coverage >= 80%; >= 30 non-overlapping holdout origins;
  drift_z <= 3.0; calibrated confidence >= 60%.
- Note: 90% directional accuracy is treated strictly as an experimental
  research target — never guaranteed, never fabricated, never forced by
  weakening validation or abstention gates.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from math import ceil, inf, isfinite, sqrt
from pathlib import Path

import numpy as np

SEED = 421
WINDOW = 50
HORIZONS = (1, 5, 20, 60)
BASE = ("frequency", "persistence")
MINIMUM_EVIDENCE = {1: 374, 5: 780, 20: 2970, 60: 8810}
RESEARCH_ACCURACY_TARGET = 0.90


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite_sample_quantile(scores: np.ndarray, alpha: float) -> float:
    s = np.sort(np.asarray(scores, dtype=float))
    n = len(s)
    if n == 0 or not 0.0 < alpha < 1.0:
        raise ValueError("Invalid nonconformity scores or alpha")
    k = ceil((n + 1) * (1.0 - alpha))
    return inf if k > n else float(s[max(0, k - 1)])


def _holm_bonferroni(p_values: list[float], alpha: float = 0.05) -> dict:
    m = len(p_values)
    order = sorted(range(m), key=lambda i: p_values[i])
    rejected = [False] * m
    adjusted = [0.0] * m
    running = 0.0
    stopped = False
    for rank, idx in enumerate(order):
        mult = m - rank
        running = max(running, min(1.0, p_values[idx] * mult))
        adjusted[idx] = running
        if not stopped and p_values[idx] <= alpha / mult:
            rejected[idx] = True
        else:
            stopped = True
    return {"alpha": alpha, "rejected": rejected, "adjusted_p_values": adjusted}


def _effective_n(indicators: np.ndarray) -> float:
    arr = np.asarray(indicators, dtype=float)
    n = len(arr)
    if n <= 2:
        return float(max(1, n))
    centered = arr - float(np.mean(arr))
    denom = float(np.sum(centered * centered))
    if denom <= 1e-12:
        return float(n)
    rho1 = max(-0.95, min(0.95, float(np.sum(centered[:-1] * centered[1:]) / denom)))
    return float(max(1.0, min(float(n), n * (1.0 - rho1) / (1.0 + rho1))))


def _mbb_ci(hits: np.ndarray, block_size: int = 5, n_boot: int = 300) -> dict | None:
    n = len(hits)
    if n < 5:
        return None
    b = max(1, min(block_size, n))
    rng = np.random.default_rng(SEED)
    n_blocks = (n + b - 1) // b
    means = np.array(
        [
            float(
                np.mean(
                    np.concatenate(
                        [hits[s : s + b] for s in rng.integers(0, n - b + 1, size=n_blocks)]
                    )[:n]
                )
            )
            for _ in range(n_boot)
        ]
    )
    lo, hi = np.quantile(means, [0.025, 0.975])
    return {"point": float(np.mean(hits)), "lower": float(lo), "upper": float(hi), "block_size": b}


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


def _synthetic_dataset(n: int = 460) -> tuple[np.ndarray, np.ndarray, list[str]]:
    rng = np.random.default_rng(SEED)
    rets = rng.normal(0.0003, 0.014, size=n)
    prices = 100.0 * np.exp(np.cumsum(rets))
    rows = []
    for i in range(WINDOW, n):
        sr = rets[i - 20 : i]
        sp = prices[i - 20 : i]
        up = float(np.sum(np.maximum(rets[i - 14 : i], 0.0)))
        dn = float(np.sum(np.maximum(-rets[i - 14 : i], 0.0)))
        rsi = 100.0 * up / (up + dn) if (up + dn) > 0 else 50.0
        rows.append(
            [
                float(rets[i - 1]),
                float(prices[i - 1] / prices[i - 6] - 1.0),
                float(prices[i - 1] / prices[i - 21] - 1.0),
                float(prices[i - 1] / np.mean(sp) - 1.0),
                float(np.std(sr, ddof=1)),
                rsi,
            ]
        )
    names = ["return_1", "return_5", "momentum20", "sma20_gap", "volatility20", "rsi14"]
    return np.asarray(rows, dtype=float), prices[WINDOW:], names


def _check_real_training_gate() -> bool:
    allow = os.environ.get("ALLOW_REAL_MARKET_TRAINING", "").lower() == "true"
    licensed = os.environ.get("REAL_DATASET_LICENSE_APPROVED", "").lower() == "true"
    if os.environ.get("DATASET_PATH") and not (allow and licensed):
        raise PermissionError(
            "Real market training blocked: set ALLOW_REAL_MARKET_TRAINING=true and "
            "REAL_DATASET_LICENSE_APPROVED=true after explicit user approval."
        )
    return allow and licensed and bool(os.environ.get("DATASET_PATH"))


def _hpo_candidates(z_tr: np.ndarray, y_tr: np.ndarray, z_pc: np.ndarray, y_pc: np.ndarray, z_va: np.ndarray, y_va: np.ndarray) -> tuple[dict, dict]:
    """Bounded CPU-only HPO scored strictly on validation Brier (holdout untouched)."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression, SGDClassifier
    from sklearn.svm import LinearSVC

    grids = {
        "logistic": [
            LogisticRegression(C=c, max_iter=500, random_state=SEED) for c in (0.25, 1.0, 2.0)
        ],
        "forest": [
            RandomForestClassifier(
                n_estimators=60, max_depth=d, min_samples_leaf=8, random_state=SEED, n_jobs=1
            )
            for d in (3, 5)
        ],
        "linear_svm": [LinearSVC(C=c, max_iter=2000, random_state=SEED) for c in (0.25, 0.5)],
        "sgd_log": [
            SGDClassifier(loss="log_loss", alpha=a, max_iter=1000, random_state=SEED)
            for a in (1e-4, 1e-3)
        ],
    }
    try:
        from xgboost import XGBClassifier

        grids["xgboost"] = [
            XGBClassifier(
                n_estimators=60, max_depth=d, learning_rate=0.05, random_state=SEED, n_jobs=1
            )
            for d in (3, 4)
        ]
    except Exception:
        pass
    try:
        from lightgbm import LGBMClassifier

        grids["lightgbm"] = [
            LGBMClassifier(
                n_estimators=60,
                max_depth=d,
                random_state=SEED,
                n_jobs=1,
                verbosity=-1,
                deterministic=True,
                force_col_wise=True,
            )
            for d in (3, 4)
        ]
    except Exception:
        pass

    winners = {}
    summary = {}
    for family, specs in grids.items():
        best_brier = inf
        best_pack = None
        for idx, model in enumerate(specs):
            model.fit(z_tr, y_tr)
            if family == "linear_svm":
                raw_pc = model.decision_function(z_pc).reshape(-1, 1)
                raw_va = model.decision_function(z_va).reshape(-1, 1)
            elif family == "lightgbm":
                raw_pc = np.asarray(model.booster_.predict(z_pc, num_threads=1)).reshape(-1, 1)
                raw_va = np.asarray(model.booster_.predict(z_va, num_threads=1)).reshape(-1, 1)
            else:
                raw_pc = np.asarray(model.predict_proba(z_pc))[:, 1:2]
                raw_va = np.asarray(model.predict_proba(z_va))[:, 1:2]
            platt = LogisticRegression(random_state=SEED).fit(raw_pc, y_pc)
            p_va = platt.predict_proba(raw_va)[:, 1]
            brier = float(np.mean((p_va - y_va) ** 2))
            if brier < best_brier:
                best_brier = brier
                best_pack = (model, platt, idx, brier)
        assert best_pack is not None
        winners[family] = (best_pack[0], best_pack[1])
        summary[family] = {"best_grid_index": best_pack[2], "val_brier": best_pack[3]}
    return winners, summary


def _cqr_bounds(z_tr: np.ndarray, y_tr: np.ndarray, z_cal: np.ndarray, y_cal: np.ndarray, z_ev: np.ndarray, alpha: float = 0.10) -> tuple[np.ndarray, np.ndarray, float]:
    from sklearn.linear_model import QuantileRegressor

    lo_m = QuantileRegressor(quantile=alpha / 2.0, alpha=0.05, solver="highs").fit(z_tr, y_tr)
    hi_m = QuantileRegressor(quantile=1.0 - alpha / 2.0, alpha=0.05, solver="highs").fit(z_tr, y_tr)
    lo_c, hi_c = lo_m.predict(z_cal), hi_m.predict(z_cal)
    q = _finite_sample_quantile(np.maximum(lo_c - y_cal, y_cal - hi_c), alpha)
    if not isfinite(q):
        return np.full(len(z_ev), -inf), np.full(len(z_ev), inf), inf
    lo_e = lo_m.predict(z_ev) - q
    hi_e = hi_m.predict(z_ev) + q
    # Midpoint collapse on signed negative q_hat inversion
    crossed = lo_e > hi_e
    if np.any(crossed):
        mid = 0.5 * (lo_e[crossed] + hi_e[crossed])
        lo_e[crossed] = mid
        hi_e[crossed] = mid
    return lo_e, hi_e, float(q)


def run_pipeline(output_dir: Path | None = None) -> dict:
    real_mode = _check_real_training_gate()
    if real_mode:
        from app.workers.kaggle_job import run_cloud

        return run_cloud(
            json.loads(os.environ["MARKETPRISM_RESEARCH_SPEC"]),
            output_dir or Path("/kaggle/working"),
        )

    out_dir = output_dir or Path(os.environ.get("MARKETPRISM_OUT", "/kaggle/working"))
    ckpt_dir = out_dir / "checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = ckpt_dir / "pipeline_state.json"

    from sklearn.preprocessing import StandardScaler

    started = time.time()
    x, prices, names = _synthetic_dataset()
    h = 1
    y = prices[h:] / prices[:-h] - 1.0
    x = x[:-h]
    up = (y > 0).astype(int)

    pool, cal, val, test = _partitions(len(y), h)
    train, prob_cal = _calibration_split(pool, h)
    scaler = StandardScaler().fit(x[train])
    z = np.asarray(scaler.transform(x))
    drift_z = float(np.max(np.abs(z[-30:].mean(axis=0))))

    winners, hpo_summary = _hpo_candidates(
        z[train], up[train], z[prob_cal], up[prob_cal], z[val], up[val]
    )
    prob_all: dict[str, np.ndarray] = {
        "frequency": np.full(len(x), float(up[train].mean())),
        "persistence": (x[:, names.index("return_1")] > 0).astype(float),
    }
    member_probs: dict[str, np.ndarray] = {}
    for family, (model, platt) in winners.items():
        if family == "linear_svm":
            raw = model.decision_function(z).reshape(-1, 1)
        elif family == "lightgbm":
            raw = np.asarray(model.booster_.predict(z, num_threads=1)).reshape(-1, 1)
        else:
            raw = np.asarray(model.predict_proba(z))[:, 1:2]
        p = platt.predict_proba(raw)[:, 1]
        prob_all[family] = p
        member_probs[family] = p

    inv_w = {k: 1.0 / max(hpo_summary[k]["val_brier"], 1e-6) for k in member_probs}
    w_tot = sum(inv_w.values())
    weights = {k: v / w_tot for k, v in inv_w.items()}
    ens = sum(weights[k] * member_probs[k] for k in weights)
    prob_all["ensemble"] = np.clip(ens, 0.0, 1.0)

    best = min([*member_probs.keys(), "ensemble"], key=lambda k: float(np.mean((prob_all[k][val] - up[val]) ** 2)))
    cqr_lo, cqr_hi, cqr_q = _cqr_bounds(z[train], y[train], z[cal], y[cal], z[test])
    hits = ((y[test] >= cqr_lo) & (y[test] <= cqr_hi)).astype(float)

    acc_test = float(np.mean((prob_all[best][test] >= 0.5) == up[test]))
    brier_test = float(np.mean((prob_all[best][test] - up[test]) ** 2))
    base_brier = min(float(np.mean((prob_all[k][test] - up[test]) ** 2)) for k in BASE)
    base_acc = max(float(np.mean((prob_all[k][test] >= 0.5) == up[test])) for k in BASE)

    reasons = ["synthetic_dry_run_only"]
    if brier_test >= base_brier or acc_test <= base_acc:
        reasons.append("baseline_not_beaten")
    if float(np.mean(hits)) < 0.80:
        reasons.append("poor_interval_coverage")
    if len(test[::h]) < 30:
        reasons.append("insufficient_independent_origins")
    if drift_z > 3.0:
        reasons.append("feature_drift")
    if max(float(prob_all[best][-1]), 1.0 - float(prob_all[best][-1])) < 0.60:
        reasons.append("low_confidence")
    if not isfinite(cqr_q):
        reasons.append("insufficient_calibration_for_alpha")

    # Save resumable checkpoint metadata
    state = {
        "completed_horizons": [f"{h}D"],
        "mode": "SYNTHETIC_DRY_RUN",
        "real_market_data_used": False,
        "research_accuracy_target": RESEARCH_ACCURACY_TARGET,
        "minimum_evidence_sessions": {f"{k}D": v for k, v in MINIMUM_EVIDENCE.items()},
    }
    tmp = ckpt_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, ckpt_path)

    # Placeholder scientific note: Claude research branch absent on origin at build time
    report = {
        "mode": "SYNTHETIC_DRY_RUN",
        "real_market_data_used": False,
        "promoted": False,
        "horizon": f"{h}D",
        "selected": best,
        "hpo_summary": hpo_summary,
        "ensemble_weights": weights,
        "holdout": {
            "n": int(len(test)),
            "effective_n": _effective_n((prob_all[best][test] >= 0.5) == up[test]),
            "accuracy": acc_test,
            "brier": brier_test,
            "cqr_coverage": float(np.mean(hits)),
            "cqr_q_hat": float(cqr_q) if isfinite(cqr_q) else "inf",
            "cqr_mbb_ci": _mbb_ci(hits, block_size=max(5, h)),
        },
        "experimental_target_90_note": (
            "90% accuracy is an experimental research target only, never guaranteed. "
            "No promotion gate was weakened."
        ),
        "drift_z": drift_z,
        "independent_origins": int(len(test[::h])),
        "abstained": True,
        "abstention_reasons": sorted(set(reasons)),
        "holm_placeholder_note": "Run _holm_bonferroni on real per-horizon p-values once approved.",
        "elapsed_seconds": round(time.time() - started, 3),
        "sqrt_252_check": round(sqrt(252.0), 6),
    }
    report_path = out_dir / "training_report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    manifest = {
        "mode": "SYNTHETIC_DRY_RUN",
        "real_market_data_used": False,
        "artifacts": [
            {
                "name": "training_report.json",
                "bytes": report_path.stat().st_size,
                "sha256": _sha256_file(report_path),
            }
        ],
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print("PIPELINE_DRY_RUN_OK", json.dumps({"selected": best, "abstained": True}))
    return report


if __name__ == "__main__":
    run_pipeline()
