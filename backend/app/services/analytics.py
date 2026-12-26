"""Extended quantitative analytics, risk statistics, and seeded scenario engine.

All calculations are deterministic, handle zero denominators and insufficient
history cleanly, and never modify existing technical.py feature definitions.
"""

from __future__ import annotations

from math import isfinite, log, sqrt
from statistics import fmean, pstdev, stdev

import numpy as np

TRADING_DAYS_PER_YEAR = 252
DEFAULT_RISK_FREE_ANNUAL = 0.06
DEFAULT_SEED = 421
MIN_ARRIVAL_HISTORY = 30


def _closes(bars) -> list[float]:
    vals = [float(b.close) for b in bars]
    if any(not isfinite(v) or v <= 0 for v in vals):
        raise ValueError("Invalid close prices")
    return vals


def arithmetic_returns(closes: list[float]) -> list[float]:
    return [b / a - 1.0 for a, b in zip(closes, closes[1:]) if a > 0]


def log_returns(closes: list[float]) -> list[float]:
    return [log(b / a) for a, b in zip(closes, closes[1:]) if a > 0 and b > 0]


def wma(values: list[float], period: int = 20) -> float | None:
    if period < 1 or len(values) < period:
        return None
    window = values[-period:]
    weights = range(1, period + 1)
    denom = period * (period + 1) / 2
    return sum(w * v for w, v in zip(weights, window)) / denom


def roc(closes: list[float], period: int = 10) -> float | None:
    """Rate of Change as a decimal return (multiply by 100 for percent)."""
    if period < 1 or len(closes) <= period or closes[-1 - period] <= 0:
        return None
    return closes[-1] / closes[-1 - period] - 1.0


def stochastic(bars, k_period: int = 14, d_period: int = 3) -> dict | None:
    if k_period < 1 or d_period < 1 or len(bars) < k_period + d_period - 1:
        return None
    ks: list[float] = []
    for i in range(k_period - 1, len(bars)):
        win = bars[i + 1 - k_period : i + 1]
        hi = max(b.high for b in win)
        lo = min(b.low for b in win)
        span = hi - lo
        ks.append(50.0 if span == 0 else 100.0 * (bars[i].close - lo) / span)
    return dict(k=ks[-1], d=fmean(ks[-d_period:]))


def adx(bars, period: int = 14) -> dict | None:
    """Wilder's ADX with +DI and -DI directional indicators."""
    if period < 2 or len(bars) < 2 * period + 1:
        return None
    trs, plus_dm, minus_dm = [], [], []
    for prev, curr in zip(bars, bars[1:]):
        up_move = curr.high - prev.high
        down_move = prev.low - curr.low
        trs.append(
            max(
                curr.high - curr.low,
                abs(curr.high - prev.close),
                abs(curr.low - prev.close),
            )
        )
        plus_dm.append(up_move if up_move > down_move and up_move > 0 else 0.0)
        minus_dm.append(down_move if down_move > up_move and down_move > 0 else 0.0)

    def wilder_series(seq):
        smooth_val = sum(seq[:period])
        out = [smooth_val]
        for v in seq[period:]:
            smooth_val = smooth_val - smooth_val / period + v
            out.append(smooth_val)
        return out

    s_tr = wilder_series(trs)
    s_p = wilder_series(plus_dm)
    s_m = wilder_series(minus_dm)
    dxs = []
    plus_di = minus_di = 0.0
    for tr_v, p_v, m_v in zip(s_tr, s_p, s_m):
        if tr_v <= 0:
            plus_di = minus_di = 0.0
            dxs.append(0.0)
            continue
        plus_di = 100.0 * p_v / tr_v
        minus_di = 100.0 * m_v / tr_v
        denom = plus_di + minus_di
        dxs.append(0.0 if denom == 0 else 100.0 * abs(plus_di - minus_di) / denom)
    if len(dxs) < period:
        return None
    adx_val = fmean(dxs[:period])
    for dx in dxs[period:]:
        adx_val = (adx_val * (period - 1) + dx) / period
    return dict(adx=adx_val, plus_di=plus_di, minus_di=minus_di)


