from datetime import timedelta
from statistics import pstdev, stdev

import pytest

from app.config import EVENT
from app.models.bar import Bar
from app.services.history import comparison, indicators


def series(slope):
    return [
        Bar(
            timestamp=EVENT + timedelta(days=i),
            open=p,
            high=p + 1,
            low=p - 1,
            close=p,
            volume=i + 1,
        )
        for i in range(40)
        for p in [10 + slope * i]
    ]


def test_indicators():
    v = indicators(series(1))

    def avg(data, n):
        x = data[0]
        for y in data[1:]:
            x += (y - x) * 2 / (n + 1)
        return x

    prices = list(range(10, 50))
    macd = [avg(prices[:i], 12) - avg(prices[:i], 26) for i in range(1, 41)]
    expected = dict(
        sma20=39.5,
        ema20=avg(prices, 20),
        macd=macd[-1],
        signal9=avg(macd, 9),
        rsi14_simple=100,
        atr14_simple=2,
        vwap_window=sum(p * (p - 9) for p in prices) / 820,
        daily_volatility20=stdev(1 / p for p in range(29, 49)),
        return_1d=1 / 48,
        volume_change=1 / 39,
        support20=29,
        resistance20=50,
        bollinger_lower=39.5 - 2 * pstdev(prices[-20:]),
        bollinger_upper=39.5 + 2 * pstdev(prices[-20:]),
    )
    assert v == pytest.approx(expected, abs=1e-6)


def test_comparison():
    assert comparison(series(1), series(0), series(2)) == pytest.approx(
        dict(market_excess=3.9, sector_excess=-3.9)
    )
    with pytest.raises(ValueError):
        comparison(series(1), [], series(2))
