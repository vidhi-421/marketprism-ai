"""Experimental quantitative & ML research candidates (never auto-promoted).

Uses only existing NumPy, SciPy, and scikit-learn dependencies.
Zero modifications to quant.py promotion, calibration, or abstention gates.
"""

from __future__ import annotations

from math import isfinite, sqrt
from statistics import fmean

import numpy as np
from scipy.optimize import minimize

DEFAULT_SEED = 421


def cci(bars, period: int = 20) -> float | None:
    """Commodity Channel Index using typical price (H+L+C)/3 and 0.015 Lambert factor."""
    if period < 2 or len(bars) < period:
        return None
    tps = [(b.high + b.low + b.close) / 3.0 for b in bars[-period:]]
    mean_tp = fmean(tps)
    mad = fmean(abs(tp - mean_tp) for tp in tps)
    if mad <= 0:
        return 0.0
    return (tps[-1] - mean_tp) / (0.015 * mad)


def wilson_interval(correct: int, n: int, *, z: float = 1.959964) -> dict | None:
    """Wilson score interval for binomial proportions (accuracy or coverage uncertainty)."""
    if n <= 0 or correct < 0 or correct > n:
        return None
    p = correct / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    margin = (z / denom) * sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)
    return dict(
        point=p,
        lower=max(0.0, center - margin),
        upper=min(1.0, center + margin),
        n=n,
        z=z,
    )


def arima_forecast(
    series: list[float] | np.ndarray,
    *,
    p: int = 1,
    d: int = 0,
    q: int = 1,
    steps: int = 1,
) -> dict:
    """Experimental ARIMA(p,d,q) forecast via CSS MLE (stationarity/invertibility bounded)."""
    y = np.asarray(series, dtype=float)
    if (
        p < 0
        or d < 0
        or q < 0
        or p + q == 0
        or d > 2
        or steps < 1
        or not np.isfinite(y).all()
    ):
        raise ValueError("Invalid ARIMA specification or input")
    work = y.copy()
    anchors: list[float] = []
    for _ in range(d):
        if len(work) < 2:
            return dict(
                experimental=True, abstained=True, reason="insufficient_history"
            )
        anchors.append(float(work[-1]))
        work = np.diff(work)
    if len(work) < max(30, 5 * (p + q + 1)):
        return dict(experimental=True, abstained=True, reason="insufficient_history")
    if float(np.std(work)) <= 1e-12:
        last_val = float(y[-1])
        return dict(
            experimental=True,
            abstained=False,
            model=f"ARIMA({p},{d},{q})",
            forecasts=[last_val if d > 0 else float(work[-1])] * steps,
            residual_std=0.0,
            parameters=dict(c=float(work[-1]), ar=[0.0] * p, ma=[0.0] * q),
        )

    mu = float(np.mean(work))
    centered = work - mu
    k = max(p, q)

    def css_residuals(params: np.ndarray) -> np.ndarray:
        ar = params[:p]
        ma = params[p : p + q]
        eps = np.zeros(len(centered))
        for t in range(k, len(centered)):
            ar_term = float(np.dot(ar, centered[t - p : t][::-1])) if p else 0.0
            ma_term = float(np.dot(ma, eps[t - q : t][::-1])) if q else 0.0
            eps[t] = centered[t] - ar_term - ma_term
        return eps

    def objective(params: np.ndarray) -> float:
        ar = params[:p]
        ma = params[p : p + q]
        if (p and np.sum(np.abs(ar)) >= 0.99) or (q and np.sum(np.abs(ma)) >= 0.99):
            return 1e12
        eps = css_residuals(params)[k:]
        return float(np.mean(eps * eps))

    init = np.zeros(p + q)
    bounds = [(-0.98, 0.98)] * (p + q)
    res = minimize(objective, init, method="L-BFGS-B", bounds=bounds)
    params = res.x if res.success else init
    ar = params[:p]
    ma = params[p : p + q]
    eps = css_residuals(params)
    hist_c = list(centered)
    hist_e = list(eps)
    diff_fc: list[float] = []
    for _ in range(steps):
        ar_term = float(np.dot(ar, np.array(hist_c[-p:])[::-1])) if p else 0.0
        ma_term = float(np.dot(ma, np.array(hist_e[-q:])[::-1])) if q else 0.0
        pred_c = ar_term + ma_term
        hist_c.append(pred_c)
        hist_e.append(0.0)
        diff_fc.append(mu + pred_c)

    # Undifference sequentially
    forecasts = diff_fc
    for anchor in reversed(anchors):
        acc = anchor
        restored = []
        for val in forecasts:
            acc += val
            restored.append(acc)
        forecasts = restored

    return dict(
        experimental=True,
        abstained=False,
        model=f"ARIMA({p},{d},{q})",
        forecasts=[float(v) for v in forecasts],
        residual_std=float(np.std(eps[k:], ddof=1)),
        parameters=dict(
            mean=mu,
            ar=[float(v) for v in ar],
            ma=[float(v) for v in ma],
        ),
    )