def obv(bars) -> float | None:
    if len(bars) < 2:
        return None
    total = 0.0
    for prev, curr in zip(bars, bars[1:]):
        if curr.close > prev.close:
            total += curr.volume
        elif curr.close < prev.close:
            total -= curr.volume
    return total


def volume_sma(bars, period: int = 20) -> float | None:
    if period < 1 or len(bars) < period:
        return None
    return fmean(float(b.volume) for b in bars[-period:])


def breakout_detection(bars, lookback: int = 20) -> dict | None:
    """Compare latest bar against prior lookback window (strictly no look-ahead)."""
    if lookback < 2 or len(bars) < lookback + 1:
        return None
    prior = bars[-(lookback + 1) : -1]
    last = bars[-1]
    channel_high = max(b.high for b in prior)
    channel_low = min(b.low for b in prior)
    avg_vol = fmean(float(b.volume) for b in prior)
    vol_confirmed = avg_vol > 0 and last.volume >= 1.5 * avg_vol
    if last.close > channel_high:
        state = "breakout"
    elif last.close < channel_low:
        state = "breakdown"
    else:
        state = "inside_range"
    return dict(
        state=state,
        lookback=lookback,
        channel_high=channel_high,
        channel_low=channel_low,
        volume_confirmed=vol_confirmed,
    )


def downside_deviation(returns: list[float], mar_daily: float = 0.0) -> float | None:
    if len(returns) < 2:
        return None
    downside = [min(0.0, r - mar_daily) for r in returns]
    return sqrt(sum(d * d for d in downside) / len(downside))


