"""Fixed-window, end-of-day research. No provider, LLM or replay dependencies."""

from collections import Counter
from math import isfinite, log
from statistics import fmean, pstdev, stdev

from app.services.candlesticks import detect

WINDOW = 50
HORIZONS = (1, 5, 20)
MIN_OUTCOMES = 12
MIN_CONFIDENCE = 0.60


def smooth(values, period, alpha):
    value = fmean(values[:period])
    yield value
    for x in values[period:]:
        value += alpha * (x - value)
        yield value


def wilder(values):
    return list(smooth(values, 14, 1 / 14))[-1]


def features(rows) -> dict:
    close = [b.close for b in rows]
    changes = [b - a for a, b in zip(close, close[1:])]
    gain = wilder([max(0, c) for c in changes])
    loss = wilder([max(0, -c) for c in changes])
    atr = wilder(
        [max(b.high, a.close) - min(b.low, a.close) for a, b in zip(rows, rows[1:])]
    )
    fast = list(smooth(close, 12, 2 / 13))
    slow = list(smooth(close, 26, 2 / 27))
    macd = [a - b for a, b in zip(fast[-len(slow) :], slow)]
    signal = list(smooth(macd, 9, 2 / 10))[-1]
    recent = rows[-20:]
    volume = rows[-1].volume / fmean(b.volume for b in rows[-21:-1])
    vwap = sum((b.high + b.low + b.close) * b.volume for b in recent) / (
        3 * sum(b.volume for b in recent)
    )
    spread = fmean(close[-10:]) - fmean(close)
    trend = "sideways" if abs(spread) <= 0.5 * atr else "up" if spread > 0 else "down"
    floor = min(b.low for b in recent)
    ceiling = max(b.high for b in recent)
    width = min(0.5 * atr, (ceiling - floor) / 2)
    sma = fmean(close[-20:])
    sigma = pstdev(close[-20:])
    peak = close[0]
    drawdown = 0.0
    for value in close:
        peak = max(peak, value)
        drawdown = min(drawdown, value / peak - 1)
    returns = [log(b / a) for a, b in zip(close[-21:], close[-20:])]
    rolling = dict(
        sma20=sma,
        ema20=list(smooth(close, 20, 2 / 21))[-1],
        bollinger_upper=sma + 2 * sigma,
        bollinger_lower=sma - 2 * sigma,
        return_1=close[-1] / close[-2] - 1,
        return_5=close[-1] / close[-6] - 1,
        momentum20=close[-1] / close[-21] - 1,
        mean_log_return20=fmean(returns),
        volatility20=stdev(returns),
        maximum_drawdown50=drawdown,
    )
    metrics = dict(
        rsi14=100 * gain / (gain + loss) if gain + loss else None,
        macd=macd[-1],
        signal9=signal,
        atr14=atr,
        atr_percent=100 * atr / close[-1],
        vwap20_typical=vwap,
        volume_ratio=volume,
    )
    if any(v is not None and not isfinite(v) for v in metrics.values()):
        raise ValueError("Undefined feature")
    return dict(
        indicators=metrics,
        rolling=rolling,
        trend=trend,
        volume_confirmed=volume >= 1.5,
        support_zone=[floor, floor + width],
        resistance_zone=[ceiling - width, ceiling],
        patterns=detect(rows, volume),
    )


def candidate(rows, info, horizon):
    last = rows[-1].close
    m = info["indicators"]
    if m["atr14"] <= 0 or m["atr_percent"] >= 10 or m["rsi14"] is None:
        return None
    change = last - rows[-1 - horizon].close
    if abs(change) < 0.25 * m["atr14"]:
        return None
    direction = "up" if change > 0 else "down"
    sign = 1 if direction == "up" else -1
    evidence = sum(
        [
            info["trend"] == direction,
            sign * (last - m["vwap20_typical"]) > 0,
            sign * (m["rsi14"] - 50) > 5,
            sign * (m["macd"] - m["signal9"]) > 0,
        ]
    )
    return direction if evidence >= 3 else None


def walk_forward(rows, horizon, signals, blocked=None, *, dates=None):
    # At origin i, only labels through i are visible. Never score pending targets.
    trials: Counter[str] = Counter()
    hits: Counter[str] = Counter()
    issued = {}
    history = []
    reason = "insufficient_history"
    confidence = None
    count = 0
    evaluated = correct = 0
    for i in range(WINDOW - 1, len(rows)):
        past = i - horizon
        if past >= WINDOW - 1 and (previous := signals[past]):
            delta = rows[i].close - rows[past].close
            hit = delta > 0 if previous == "up" else delta < 0
            trials[previous] += 1
            hits[previous] += int(hit)
            if past in issued:
                evaluated += 1
                correct += int(hit)
                if dates is not None:
                    history.append(
                        dict(
                            origin=dates[past],
                            target=dates[i],
                            direction=previous,
                            correct=hit,
                            origin_close=rows[past].close,
                            observed_close=rows[i].close,
                        )
                    )
        signal = signals[i]
        count = trials[signal]
        confidence = (hits[signal] + 1) / (count + 2) if signal else None
        reason = None
        if i == len(rows) - 1 and blocked:
            reason = blocked
        elif not signal or confidence is None:
            reason = "weak_or_uncertain_signal"
        elif count < MIN_OUTCOMES:
            reason = "insufficient_matured_examples"
        elif confidence < MIN_CONFIDENCE:
            reason = "low_confidence"
        else:
            issued[i] = signal
    return dict(
        direction=issued.get(len(rows) - 1),
        abstained=bool(reason),
        reason=reason,
        confidence=round(confidence, 4) if confidence is not None else None,
        uncertainty=round(1 - confidence, 4) if confidence is not None else None,
        **({"history": history} if dates is not None else {}),
        matching_outcomes=count,
        walk_forward=dict(
            eligible=len(rows) - WINDOW + 1 - horizon
            if len(rows) >= WINDOW + horizon
            else 0,
            evaluated=evaluated,
            correct=correct,
            accuracy=correct / evaluated if evaluated else None,
        ),
    )


def analyze(rows, days, as_of, *, replay=False):
    if len(rows) != len(days) or not rows or days[-1] > as_of:
        raise ValueError("Invalid session dates")
    if any(not 0 < (b - a).days <= 5 for a, b in zip(days, days[1:])):
        raise ValueError("Unordered or discontinuous archive")
    if len(rows) < WINDOW:
        raise ValueError("Insufficient daily history")
    if any(b.volume <= 0 for b in rows):
        raise ValueError("Missing liquidity")
    if any(abs(b.close / a.close - 1) > 0.3 for a, b in zip(rows, rows[1:])):
        raise ValueError("Possible unadjusted price break")
    info: dict = {}
    signals: dict[int, dict[int, str | None]] = {h: {} for h in HORIZONS}
    for i in range(WINDOW - 1, len(rows)):
        window = rows[i - WINDOW + 1 : i + 1]
        info = features(window)
        for h in HORIZONS:
            signals[h][i] = candidate(window, info, h)
    blocked = "stale_archive" if (as_of - days[-1]).days > 3 else None
    forecasts = {
        f"{h}D": walk_forward(
            rows, h, signals[h], blocked, dates=days if replay else None
        )
        for h in HORIZONS
    }
    return dict(
        **info,
        forecasts=forecasts,
        abstained=all(f["abstained"] for f in forecasts.values()),
    )
