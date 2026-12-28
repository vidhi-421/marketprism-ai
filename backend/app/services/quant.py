"""Daily educational experiments. No network, order handling or LLM dependencies."""

import hashlib
import json
from statistics import fmean
from types import SimpleNamespace

import numpy as np

from app.services import conformal as cf
from app.services.technical import WINDOW, features

VERSION = "daily-purged-v3"
SEED = 421
HORIZONS = (1, 5, 20, 60)
BASE = ("frequency", "persistence")


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, allow_nan=False, default=str).encode()
    ).hexdigest()


def matrix(rows, sectors):
    """Each row at t is measurable at the end of t, including action effects."""
    output = []
    use_sector = sectors is not None
    for i in range(WINDOW - 1, len(rows)):
        window = rows[i + 1 - WINDOW : i + 1]
        info = features(window)
        m = {**info["indicators"], **info["rolling"]}
        if m["rsi14"] is None:
            raise ValueError("Undefined RSI")
        price = window[-1].close
        row = {
            k: m[k]
            for k in (
                "rsi14",
                "volume_ratio",
                "atr_percent",
                "return_1",
                "return_5",
                "momentum20",
                "volatility20",
                "mean_log_return20",
                "maximum_drawdown50",
            )
        }
        for k in (
            "sma20",
            "ema20",
            "bollinger_upper",
            "bollinger_lower",
            "vwap20_typical",
        ):
            row[k] = m[k] / price - 1
        row["macd_gap"] = (m["macd"] - m["signal9"]) / price
        row["distance_support"] = price / info["support_zone"][0] - 1
        row["distance_resistance"] = info["resistance_zone"][1] / price - 1
        row["patterns"] = len(info["patterns"])
        if use_sector:
            row["relative_sector20"] = m["momentum20"] - (
                sectors[i] / sectors[i - 20] - 1
            )
        output.append(row)
    if not output:
        raise ValueError("Insufficient history")
    return list(output[0]), np.array([list(r.values()) for r in output], dtype=float)


def adjusted(records):
    bars = []
    sectors = []
    price_scale = volume_scale = 1.0
    for day, raw, event in records:
        price_scale /= event["price_factor"]
        volume_scale *= event["share_factor"]
        bar = SimpleNamespace(
            **{k: raw[k] * price_scale for k in ("open", "high", "low", "close")},
            volume=raw["volume"] * volume_scale,
        )
        if bars and abs(bar.close / bars[-1].close - 1) > 0.30:
            raise ValueError("Unexplained price gap")
        bars.append(bar)
        sectors.append(event["sector_index"])
    if any(sectors) and not all(sectors):
        raise ValueError("Partial sector history")
    return bars, sectors if all(sectors) else None


def partitions(n, h):
    # n labelled origins. Remove every label touching the next block.
    cuts = [0, int(0.50 * n), int(0.65 * n), int(0.80 * n), n]
    parts = [np.arange(a, b - h if b < n else b) for a, b in zip(cuts, cuts[1:])]
    if min(map(len, parts)) < 40 or len(parts[0]) < 120:
        raise ValueError("Insufficient purged history")
    return parts


