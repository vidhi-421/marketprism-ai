"""Cross-sectional learning safeguards, wavelet features, and linear ML baselines.

Prevents cross-sectional date leakage, overlapping-label leakage, and falsely
treating correlated same-day stocks as independent statistical evidence.
Existing single-stock gates in quant.py remain completely untouched.
"""

from __future__ import annotations

from datetime import date
from math import sqrt

import numpy as np

DEFAULT_SEED = 421


def date_grouped_purged_splits(
    dates: list[date],
    horizon: int,
    *,
    embargo: int = 0,
    fractions: tuple[float, float, float, float] = (0.50, 0.15, 0.15, 0.20),
) -> dict[str, np.ndarray]:
    """Chronological splits grouped by trading date with horizon-session purging."""
    if (
        type(horizon) is not int
        or horizon < 1
        or type(embargo) is not int
        or embargo < 0
        or len(fractions) != 4
        or min(fractions) <= 0
        or not np.isclose(sum(fractions), 1.0)
    ):
        raise ValueError("Invalid horizon or split fractions")
    unique_dates = sorted(set(dates))
    n_d = len(unique_dates)
    if n_d < 4 * (horizon + 2):
        raise ValueError("Insufficient distinct trading dates for purged splits")
    c1 = int(fractions[0] * n_d)
    c2 = int((fractions[0] + fractions[1]) * n_d)
    c3 = int((fractions[0] + fractions[1] + fractions[2]) * n_d)
    gap = horizon + embargo
    ranges = {
        "train": unique_dates[: max(0, c1 - gap)],
        "cal": unique_dates[c1 : max(c1, c2 - gap)],
        "validation": unique_dates[c2 : max(c2, c3 - gap)],
        "test": unique_dates[c3:],
    }
    if any(len(v) == 0 for v in ranges.values()):
        raise ValueError("Insufficient dates after purging")
    date_sets = {k: set(v) for k, v in ranges.items()}
    return {
        name: np.array([i for i, d in enumerate(dates) if d in dset], dtype=int)
        for name, dset in date_sets.items()
    }


def effective_independent_dates(dates: list[date], horizon: int) -> int:
    """Count non-overlapping origin dates (correlated stocks on same day count once)."""
    if horizon < 1:
        raise ValueError("Horizon must be positive")
    unique_sorted = sorted(set(dates))
    return len(unique_sorted[::horizon])


def survivorship_audit(listings: list[dict]) -> dict:
    """Flag survivorship bias risk from missing delisted/suspended historical members."""
    total = len(listings)
    active = sum(
        1 for r in listings if str(r.get("status", "ACTIVE")).upper() == "ACTIVE"
    )
    inactive = total - active
    return dict(
        total_securities=total,
        active_count=active,
        delisted_or_suspended_count=inactive,
        survivorship_bias_warning=inactive == 0 and total > 0,
        note=(
            "Universe contains only active listings; historical cross-sectional "
            "results are subject to survivorship bias."
            if inactive == 0 and total > 0
            else "Includes historical inactive/delisted securities; still verify point-in-time index membership."
        ),
    )


def haar_wavelet_features(
    values: list[float] | np.ndarray,
    *,
    window: int | None = None,
) -> dict:
    """Causal 2-level orthogonal Haar DWT energy features (zero extra dependencies).

    Pass a fixed power-of-2 `window` (e.g., 16, 32, 64) for scale-consistent rolling use.
    """
    x = np.asarray(values, dtype=float)
    if window is not None:
        if window < 8 or (window & (window - 1)) != 0:
            raise ValueError("window must be a power of 2 >= 8")
        if len(x) < window or not np.isfinite(x[-window:]).all():
            return dict(abstained=True, reason="insufficient_history")
        seg = x[-window:]
        m = window
    else:
        if len(x) < 8 or not np.isfinite(x).all():
            return dict(abstained=True, reason="insufficient_history")
        # Use trailing power-of-two length (no padding distortion or look-ahead)
        m = 1 << (len(x).bit_length() - 1)
        seg = x[-m:]
    inv_sqrt2 = 1.0 / sqrt(2.0)
    a1 = (seg[0::2] + seg[1::2]) * inv_sqrt2
    d1 = (seg[0::2] - seg[1::2]) * inv_sqrt2
    a2 = (a1[0::2] + a1[1::2]) * inv_sqrt2
    d2 = (a1[0::2] - a1[1::2]) * inv_sqrt2
    total_energy = float(np.sum(seg * seg))
    e_a2 = float(np.sum(a2 * a2))
    e_d1 = float(np.sum(d1 * d1))
    e_d2 = float(np.sum(d2 * d2))
    return dict(
        abstained=False,
        window_length=m,
        total_energy=total_energy,
        energy_approx_l2=e_a2,
        energy_detail_l1=e_d1,
        energy_detail_l2=e_d2,
        high_freq_ratio=(e_d1 / total_energy) if total_energy > 0 else 0.0,
    )


def svm_and_sgd_baselines(
    x_train: np.ndarray,
    y_train_up: np.ndarray,
    x_cal: np.ndarray,
    y_cal_up: np.ndarray,
    x_eval: np.ndarray,
) -> dict[str, np.ndarray]:
    """Fast calibrated LinearSVC and SGD(log_loss) baselines fitted strictly on train/cal."""
    from sklearn.linear_model import LogisticRegression, SGDClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import LinearSVC

    sc = StandardScaler().fit(x_train)
    z_tr = sc.transform(x_train)
    z_ca = sc.transform(x_cal)
    z_ev = sc.transform(x_eval)

    # LinearSVC decision function calibrated via Platt sigmoid on purged calibration split
    svc = LinearSVC(C=0.5, max_iter=2000, random_state=DEFAULT_SEED)
    svc.fit(z_tr, y_train_up)
    ca_raw = svc.decision_function(z_ca).reshape(-1, 1)
    ev_raw = svc.decision_function(z_ev).reshape(-1, 1)
    cal = LogisticRegression(random_state=DEFAULT_SEED).fit(ca_raw, y_cal_up)
    p_svm = cal.predict_proba(ev_raw)[:, 1]

    sgd = SGDClassifier(
        loss="log_loss",
        penalty="l2",
        alpha=1e-3,
        max_iter=1000,
        random_state=DEFAULT_SEED,
    )
    sgd.fit(z_tr, y_train_up)
    p_sgd = sgd.predict_proba(z_ev)[:, 1]
    return {"linear_svm": p_svm, "sgd_log": p_sgd}
