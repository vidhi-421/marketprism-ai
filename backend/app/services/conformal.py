"""Conformal uncertainty quantification, dependence-aware CIs, and selective prediction.

Audit notes (Phase 5):
- Split Conformal & CQR finite-sample quantiles return math.inf when
  ceil((n + 1) * (1 - alpha)) > n rather than silently clipping to the sample max.
- Adaptive Conformal Inference (ACI) enforces delayed outcome availability for
  multi-horizon forecasts via an explicit horizon buffer (zero leakage).
- Weighted conformal quantile is explicitly documented as a causal exponential
  approximation, distinct from Xu & Xie (2023) SPCI (lagged residual regression).
- Coverage CIs report both IID Wilson and dependence-aware moving-block bootstrap
  intervals plus lag-1 autocorrelation effective sample size (n_eff).
"""

from __future__ import annotations

from collections import deque
from math import ceil, inf, isfinite

import numpy as np

from app.services.research_models import wilson_interval


def _finite_sample_quantile(scores: np.ndarray, alpha: float) -> float:
    """Exact split-conformal quantile: k = ceil((n + 1) * (1 - alpha)); inf if k > n."""
    s = np.sort(np.asarray(scores, dtype=float))
    n = len(s)
    if s.ndim != 1 or not np.isfinite(s).all() or n == 0 or not 0.0 < alpha < 1.0:
        raise ValueError("Invalid nonconformity scores or alpha")
    k = ceil((n + 1) * (1.0 - alpha))
    if k > n:
        return inf
    return float(s[max(0, k - 1)])


def effective_sample_size(indicators: np.ndarray) -> float:
    """Lag-1 autocorrelation adjusted effective sample size bounded in [1, n]."""
    arr = np.asarray(indicators, dtype=float)
    n = len(arr)
    if n <= 2:
        return float(max(1, n))
    centered = arr - float(np.mean(arr))
    denom = float(np.sum(centered * centered))
    if denom <= 1e-12:
        return float(n)
    rho1 = float(np.sum(centered[:-1] * centered[1:]) / denom)
    rho1 = max(-0.95, min(0.95, rho1))
    n_eff = n * (1.0 - rho1) / (1.0 + rho1)
    return float(max(1.0, min(float(n), n_eff)))


def block_bootstrap_coverage_ci(
    covered: np.ndarray,
    *,
    block_size: int = 5,
    n_boot: int = 400,
    seed: int = 421,
) -> dict | None:
    """Dependence-aware moving-block bootstrap 95% CI for empirical coverage."""
    hits = np.asarray(covered, dtype=float)
    n = len(hits)
    if n < 5:
        return None
    b = max(1, min(block_size, n))
    n_starts = n - b + 1
    n_blocks = (n + b - 1) // b
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        starts = rng.integers(0, n_starts, size=n_blocks)
        sample = np.concatenate([hits[s : s + b] for s in starts])[:n]
        means[i] = float(np.mean(sample))
    lo, hi = np.quantile(means, [0.025, 0.975])
    return dict(
        method="moving_block_bootstrap",
        block_size=b,
        point=float(np.mean(hits)),
        lower=float(lo),
        upper=float(hi),
        n=n,
    )


def _binary_inputs(labels, probabilities):
    y = np.asarray(labels, dtype=float)
    p = np.asarray(probabilities, dtype=float)
    if (
        y.ndim != 1
        or y.size == 0
        or y.shape != p.shape
        or not np.isin(y, [0, 1]).all()
        or not ((p >= 0) & (p <= 1)).all()
    ):
        raise ValueError("Expected aligned binary labels and finite probabilities")
    return y.astype(int), p