def calibration_split(pool, h):
    size = max(40, len(pool) // 5)
    fit = pool[: -(size + h)]
    if len(fit) < 120:
        raise ValueError("Insufficient purged history")
    return fit, pool[-size:]


def readiness(count):
    """Structural minima only. Class balance and evidence gates still apply."""
    result = {}
    for h in HORIZONS:
        n = 2 * (160 + 2 * h)
        while True:
            try:
                train, _, _, test = partitions(n, h)
                calibration_split(train, h)
            except ValueError:
                n += 1
                continue
            break
        required = n + h + WINDOW - 1
        # ceil(n/5) holdout origins, at least 30 spaced h apart
        evidence = max(required, 145 * h + 1 + h + WINDOW - 1)
        result[f"{h}D"] = dict(
            minimum_fit=required,
            missing_fit=max(0, required - count),
            minimum_evidence=evidence,
            missing_evidence=max(0, evidence - count),
        )
    return result


def scores(actual, p, est, lo, hi):
    up = actual > 0
    pred = p >= 0.5
    tp = int(np.sum(pred & up))
    precision = tp / max(1, int(pred.sum()))
    recall = tp / max(1, int(up.sum()))
    return dict(
        n=len(p),
        accuracy=float(np.mean(pred == up)),
        precision=precision,
        recall=recall,
        f1=2 * precision * recall / (precision + recall) if tp else 0.0,
        brier=float(np.mean((p - up) ** 2)),
        mae=float(np.mean(abs(est - actual))),
        rmse=float(np.mean((est - actual) ** 2) ** 0.5),
        width=float(np.mean(hi - lo)),
        coverage=float(np.mean((actual >= lo) & (actual <= hi))),
    )


def models():
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression

    opts: dict = dict(n_estimators=60, max_depth=4, random_state=SEED, n_jobs=1)
    options: dict = dict(
        logistic=LogisticRegression(max_iter=500, random_state=SEED),
        forest=RandomForestClassifier(**opts, min_samples_leaf=8),
    )
    try:
        from xgboost import XGBClassifier

        options["xgboost"] = XGBClassifier(**opts, learning_rate=0.05)
    except ImportError:
        pass
    try:
        from lightgbm import LGBMClassifier

        options["lightgbm"] = LGBMClassifier(
            **opts, verbosity=-1, deterministic=True, force_col_wise=True
        )
    except ImportError:
        pass
    return options


def _quality(metrics):
    for field in ("accuracy", "brier"):
        v = metrics[field]
        if type(v) not in (float, int) or not 0 <= v <= 1:
            raise ValueError("Invalid score")
    return metrics["brier"], metrics["accuracy"]


def benchmark_failures(split, key):
    """Apply identical strict comparisons in evaluation and registry review."""
    current = split[key]
    loss, accuracy = _quality(current)
    reasons = []
    for baseline in BASE:
        other_loss, other_accuracy = _quality(split[baseline])
        if loss >= other_loss or accuracy <= other_accuracy:
            reasons.append("baseline_not_beaten")
            break
    if any(isinstance(current[k], bool) for k in ("coverage", "ece", "width")):
        raise ValueError("Invalid score")
    if not 0.8 <= current["coverage"] <= 1:
        reasons.append("poor_interval_coverage")
    if not 0 <= current["ece"] <= 0.10:
        reasons.append("calibration_error")
    if not 0 < current["width"] or not np.isfinite(current["width"]):
        reasons.append("invalid_interval")
    return reasons


def fold_stable(fold):
    """Require improving Brier vs both naive forecasts in every refit."""
    loss, _ = _quality(fold)
    return (
        not isinstance(fold["coverage"], bool)
        and all(
            not isinstance(fold["baseline_brier"][k], bool)
            and 0 <= loss < fold["baseline_brier"][k] <= 1
            for k in BASE
        )
        and 0.8 <= fold["coverage"] <= 1
    )


def research_weights(y, vol):
    # Preserve all labels. Balance only the estimator fit, never probability calibration.
    scale = np.bincount(y, minlength=2)
    if not scale.min():
        raise ValueError("Single class")
    regime = vol > np.median(vol)
    weights = np.ones(len(y))
    for mask in (y, regime.astype(int)):
        counts = np.bincount(mask, minlength=2)
        weights *= np.sqrt(len(y) / (2 * counts[mask]))
    return weights / weights.mean()


def experiment(
    x: np.ndarray,
    prices: np.ndarray,
    names: list[str],
    h: int,
    *,
    targets: np.ndarray | None = None,
    diagnostics=None,
    research_balance: bool = False,
) -> tuple[dict, dict]:
    if (
        h not in HORIZONS
        or len(x) != len(prices)
        or not np.isfinite(x).all()
        or not np.isfinite(prices).all()
        or np.any(prices <= 0)
    ):
        raise ValueError("Invalid feature matrix")
    y = prices[h:] / prices[:-h] - 1 if targets is None else targets
    if targets is not None and (
        targets.shape != prices.shape or not np.isfinite(targets).all()
    ):
        raise ValueError("Invalid labels")
    train, cal, validation, test = partitions(len(y), h)
    train, prob_cal = calibration_split(train, h)
    up = (y > 0).astype(int)
    for idx in (train, prob_cal, cal):
        if min(np.bincount(up[idx], minlength=2)) < 10:
            raise ValueError("Insufficient class support")
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler().fit(x[train])
    z = np.asarray(scaler.transform(x))
    drift = max(abs(z[-30:].mean(axis=0)))

    def fit(model, inputs, idx):
        if not research_balance:
            return model.fit(inputs[idx], up[idx])
        weights = research_weights(up[idx], x[idx, names.index("volatility20")])
        return model.fit(inputs[idx], up[idx], sample_weight=weights)

    def calibrate(raw, idx):
        if not research_balance:
            return LogisticRegression(random_state=SEED).fit(raw[idx], up[idx])
        # Centre neutral pseudo-observations on the calibration mean.
        # Overlapping h-day labels supply fewer independent observations.
        centre = np.full((2, 1), raw[idx].mean())
        return LogisticRegression(random_state=SEED, C=4).fit(
            np.vstack([raw[idx], centre]),
            np.r_[up[idx], 0, 1],
            sample_weight=np.r_[np.full(len(idx), 1 / h), 2.0, 2.0],
        )

    candidates = models()
    probability = {
        "frequency": np.full(len(x), up[train].mean()),
        "persistence": (x[:, names.index("return_1")] > 0).astype(float),
    }
    calibration = {}
    importance = {}
    for key, model in candidates.items():
        fit(model, z, train)
        raw = (
            np.asarray(model.booster_.predict(z, num_threads=1)).reshape(-1, 1)
            if key == "lightgbm"
            else np.asarray(model.predict_proba(z))[:, 1:2]
        )
        mapping = calibrate(raw, prob_cal)
        calibration[key] = mapping
        probability[key] = mapping.predict_proba(raw)[:, 1]
        weights = (
            abs(model.coef_[0])
            if isinstance(model, LogisticRegression)
            else model.feature_importances_
        )
        importance[key] = dict(zip(names, map(float, weights)))
    # Select once on validation. Holdout cannot influence selection or calibration.
    positive = fmean(y[train][up[train] == 1])
    negative = fmean(y[train][up[train] == 0])
    expected = {k: negative + p * (positive - negative) for k, p in probability.items()}
    bounds = {}
    for k, estimate in expected.items():
        radius = cf.split_conformal_fit(y[cal], estimate[cal])["q_hat"]
        bounds[k] = np.array([-radius, radius])

    def evaluate(idx):
        results = {
            k: scores(
                y[idx],
                p[idx],
                expected[k][idx],
                expected[k][idx] + bounds[k][0],
                expected[k][idx] + bounds[k][1],
            )
            for k, p in probability.items()
        }

        for k, predictions in probability.items():
            report = cf.compute_classification_report(up[idx], predictions[idx])
            for field in ("ece", "mce"):
                results[k][field] = report[field]
        return results

    validation_scores = evaluate(validation)
    best = min(candidates, key=lambda k: validation_scores[k]["brier"])
    holdout = evaluate(test)
    p = float(probability[best][-1])
    r = float(expected[best][-1])
    lo, hi = map(float, bounds[best] + r)
    reasons = [] if targets is None and not research_balance else ["evaluation_only"]
    for split in (validation_scores, holdout):
        reasons.extend(benchmark_failures(split, best))
    if len(test[::h]) < 30:
        reasons.append("insufficient_independent_origins")
    if drift > 3:
        reasons.append("feature_drift")
    if max(p, 1 - p) < 0.6:
        reasons.append("low_confidence")
    # Secondary expanding-origin evaluation. Freeze the selected family.
    # No fold may use a label touching the next calibration or test block.
    folds = []
    for block in np.array_split(test, 3):
        end = int(block[0]) - h
        recent = np.arange(end - len(cal), end)
        past = np.arange(int(recent[0]) - h)
        if any(min(np.bincount(up[idx], minlength=2)) < 10 for idx in (past, recent)):
            reasons.append("sparse_walk_forward_fold")
            folds.append(dict(abstained=True))
            continue
        past, fold_cal = calibration_split(past, h)
        if any(min(np.bincount(up[idx], minlength=2)) < 10 for idx in (past, fold_cal)):
            reasons.append("sparse_walk_forward_fold")
            folds.append(dict(abstained=True))
            continue
        transform = StandardScaler().fit(x[past])
        inputs = np.asarray(transform.transform(x[: int(block[-1]) + 1]))
        refit = models()[best]
        fit(refit, inputs, past)
        values = (
            np.asarray(refit.booster_.predict(inputs, num_threads=1)).reshape(-1, 1)
            if best == "lightgbm"
            else np.asarray(refit.predict_proba(inputs))[:, 1:2]
        )
        scale = calibrate(values, fold_cal)
        prob = scale.predict_proba(values)[:, 1]
        avg_up = fmean(y[past][up[past] == 1])
        avg_down = fmean(y[past][up[past] == 0])
        estimate = avg_down + prob * (avg_up - avg_down)
        high = cf.split_conformal_fit(y[recent], estimate[recent])["q_hat"]
        low = -high
        folds.append(
            dict(
                train_end=int(past[-1]),
                probability_start=int(fold_cal[0]),
                probability_end=int(fold_cal[-1]),
                baseline_brier={
                    "frequency": float(np.mean((up[past].mean() - up[block]) ** 2)),
                    "persistence": float(
                        np.mean((probability["persistence"][block] - up[block]) ** 2)
                    ),
                },
                cal_start=int(recent[0]),
                cal_end=int(recent[-1]),
                test_start=int(block[0]),
                **scores(
                    y[block],
                    prob[block],
                    estimate[block],
                    estimate[block] + low,
                    estimate[block] + high,
                ),
            )
        )
        if not fold_stable(folds[-1]):
            reasons.append("unstable_walk_forward")
    result: dict = dict(
        version=VERSION,
        seed=SEED,
        horizon=h,
        selected=best,
        split_bounds={
            k: [int(idx[0]), int(idx[-1])]
            for k, idx in zip(
                ("train", "probability", "residual", "validation", "test"),
                (train, prob_cal, cal, validation, test),
            )
        },
        validation=validation_scores,
        holdout=holdout,
        walk_forward=folds,
        importance=importance[best],
        drift_z=float(drift),
        independent_origins=len(test[::h]),
        reasons=sorted(set(reasons)),
        abstained=bool(reasons),
        evidence="INSUFFICIENT_EVIDENCE" if reasons else "HISTORICAL_ONLY",
    )
    if not reasons:
        result.update(
            probability_up=p,
            confidence=max(p, 1 - p),
            uncertainty=min(p, 1 - p),
            expected_return=r,
            downside=min(1.0, max(0.0, -lo)),
            interval90=[max(-1.0, lo), hi],
        )
    artifact = dict(
        model=candidates[best],
        scaler=scaler,
        calibration=calibration[best],
        names=names,
        class_means=(negative, positive),
        offsets=bounds[best],
        version=VERSION,
    )
    if diagnostics is not None:
        diagnostics(result, z, y, probability, expected, train, cal, test, h)
    return result, artifact