def garch11_volatility(
    returns: list[float] | np.ndarray,
    *,
    steps: int = 1,
    trading_days: int = 252,
) -> dict:
    """Experimental GARCH(1,1) conditional volatility forecaster via Gaussian QMLE."""
    r = np.asarray(returns, dtype=float)
    if len(r) < 50 or steps < 1 or not np.isfinite(r).all():
        return dict(experimental=True, abstained=True, reason="insufficient_history")
    centered = r - float(np.mean(r))
    sample_var = float(np.var(centered, ddof=1))
    if sample_var <= 1e-16:
        return dict(experimental=True, abstained=True, reason="zero_variance")

    def neg_loglik(theta: np.ndarray) -> float:
        omega, alpha, beta = theta
        if omega <= 0 or alpha < 0 or beta < 0 or alpha + beta >= 0.999:
            return 1e12
        h = np.empty(len(centered))
        h[0] = sample_var
        for t in range(1, len(centered)):
            h[t] = omega + alpha * centered[t - 1] ** 2 + beta * h[t - 1]
            if h[t] <= 1e-16:
                return 1e12
        return 0.5 * float(np.sum(np.log(h) + (centered * centered) / h))

    init = np.array([sample_var * 0.05, 0.08, 0.87])
    bounds = [(1e-12, sample_var * 10.0), (1e-6, 0.95), (1e-6, 0.99)]
    res = minimize(neg_loglik, init, method="L-BFGS-B", bounds=bounds)
    omega, alpha, beta = res.x if res.success else init
    if alpha + beta >= 0.999:
        scale = 0.995 / (alpha + beta)
        alpha *= scale
        beta *= scale
    h = np.empty(len(centered))
    h[0] = sample_var
    for t in range(1, len(centered)):
        h[t] = omega + alpha * centered[t - 1] ** 2 + beta * h[t - 1]
    h_next = omega + alpha * centered[-1] ** 2 + beta * h[-1]
    fc_vars = [float(h_next)]
    for _ in range(1, steps):
        fc_vars.append(float(omega + (alpha + beta) * fc_vars[-1]))
    daily_vols = [sqrt(v) for v in fc_vars]
    return dict(
        experimental=True,
        abstained=False,
        model="GARCH(1,1)",
        omega=float(omega),
        alpha=float(alpha),
        beta=float(beta),
        persistence=float(alpha + beta),
        forecast_daily_vol=daily_vols,
        forecast_annual_vol=[v * sqrt(trading_days) for v in daily_vols],
    )


def beta_calibration_fit(probs: np.ndarray, y_true: np.ndarray) -> dict:
    """Fit non-decreasing Beta calibration (Kull et al. 2017): a*log(p)-b*log(1-p)+c."""
    p = np.clip(np.asarray(probs, dtype=float), 1e-6, 1.0 - 1e-6)
    y = np.asarray(y_true, dtype=float)
    if len(p) < 20 or len(p) != len(y):
        raise ValueError("Need at least 20 calibration samples")
    lp = np.log(p)
    l1p = np.log(1.0 - p)

    def nll(theta: np.ndarray) -> float:
        a, b, c = theta
        logits = np.clip(a * lp - b * l1p + c, -30.0, 30.0)
        q = 1.0 / (1.0 + np.exp(-logits))
        q = np.clip(q, 1e-9, 1.0 - 1e-9)
        return -float(np.mean(y * np.log(q) + (1.0 - y) * np.log(1.0 - q)))

    res = minimize(
        nll,
        np.array([1.0, 1.0, 0.0]),
        method="L-BFGS-B",
        bounds=[(0.0, 10.0), (0.0, 10.0), (-10.0, 10.0)],
    )
    a, b, c = res.x
    return dict(a=float(a), b=float(b), c=float(c))