def compute_classification_report(
    y_true_up: np.ndarray,
    prob_up: np.ndarray,
    *,
    n_bins: int = 10,
) -> dict:
    """Accuracy, balanced accuracy, precision, recall, F1, Brier, ECE & Wilson CI."""
    y, p = _binary_inputs(y_true_up, prob_up)
    if not 1 <= n_bins <= 1000:
        raise ValueError("Invalid bin count")
    pred = (p >= 0.5).astype(int)
    tp = int(np.sum((pred == 1) & (y == 1)))
    tn = int(np.sum((pred == 0) & (y == 0)))
    fp = int(np.sum((pred == 1) & (y == 0)))
    fn = int(np.sum((pred == 0) & (y == 1)))
    tpr = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    tnr = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    balanced_acc = 0.5 * (tpr + tnr)
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tpr
    f1 = (
        2.0 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    correct = (pred == y).astype(int)
    acc = float(np.mean(correct))
    brier = float(np.mean((p - y) ** 2))
    # Binned ECE
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins = []
    ece = 0.0
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (p >= lo) & (p <= hi if i == n_bins - 1 else p < hi)
        cnt = int(mask.sum())
        if cnt:
            forecast, observed = float(p[mask].mean()), float(y[mask].mean())
            gap = abs(forecast - observed)
            bins.append(
                dict(
                    lower=float(lo),
                    upper=float(hi),
                    n=cnt,
                    forecast=forecast,
                    observed=observed,
                    gap=gap,
                )
            )
            ece += (cnt / len(y)) * gap
    n_eff = effective_sample_size(correct)
    return dict(
        n=len(y),
        effective_n=n_eff,
        accuracy=acc,
        balanced_accuracy=float(balanced_acc) if tp + fn and tn + fp else None,
        reliability_bins=bins,
        mce=max(b["gap"] for b in bins),
        precision=float(precision),
        recall=float(recall),
        f1=float(f1),
        brier=brier,
        ece=float(ece),
        accuracy_ci_iid=wilson_interval(int(correct.sum()), len(y)),
    )


def split_conformal_fit(
    y_cal: np.ndarray,
    y_pred_cal: np.ndarray,
    *,
    alpha: float = 0.10,
) -> dict:
    """Fit symmetric split conformal half-width on a purged calibration split."""
    y = np.asarray(y_cal, dtype=float)
    yhat = np.asarray(y_pred_cal, dtype=float)
    if len(y) == 0 or len(y) != len(yhat):
        raise ValueError("Aligned non-empty calibration arrays required")
    if not np.isfinite(y).all() or not np.isfinite(yhat).all():
        raise ValueError("Non-finite calibration inputs")
    residuals = np.abs(y - yhat)
    q_hat = _finite_sample_quantile(residuals, alpha)
    return dict(
        method="split_conformal",
        alpha=alpha,
        nominal_coverage=1.0 - alpha,
        n_cal=len(y),
        q_hat=q_hat,
        finite=isfinite(q_hat),
        abstained=not isfinite(q_hat),
        reason=None if isfinite(q_hat) else "insufficient_calibration_for_alpha",
        disclaimer=(
            "Marginally valid under exchangeability only; not guaranteed under "
            "financial market shift or autocorrelation."
        ),
    )


def split_conformal_predict(
    calibrator: dict, y_pred: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    yhat = np.asarray(y_pred, dtype=float)
    q = float(calibrator["q_hat"])
    if not isfinite(q):
        return np.full_like(yhat, -inf), np.full_like(yhat, inf)
    return yhat - q, yhat + q


def cqr_fit(
    y_cal: np.ndarray,
    q_lo_cal: np.ndarray,
    q_hi_cal: np.ndarray,
    *,
    alpha: float = 0.10,
) -> dict:
    """Conformalized Quantile Regression (Romano, Patterson & Candes 2019)."""
    y = np.asarray(y_cal, dtype=float)
    lo = np.asarray(q_lo_cal, dtype=float)
    hi = np.asarray(q_hi_cal, dtype=float)
    if len(y) == 0 or not (len(y) == len(lo) == len(hi)):
        raise ValueError("Aligned non-empty CQR calibration arrays required")
    if not (np.isfinite(y).all() and np.isfinite(lo).all() and np.isfinite(hi).all()):
        raise ValueError("Non-finite CQR calibration inputs")
    scores = np.maximum(lo - y, y - hi)
    q_hat = _finite_sample_quantile(scores, alpha)
    return dict(
        method="conformalized_quantile_regression",
        alpha=alpha,
        nominal_coverage=1.0 - alpha,
        n_cal=len(y),
        q_hat=q_hat,
        finite=isfinite(q_hat),
        abstained=not isfinite(q_hat),
        reason=None if isfinite(q_hat) else "insufficient_calibration_for_alpha",
        disclaimer=(
            "Adaptive heteroskedastic interval; finite-sample guarantee assumes "
            "exchangeability."
        ),
    )


def cqr_predict(
    calibrator: dict, q_lo: np.ndarray, q_hi: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    lo = np.asarray(q_lo, dtype=float)
    hi = np.asarray(q_hi, dtype=float)
    q = float(calibrator["q_hat"])
    if not isfinite(q):
        return np.full_like(lo, -inf), np.full_like(hi, inf)
    adj_lo = lo - q
    adj_hi = hi + q
    # When signed q_hat < 0 collapses an over-covering interval past width 0,
    # collapse to the midpoint rather than flipping the inverted bounds wider.
    crossed = adj_lo > adj_hi
    if np.any(crossed):
        mid = 0.5 * (adj_lo[crossed] + adj_hi[crossed])
        adj_lo = adj_lo.copy()
        adj_hi = adj_hi.copy()
        adj_lo[crossed] = mid
        adj_hi[crossed] = mid
    return adj_lo, adj_hi


def weighted_conformal_quantile(
    scores: np.ndarray,
    *,
    alpha: float = 0.10,
    decay: float = 0.98,
) -> float:
    """Causal exponential time-decayed weighted-conformal approximation (not SPCI)."""
    s = np.asarray(scores, dtype=float)
    n = len(s)
    if (
        s.ndim != 1
        or not np.isfinite(s).all()
        or n < 5
        or not 0.0 < alpha < 1.0
        or not 0.5 <= decay <= 1.0
    ):
        raise ValueError("Invalid scores, alpha, or decay")
    if decay == 1:
        return _finite_sample_quantile(s, alpha)
    # At prediction time the newest calibration point is one step old.
    ages = np.arange(n, 0, -1, dtype=float)
    w = decay**ages
    order = np.argsort(s)
    s_sorted = s[order]
    w_sorted = w[order]
    cdf = np.cumsum(w_sorted)
    target = (1.0 - alpha) * (cdf[-1] + 1.0)  # unit test mass at infinity
    idx = int(np.searchsorted(cdf, target, side="left"))
    return float(s_sorted[idx]) if idx < n else inf


def spci_lagged_quantile_forecast(
    residuals: np.ndarray,
    *,
    window: int = 10,
    alpha: float = 0.10,
    seed: int = 421,
) -> dict:
    """Causal SPCI-style conditional quantile predictor on lagged residual windows.

    Distinct from weighted_conformal_quantile: fits a quantile-estimating model
    on sliding lags (R_{t-w}, ..., R_{t-1}) -> R_t and returns the upper
    (1 - alpha) conditional absolute residual forecast.
    """
    from sklearn.ensemble import GradientBoostingRegressor

    r = np.abs(np.asarray(residuals, dtype=float))
    if len(r) < max(35, window + 20) or not 0.0 < alpha < 1.0:
        return dict(
            method="spci_lagged_quantile",
            abstained=True,
            reason="insufficient_residual_history",
        )
    x_lag = np.array([r[i - window : i] for i in range(window, len(r))])
    y_lag = r[window:]
    model = GradientBoostingRegressor(
        loss="quantile",
        alpha=1.0 - alpha,
        n_estimators=50,
        max_depth=2,
        random_state=seed,
    )
    model.fit(x_lag[:-1], y_lag[:-1])
    q_next = float(max(0.0, model.predict(x_lag[-1:].reshape(1, -1))[0]))
    return dict(
        method="spci_lagged_quantile",
        abstained=False,
        window=window,
        alpha=alpha,
        q_hat=q_next,
        n_train=len(y_lag) - 1,
        disclaimer="Experimental SPCI-style lagged residual quantile estimator (Xu & Xie 2023 inspired).",
    )


def adaptive_conformal_sequence(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    cal_residuals: np.ndarray,
    *,
    alpha: float = 0.10,
    gamma: float = 0.05,
    decay: float = 1.0,
    horizon: int = 1,
) -> dict:
    """Adaptive Conformal Inference (Gibbs & Candes 2021) with delayed outcome buffer.

    For horizon h > 1, outcome y_t is NOT revealed until step t + h, preventing
    multi-horizon leakage during online alpha_t adaptation.
    """
    if horizon < 1:
        raise ValueError("Horizon must be >= 1")
    y = np.asarray(y_true, dtype=float)
    yhat = np.asarray(y_pred, dtype=float)
    history = list(np.abs(np.asarray(cal_residuals, dtype=float)))
    if len(y) == 0 or len(y) != len(yhat) or len(history) < 10:
        raise ValueError("Invalid ACI inputs")
    alpha_t = alpha
    pending: deque[tuple[int, float, bool]] = deque()
    lows, highs, alphas, covered = [], [], [], []
    for t, (yt, yp) in enumerate(zip(y, yhat)):
        # Reveal only outcomes that have matured by step t (reveal_at <= t)
        while pending and pending[0][0] <= t:
            _due, res_val, hit_val = pending.popleft()
            err = 0.0 if hit_val else 1.0
            alpha_t = float(np.clip(alpha_t + gamma * (alpha - err), 0.005, 0.995))
            history.append(res_val)

        q = (
            _finite_sample_quantile(np.array(history), alpha_t)
            if decay >= 1.0
            else weighted_conformal_quantile(
                np.array(history), alpha=alpha_t, decay=decay
            )
        )
        lo, hi = (yp - q, yp + q) if isfinite(q) else (-inf, inf)
        hit = bool(lo <= yt <= hi)
        lows.append(float(lo))
        highs.append(float(hi))
        alphas.append(float(alpha_t))
        covered.append(hit)
        pending.append((t + horizon, abs(float(yt - yp)), hit))

    cov_arr = np.asarray(covered, dtype=float)
    widths = [(hi - lo) for lo, hi in zip(lows, highs) if isfinite(lo) and isfinite(hi)]
    return dict(
        method="adaptive_conformal_inference",
        horizon=horizon,
        target_alpha=alpha,
        gamma=gamma,
        decay=decay,
        empirical_coverage=float(np.mean(cov_arr)),
        effective_n=effective_sample_size(cov_arr),
        coverage_ci_iid=wilson_interval(int(cov_arr.sum()), len(cov_arr)),
        coverage_ci_mbb=block_bootstrap_coverage_ci(
            cov_arr, block_size=max(5, horizon)
        ),
        mean_width=float(np.mean(widths)) if widths else inf,
        final_alpha=alpha_t,
        pending_unrevealed=len(pending),
        lowers=lows,
        uppers=highs,
        alphas=alphas,
        covered=covered,
    )


def evaluate_interval_coverage(
    y_true: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
    *,
    alpha: float = 0.10,
    block_size: int = 5,
) -> dict:
    """Audit empirical coverage, Winkler score, IID + dependence-aware CIs, and shift."""
    y = np.asarray(y_true, dtype=float)
    lo = np.asarray(lower, dtype=float)
    hi = np.asarray(upper, dtype=float)
    if len(y) == 0 or not (len(y) == len(lo) == len(hi)):
        raise ValueError("Aligned non-empty arrays required")
    hits = ((y >= lo) & (y <= hi)).astype(float)
    widths = hi - lo
    below = np.maximum(0.0, lo - y)
    above = np.maximum(0.0, y - hi)
    winkler = widths + (2.0 / alpha) * (below + above)
    cov = float(np.mean(hits))
    tail_n = max(1, len(y) // 4)
    recent_cov = float(np.mean(hits[-tail_n:]))
    shift_detected = (1.0 - alpha) - recent_cov > 0.12
    return dict(
        n=len(y),
        effective_n=effective_sample_size(hits),
        nominal_coverage=1.0 - alpha,
        empirical_coverage=cov,
        recent_coverage=recent_cov,
        shift_detected=bool(shift_detected),
        mean_width=float(np.mean(widths)),
        mean_winkler_score=float(np.mean(winkler)),
        coverage_ci_iid=wilson_interval(int(hits.sum()), len(y)),
        coverage_ci_mbb=block_bootstrap_coverage_ci(hits, block_size=block_size),
    )


def risk_coverage_curve(
    y_up: np.ndarray,
    prob_up: np.ndarray,
    *,
    thresholds: tuple[float, ...] = (
        0.50,
        0.55,
        0.60,
        0.65,
        0.70,
        0.75,
        0.80,
        0.85,
        0.90,
    ),
) -> dict:
    """Selective prediction risk-coverage curve, balanced accuracy, and AURC."""
    y, p = _binary_inputs(y_up, prob_up)
    conf = np.maximum(p, 1.0 - p)
    points = []
    for t in thresholds:
        mask = conf >= t
        cnt = int(mask.sum())
        cov = cnt / len(y)
        if cnt == 0:
            points.append(
                dict(
                    threshold=t,
                    coverage=0.0,
                    n=0,
                    accuracy=None,
                    balanced_accuracy=None,
                    risk=None,
                    brier=None,
                )
            )
            continue
        rep = compute_classification_report(y[mask], p[mask])
        points.append(
            dict(
                threshold=t,
                coverage=cov,
                n=cnt,
                accuracy=rep["accuracy"],
                balanced_accuracy=rep["balanced_accuracy"],
                risk=1.0 - rep["accuracy"],
                brier=rep["brier"],
                accuracy_ci=rep["accuracy_ci_iid"],
            )
        )
    # Integrate the empirical step curve, accepting tied confidences together.
    order = np.argsort(-conf)
    ends = np.flatnonzero(np.r_[np.diff(conf[order]) != 0, True]) + 1
    errors = np.cumsum(((p >= 0.5) != y)[order])
    aurc = float(np.dot(np.diff(np.r_[0, ends]), errors[ends - 1] / ends) / len(y))
    valid = sorted(
        (pt["coverage"], pt["risk"]) for pt in points if pt["risk"] is not None
    )
    aurc_raw = (
        float(np.trapezoid([v[1] for v in valid], [v[0] for v in valid]))
        if len(valid) >= 2
        else None
    )
    for point in points:
        point["withheld"] = len(y) - point["n"]
        point["abstention_rate"] = point["withheld"] / len(y)
    return dict(total_n=len(y), points=points, aurc=aurc, aurc_raw=aurc_raw)