def risk_ratios(
    returns: list[float],
    *,
    risk_free_annual: float = DEFAULT_RISK_FREE_ANNUAL,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> dict:
    """Compute annualized return, volatility, Sharpe, and Sortino ratios."""
    if len(returns) < 2 or trading_days < 1:
        return dict(
            annualized_return=None,
            annualized_volatility=None,
            downside_deviation_annual=None,
            sharpe=None,
            sortino=None,
            assumptions=dict(
                risk_free_annual=risk_free_annual,
                trading_days_per_year=trading_days,
            ),
        )
    mean_d = fmean(returns)
    vol_d = stdev(returns)
    rf_daily = (1.0 + risk_free_annual) ** (1.0 / trading_days) - 1.0
    excess_d = mean_d - rf_daily
    dd_d = downside_deviation(returns, rf_daily)
    ann_ret = mean_d * trading_days
    ann_vol = vol_d * sqrt(trading_days)
    dd_ann = dd_d * sqrt(trading_days) if dd_d is not None else None
    sharpe = (excess_d / vol_d) * sqrt(trading_days) if vol_d > 0 else None
    sortino = (
        (excess_d / dd_d) * sqrt(trading_days)
        if dd_d is not None and dd_d > 0
        else None
    )
    return dict(
        annualized_return=ann_ret,
        annualized_volatility=ann_vol,
        downside_deviation_annual=dd_ann,
        sharpe=sharpe,
        sortino=sortino,
        assumptions=dict(
            risk_free_annual=risk_free_annual,
            trading_days_per_year=trading_days,
        ),
    )


def var_and_es(returns: list[float], confidence: float = 0.95) -> dict | None:
    """Historical Value at Risk and Expected Shortfall expressed as positive loss fractions."""
    if len(returns) < 5 or not 0.5 < confidence < 1.0:
        return None
    arr = np.asarray(returns, dtype=float)
    if arr.ndim != 1 or not np.isfinite(arr).all():
        return None
    losses = -arr
    v = float(np.quantile(losses, confidence, method="inverted_cdf"))
    # Integrate exactly the upper 1-c probability mass, including fractional ties.
    es = v + float(np.maximum(losses - v, 0).mean()) / (1 - confidence)
    return dict(
        confidence=confidence,
        convention="positive_loss_fraction",
        tail_return_quantile=-v,
        signed_var=v,
        signed_expected_shortfall=es,
        var=max(0.0, v),
        expected_shortfall=max(0.0, es),
        samples=len(arr),
    )


def benchmark_stats(
    asset_returns: list[float], benchmark_returns: list[float]
) -> dict | None:
    """Sample covariance, Pearson correlation, beta, and relative excess return."""
    if len(asset_returns) != len(benchmark_returns) or len(asset_returns) < 5:
        return None
    a = np.asarray(asset_returns, dtype=float)
    b = np.asarray(benchmark_returns, dtype=float)
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        return None
    cov_mat = np.cov(a, b, ddof=1)
    cov = float(cov_mat[0, 1])
    var_b = float(cov_mat[1, 1])
    std_a = float(np.std(a, ddof=1))
    std_b = float(np.std(b, ddof=1))
    corr = cov / (std_a * std_b) if std_a > 0 and std_b > 0 else None
    beta = cov / var_b if var_b > 0 else None
    cum_a = float(np.prod(1.0 + a) - 1.0)
    cum_b = float(np.prod(1.0 + b) - 1.0)
    return dict(
        samples=len(a),
        covariance=cov,
        correlation=corr,
        beta=beta,
        relative_strength=cum_a - cum_b,
    )


def monte_carlo_scenarios(
    last_close: float,
    log_rets: list[float],
    horizon_days: int = 20,
    *,
    paths: int = 500,
    seed: int = DEFAULT_SEED,
) -> dict:
    """Seeded GBM scenario distribution derived strictly from observed log returns."""
    if (
        last_close <= 0
        or len(log_rets) < MIN_ARRIVAL_HISTORY
        or not 1 <= horizon_days <= 252
        or not 100 <= paths <= 5000
    ):
        return dict(
            abstained=True,
            evidence="INSUFFICIENT_EVIDENCE",
            reason="insufficient_history",
        )
    mu = float(np.mean(log_rets))
    sigma = float(np.std(log_rets, ddof=1))
    rng = np.random.default_rng(seed)
    shocks = rng.normal(mu, sigma, size=(paths, horizon_days))
    terminal = last_close * np.exp(np.sum(shocks, axis=1))
    pct_moves = terminal / last_close - 1.0
    p05, p25, p50, p75, p95 = np.quantile(terminal, [0.05, 0.25, 0.50, 0.75, 0.95])
    return dict(
        abstained=False,
        evidence="SCENARIO_ONLY",
        seed=seed,
        paths=paths,
        horizon_days=horizon_days,
        reference_price=round(last_close, 4),
        p05_price=float(p05),
        p25_price=float(p25),
        p50_price=float(p50),
        p75_price=float(p75),
        p95_price=float(p95),
        expected_return_mean=float(np.mean(pct_moves)),
        prob_positive=float(np.mean(pct_moves > 0)),
        disclaimer="Hypothetical seeded simulation only. Not a forecast or guarantee.",
    )


def target_arrival_analysis(
    bars,
    target_price: float,
    horizon_days: int = 20,
    *,
    paths: int = 1000,
    seed: int = DEFAULT_SEED,
) -> dict:
    """Empirical historical + seeded Monte Carlo first-passage probability analysis."""
    if not isfinite(target_price) or target_price <= 0 or not 1 <= horizon_days <= 252:
        raise ValueError("Invalid target price or horizon")
    closes = _closes(bars)
    last = closes[-1]
    lrets = log_returns(closes)
    if len(lrets) < MIN_ARRIVAL_HISTORY:
        return dict(
            abstained=True,
            evidence="INSUFFICIENT_EVIDENCE",
            reason="insufficient_history",
            target_price=target_price,
            reference_price=last,
            horizon_days=horizon_days,
        )
    if target_price == last:
        return dict(
            abstained=False,
            evidence="SCENARIO_ONLY",
            seed=seed,
            direction="at_target",
            already_reached=True,
            reference_price=last,
            target_price=target_price,
            required_return=0.0,
            horizon_days=horizon_days,
            empirical_windows=max(0, len(closes) - horizon_days),
            empirical_hit_probability=1.0,
            mc_paths=paths,
            mc_hit_probability=1.0,
            mc_miss_probability=0.0,
            mc_time_to_hit=dict(p25_days=0.0, median_days=0.0, p75_days=0.0),
            disclaimer="Target equals current reference price (boundary condition: reached at t=0).",
        )
    direction = "up" if target_price > last else "down"
    ratio = target_price / last
    # Empirical first-passage over trailing observed windows of length horizon_days
    emp_hits = []
    if len(closes) > horizon_days:
        for i in range(len(closes) - horizon_days):
            start = closes[i]
            threshold = start * ratio
            window = closes[i + 1 : i + 1 + horizon_days]
            hit_day = next(
                (
                    d
                    for d, px in enumerate(window, start=1)
                    if (px >= threshold if direction == "up" else px <= threshold)
                ),
                None,
            )
            emp_hits.append(hit_day)
    emp_touched = [d for d in emp_hits if d is not None]
    emp_prob = len(emp_touched) / len(emp_hits) if emp_hits else None

    # Seeded Monte Carlo first-passage
    mu = float(np.mean(lrets))
    sigma = float(np.std(lrets, ddof=1))
    rng = np.random.default_rng(seed)
    shocks = rng.normal(mu, sigma, size=(paths, horizon_days))
    sim_paths = last * np.exp(np.cumsum(shocks, axis=1))
    mask = sim_paths >= target_price if direction == "up" else sim_paths <= target_price
    reached = mask.any(axis=1)
    first_days = np.argmax(mask, axis=1)[reached] + 1
    mc_prob = float(np.mean(reached))
    q_days = (
        dict(
            p25_days=float(np.quantile(first_days, 0.25)),
            median_days=float(np.quantile(first_days, 0.50)),
            p75_days=float(np.quantile(first_days, 0.75)),
        )
        if len(first_days)
        else None
    )
    return dict(
        abstained=False,
        evidence="SCENARIO_ONLY",
        seed=seed,
        direction=direction,
        reference_price=last,
        target_price=target_price,
        required_return=ratio - 1.0,
        horizon_days=horizon_days,
        empirical_windows=len(emp_hits),
        empirical_hit_probability=emp_prob,
        mc_paths=paths,
        mc_hit_probability=mc_prob,
        mc_miss_probability=1.0 - mc_prob,
        mc_time_to_hit=q_days,
        disclaimer="Historical first-passage and seeded scenario estimates only. Not guaranteed targets.",
    )


def compute_quant_suite(
    bars, *, benchmark_bars=None, risk_free_annual: float = DEFAULT_RISK_FREE_ANNUAL
) -> dict:
    """Compute the full Phase 3 quantitative research summary for validated daily bars."""
    closes = _closes(bars)
    arith = arithmetic_returns(closes)
    logs = log_returns(closes)
    # Use arithmetic returns with arithmetic daily risk-free rate for Sharpe/Sortino consistency.
    ratios = risk_ratios(arith, risk_free_annual=risk_free_annual)
    rolling_std_20 = pstdev(logs[-20:]) if len(logs) >= 20 else None
    ann_log_vol = stdev(logs) * sqrt(TRADING_DAYS_PER_YEAR) if len(logs) >= 2 else None
    bench = None
    if benchmark_bars is not None and len(benchmark_bars) == len(bars):
        bench = benchmark_stats(arith, arithmetic_returns(_closes(benchmark_bars)))
    return dict(
        sample_size=len(bars),
        reference_price=closes[-1],
        trend=dict(
            wma20=wma(closes, 20),
            adx14=adx(bars, 14),
        ),
        momentum=dict(
            roc10=roc(closes, 10),
            stochastic14=stochastic(bars, 14, 3),
        ),
        volatility=dict(
            rolling_log_std20=rolling_std_20,
            annualized_log_volatility=ann_log_vol,
            annualized_volatility=ratios["annualized_volatility"],
            downside_deviation_annual=ratios["downside_deviation_annual"],
        ),
        volume=dict(
            volume_sma20=volume_sma(bars, 20),
            obv=obv(bars),
        ),
        structure=dict(
            breakout20=breakout_detection(bars, 20),
            range_high=max(b.high for b in bars),
            range_low=min(b.low for b in bars),
        ),
        statistics=dict(
            annualized_return=ratios["annualized_return"],
            sharpe=ratios["sharpe"],
            sortino=ratios["sortino"],
            var95=var_and_es(arith, 0.95),
            var99=var_and_es(arith, 0.99),
            benchmark=bench,
            assumptions=ratios["assumptions"],
        ),
        monte_carlo20=monte_carlo_scenarios(closes[-1], logs, 20),
    )