def beta_calibration_predict(model: dict, probs: np.ndarray) -> np.ndarray:
    p = np.clip(np.asarray(probs, dtype=float), 1e-6, 1.0 - 1e-6)
    logits = np.clip(
        model["a"] * np.log(p) - model["b"] * np.log(1.0 - p) + model["c"],
        -30.0,
        30.0,
    )
    return 1.0 / (1.0 + np.exp(-logits))


def moving_block_bootstrap_interval(
    residuals: np.ndarray,
    *,
    alpha: float = 0.10,
    block_size: int = 5,
    n_boot: int = 500,
    seed: int = DEFAULT_SEED,
) -> dict:
    """Dependence-aware Moving Block Bootstrap prediction interval for residuals."""
    r = np.asarray(residuals, dtype=float)
    if len(r) < 20 or not 0 < alpha < 1 or block_size < 1:
        raise ValueError("Invalid residuals or bootstrap parameters")
    b = min(block_size, len(r))
    n_starts = len(r) - b + 1
    rng = np.random.default_rng(seed)
    n_blocks = (len(r) + b - 1) // b
    lows = []
    highs = []
    for _ in range(n_boot):
        starts = rng.integers(0, n_starts, size=n_blocks)
        sample = np.concatenate([r[s : s + b] for s in starts])[: len(r)]
        lo, hi = np.quantile(sample, [alpha / 2.0, 1.0 - alpha / 2.0])
        lows.append(lo)
        highs.append(hi)
    return dict(
        method="moving_block_bootstrap",
        alpha=alpha,
        nominal_coverage=1.0 - alpha,
        block_size=b,
        n_boot=n_boot,
        seed=seed,
        lower=float(np.mean(lows)),
        upper=float(np.mean(highs)),
    )


def quantile_regression_bands(
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_eval: np.ndarray,
    *,
    quantiles: tuple[float, ...] = (0.05, 0.50, 0.95),
) -> np.ndarray:
    """Regularized conditional quantile prediction intervals (non-crossing sorted)."""
    from sklearn.linear_model import QuantileRegressor
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler().fit(x_train)
    z_tr = scaler.transform(x_train)
    z_ev = scaler.transform(x_eval)
    cols = []
    for q in quantiles:
        qr = QuantileRegressor(quantile=q, alpha=0.05, solver="highs")
        qr.fit(z_tr, y_train)
        cols.append(qr.predict(z_ev))
    return np.sort(np.column_stack(cols), axis=1)


