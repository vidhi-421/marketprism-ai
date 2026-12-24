"""Conformal uncertainty quantification and selective prediction helpers.

Honest disclaimer: finite-sample marginal coverage guarantees for split conformal
and CQR assume exchangeability. Financial time series exhibit autocorrelation and
distribution shift, so empirical coverage must always be audited out of sample.
"""

from __future__ import annotations

from math import ceil

import numpy as np

from app.services.research_models import wilson_interval


def _finite_sample_quantile(scores: np.ndarray, alpha: float) -> float:
    s = np.sort(np.asarray(scores, dtype=float))
    n = len(s)
    if n == 0 or not 0.0 < alpha < 1.0:
        raise ValueError("Invalid nonconformity scores or alpha")
    level = min(1.0, ceil((n + 1) * (1.0 - alpha)) / n)
    idx = min(n - 1, max(0, ceil(level * n) - 1))
    return float(s[idx])


def split_conformal_fit(
    y_cal: np.ndarray,
    y_pred_cal: np.ndarray,
    *,
    alpha: float = 0.10,
) -> dict:
    """Fit symmetric split conformal half-width on a purged calibration split."""
    y = np.asarray(y_cal, dtype=float)
    yhat = np.asarray(y_pred_cal, dtype=float)
    if len(y) < 10 or len(y) != len(yhat):
        raise ValueError("Need at least 10 aligned calibration observations")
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
    if len(y) < 10 or not (len(y) == len(lo) == len(hi)):
        raise ValueError("Need at least 10 aligned calibration observations")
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
    adj_lo = lo - q
    adj_hi = hi + q
    # Ensure non-crossing if raw quantile predictions ever touched
    return np.minimum(adj_lo, adj_hi), np.maximum(adj_lo, adj_hi)


def weighted_conformal_quantile(
    scores: np.ndarray,
    *,
    alpha: float = 0.10,
    decay: float = 0.98,
) -> float:
    """Causal time-decayed weighted conformal quantile (older scores downweighted)."""
    s = np.asarray(scores, dtype=float)
    n = len(s)
    if n < 5 or not 0.0 < alpha < 1.0 or not 0.5 <= decay <= 1.0:
        raise ValueError("Invalid scores, alpha, or decay")
    ages = np.arange(n - 1, -1, -1, dtype=float)
    w = decay**ages
    order = np.argsort(s)
    s_sorted = s[order]
    w_sorted = w[order]
    cdf = np.cumsum(w_sorted) / float(np.sum(w_sorted))
    target = 1.0 - alpha
    idx = int(np.searchsorted(cdf, target, side="left"))
    return float(s_sorted[min(idx, n - 1)])


def adaptive_conformal_sequence(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    cal_residuals: np.ndarray,
    *,
    alpha: float = 0.10,
    gamma: float = 0.05,
    decay: float = 1.0,
) -> dict:
    """Adaptive Conformal Inference (Gibbs & Candes 2021) using strictly causal history."""
    y = np.asarray(y_true, dtype=float)
    yhat = np.asarray(y_pred, dtype=float)
    history = list(np.abs(np.asarray(cal_residuals, dtype=float)))
    if len(y) == 0 or len(y) != len(yhat) or len(history) < 10:
        raise ValueError("Invalid ACI inputs")
    alpha_t = alpha
    lows, highs, alphas, covered = [], [], [], []
    for yt, yp in zip(y, yhat):
        q = (
            _finite_sample_quantile(np.array(history), alpha_t)
            if decay >= 1.0
            else weighted_conformal_quantile(
                np.array(history), alpha=alpha_t, decay=decay
            )
        )
        lo, hi = yp - q, yp + q
        hit = bool(lo <= yt <= hi)
        lows.append(float(lo))
        highs.append(float(hi))
        alphas.append(float(alpha_t))
        covered.append(hit)
        err = 0.0 if hit else 1.0
        alpha_t = float(np.clip(alpha_t + gamma * (alpha - err), 0.005, 0.995))
        history.append(abs(float(yt - yp)))
    cov = float(np.mean(covered))
    return dict(
        method="adaptive_conformal_inference",
        target_alpha=alpha,
        gamma=gamma,
        decay=decay,
        empirical_coverage=cov,
        coverage_ci=wilson_interval(sum(covered), len(covered)),
        mean_width=float(np.mean(np.array(highs) - np.array(lows))),
        final_alpha=alpha_t,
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
) -> dict:
    """Audit empirical coverage, Winkler score, Wilson CI, and recent shift drop."""
    y = np.asarray(y_true, dtype=float)
    lo = np.asarray(lower, dtype=float)
    hi = np.asarray(upper, dtype=float)
    if len(y) == 0 or not (len(y) == len(lo) == len(hi)):
        raise ValueError("Aligned non-empty arrays required")
    hits = (y >= lo) & (y <= hi)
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
        nominal_coverage=1.0 - alpha,
        empirical_coverage=cov,
        recent_coverage=recent_cov,
        shift_detected=bool(shift_detected),
        mean_width=float(np.mean(widths)),
        mean_winkler_score=float(np.mean(winkler)),
        coverage_ci=wilson_interval(int(hits.sum()), len(y)),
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
    """Selective prediction risk-coverage curve and AURC across confidence thresholds."""
    y = np.asarray(y_up, dtype=int)
    p = np.clip(np.asarray(prob_up, dtype=float), 0.0, 1.0)
    if len(y) == 0 or len(y) != len(p):
        raise ValueError("Aligned non-empty arrays required")
    conf = np.maximum(p, 1.0 - p)
    pred = (p >= 0.5).astype(int)
    correct = (pred == y).astype(float)
    points = []
    for t in thresholds:
        mask = conf >= t
        cnt = int(mask.sum())
        cov = cnt / len(y)
        if cnt == 0:
            points.append(
                dict(
                    threshold=t, coverage=0.0, n=0, accuracy=None, risk=None, brier=None
                )
            )
            continue
        acc = float(np.mean(correct[mask]))
        brier = float(np.mean((p[mask] - y[mask]) ** 2))
        points.append(
            dict(
                threshold=t,
                coverage=cov,
                n=cnt,
                accuracy=acc,
                risk=1.0 - acc,
                brier=brier,
                accuracy_ci=wilson_interval(int(correct[mask].sum()), cnt),
            )
        )
    valid = sorted(
        [(pt["coverage"], pt["risk"]) for pt in points if pt["risk"] is not None],
        key=lambda pair: pair[0],
    )
    aurc = None
    if len(valid) >= 2:
        xs = np.array([v[0] for v in valid])
        ys = np.array([v[1] for v in valid])
        span = float(xs[-1] - xs[0])
        aurc = float(np.trapezoid(ys, xs) / span) if span > 0 else float(ys[0])
    return dict(total_n=len(y), points=points, aurc=aurc)
