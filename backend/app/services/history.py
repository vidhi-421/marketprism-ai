import numpy as np
import pandas as pd

from app.config import EVENT
from app.models.bar import Bar


# Fixed synthetic daily replay, independent of any market calendar.
def daily(last):
    rows = []
    for i in range(59, 0, -1):
        price = last.close - (i % 9) + 3
        rows.append(
            Bar(
                timestamp=EVENT - pd.offsets.BDay(i),
                open=price - 1,
                high=price + 2,
                low=price - 2,
                close=price,
                volume=100 + i,
            )
        )
    return [*rows, last]


def indicators(rows):
    if len(rows) < 35:
        raise ValueError("Insufficient history")
    frame = pd.DataFrame([b.model_dump() for b in rows])
    close = frame.close
    change = close.diff()
    up = change.clip(lower=0).tail(14).mean()
    down = (-change.clip(upper=0)).tail(14).mean()

    def ema(n):
        return close.ewm(span=n, adjust=False).mean()

    macd = ema(12) - ema(26)
    tr = pd.concat(
        [
            frame.high - frame.low,
            (frame.high - close.shift()).abs(),
            (frame.low - close.shift()).abs(),
        ],
        axis=1,
    ).max(axis=1)
    typical = (frame.high + frame.low + close) / 3
    if not frame.volume.sum() or up + down == 0:
        raise ValueError("Undefined indicator")
    window = close.tail(20)
    if frame.volume.iloc[-2] == 0:
        raise ValueError("Undefined volume change")
    values = dict(
        return_1d=close.pct_change().iloc[-1],
        volume_change=frame.volume.pct_change().iloc[-1],
        support20=frame.low.tail(20).min(),
        resistance20=frame.high.tail(20).max(),
        bollinger_lower=window.mean() - 2 * window.std(ddof=0),
        bollinger_upper=window.mean() + 2 * window.std(ddof=0),
        sma20=close.tail(20).mean(),
        ema20=ema(20).iloc[-1],
        rsi14_simple=100 * up / (up + down),
        macd=macd.iloc[-1],
        signal9=macd.ewm(span=9, adjust=False).mean().iloc[-1],
        atr14_simple=tr.tail(14).mean(),
        vwap_window=np.average(typical, weights=frame.volume),
        daily_volatility20=close.pct_change().tail(20).std(),
    )
    return {k: round(float(v), 6) for k, v in values.items()}


def comparison(rows, market, sector):
    times = [r.timestamp for r in rows]
    if (
        len(rows) < 2
        or times != sorted(set(times))
        or any([r.timestamp for r in series] != times for series in (market, sector))
    ):
        raise ValueError("Unaligned benchmarks")

    def growth(series):
        return series[-1].close / series[0].close - 1

    return {
        key: growth(rows) - growth(series)
        for key, series in [("market_excess", market), ("sector_excess", sector)]
    }