def select_regularized_features(
    x_train: np.ndarray,
    y_train: np.ndarray,
    names: list[str],
    *,
    max_features: int = 12,
    min_std: float = 1e-8,
) -> list[str]:
    """Training-only variance + L1-logistic feature screening (zero leakage)."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    stds = np.std(x_train, axis=0)
    keep = [i for i, s in enumerate(stds) if isfinite(s) and s > min_std]
    if not keep:
        return []
    scaler = StandardScaler().fit(x_train[:, keep])
    z = scaler.transform(x_train[:, keep])
    up = (y_train > 0).astype(int)
    clf = LogisticRegression(
        penalty="l1", solver="liblinear", C=0.5, max_iter=500, random_state=DEFAULT_SEED
    )
    clf.fit(z, up)
    weights = np.abs(clf.coef_[0])
    ranked = sorted(zip(keep, weights), key=lambda pair: -pair[1])
    chosen = [names[i] for i, w in ranked[:max_features] if w > 0]
    return chosen or [names[i] for i, _ in ranked[: min(max_features, len(ranked))]]


def detect_market_regime(
    closes: list[float] | np.ndarray,
    *,
    vol_threshold: float | None = None,
    trend_band: float = 0.015,
) -> dict:
    """Trend x Volatility regime label with zero unsupported correlation assumptions."""
    c = np.asarray(closes, dtype=float)
    if len(c) < 21 or np.any(c <= 0):
        return dict(regime="insufficient_history", trend=None, volatility=None)
    sma20 = float(np.mean(c[-20:]))
    spread = c[-1] / sma20 - 1.0
    trend = (
        "bull"
        if spread > trend_band
        else "bear"
        if spread < -trend_band
        else "sideways"
    )
    logs = np.diff(np.log(c[-21:]))
    vol = float(np.std(logs, ddof=1)) * sqrt(252.0)
    cutoff = vol_threshold if vol_threshold is not None else 0.22
    vol_state = "high_vol" if vol >= cutoff else "low_vol"
    return dict(
        regime=f"{trend}_{vol_state}",
        trend=trend,
        volatility_annual=vol,
        vol_threshold=cutoff,
        sma20_spread=float(spread),
    )


def purged_stacking_oof(
    x: np.ndarray,
    y_up: np.ndarray,
    horizon: int,
    *,
    n_splits: int = 3,
) -> dict:
    """Leakage-safe expanding purged out-of-fold stacking meta-learner (experimental)."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    n = len(y_up)
    block = n // (n_splits + 2)
    if block < 25:
        return dict(experimental=True, abstained=True, reason="insufficient_history")
    oof_rows = []
    oof_y = []
    for k in range(n_splits):
        val_start = (k + 2) * block
        val_end = min(n, val_start + block)
        train_end = val_start - horizon
        if train_end < 40 or val_end - val_start < 10:
            continue
        if len(np.unique(y_up[:train_end])) < 2:
            continue
        sc = StandardScaler().fit(x[:train_end])
        z_tr = sc.transform(x[:train_end])
        z_va = sc.transform(x[val_start:val_end])
        l2 = LogisticRegression(C=1.0, max_iter=500, random_state=DEFAULT_SEED).fit(
            z_tr, y_up[:train_end]
        )
        l1 = LogisticRegression(
            penalty="l1",
            solver="liblinear",
            C=0.5,
            max_iter=500,
            random_state=DEFAULT_SEED,
        ).fit(z_tr, y_up[:train_end])
        p1 = l2.predict_proba(z_va)[:, 1]
        p2 = l1.predict_proba(z_va)[:, 1]
        oof_rows.append(np.column_stack([p1, p2]))
        oof_y.append(y_up[val_start:val_end])
    if not oof_rows:
        return dict(experimental=True, abstained=True, reason="sparse_folds")
    meta_x = np.vstack(oof_rows)
    meta_y = np.concatenate(oof_y)
    if len(np.unique(meta_y)) < 2:
        return dict(experimental=True, abstained=True, reason="single_class_oof")
    meta = LogisticRegression(C=0.5, random_state=DEFAULT_SEED).fit(meta_x, meta_y)
    return dict(
        experimental=True,
        abstained=False,
        method="purged_expanding_stacking",
        oof_samples=len(meta_y),
        meta_weights=[float(v) for v in meta.coef_[0]],
        meta_intercept=float(meta.intercept_[0]),
    )


def champion_challenger(champion: dict, challenger: dict) -> dict:
    """Strict promotion decision: never weakens Brier, accuracy, or 80% coverage gates."""
    for split in ("validation", "holdout"):
        c_s = champion.get(split, {})
        n_s = challenger.get(split, {})
        if not c_s or not n_s:
            return dict(promote=False, reason=f"missing_{split}_metrics")
        if n_s["coverage"] < 0.80:
            return dict(promote=False, reason=f"poor_coverage_{split}")
        if n_s["brier"] >= c_s["brier"]:
            return dict(promote=False, reason=f"brier_not_improved_{split}")
        if n_s["accuracy"] < c_s["accuracy"]:
            return dict(promote=False, reason=f"accuracy_regressed_{split}")
    return dict(promote=True, reason="challenger_beats_champion_both_splits")


def holm_bonferroni(p_values: list[float], *, alpha: float = 0.05) -> dict:
    """Step-down Holm-Bonferroni FWER control (valid under arbitrary dependence)."""
    m = len(p_values)
    if m == 0 or not 0.0 < alpha < 1.0:
        raise ValueError("Provide non-empty p_values and alpha in (0, 1)")
    if any(not isfinite(p) or not 0.0 <= p <= 1.0 for p in p_values):
        raise ValueError("p-values must lie in [0, 1]")
    order = sorted(range(m), key=lambda i: p_values[i])
    rejected = [False] * m
    adjusted = [0.0] * m
    running_max = 0.0
    stopped = False
    for rank, idx in enumerate(order):
        mult = m - rank
        adj = min(1.0, p_values[idx] * mult)
        running_max = max(running_max, adj)
        adjusted[idx] = running_max
        if not stopped and p_values[idx] <= alpha / mult:
            rejected[idx] = True
        else:
            stopped = True
    return dict(
        method="holm_bonferroni",
        assumption="arbitrary_dependence_valid",
        alpha=alpha,
        m=m,
        rejected=rejected,
        adjusted_p_values=adjusted,
    )
