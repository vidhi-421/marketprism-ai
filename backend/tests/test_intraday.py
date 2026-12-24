from datetime import UTC, date, datetime, time, timedelta

import pytest

from app.models.bar import Bar
from app.services.intraday import evaluate, samples, sessions

start = datetime(2025, 1, 2, 3, 45, tzinfo=UTC)
calendar = {date(2025, 1, d): (time(9, 15), time(10, 15)) for d in (2, 3)}
bars = [
    Bar(
        timestamp=start + timedelta(days=d, minutes=i),
        open=100 + i,
        close=101 + i,
        low=99 + i,
        high=102 + i,
        volume=2,
    )
    for d in range(2)
    for i in range(60)
]
end = start + timedelta(days=1, hours=1)


@pytest.mark.parametrize("n", [1, 5, 15])
def test_sessions(n):
    b = sessions(bars, calendar, n, end)
    assert [len(g) for g in b["groups"]] == [60 // n] * 2
    first = b["groups"][0][0]
    assert (first.open, first.high, first.low, first.close, first.volume) == (
        100,
        101 + n,
        99,
        100 + n,
        2 * n,
    )
    assert first.timestamp == start + timedelta(minutes=n)
    assert len(samples(b, 1)[2]) == 2 * max(0, 60 // n - 10)


def test_missing_duplicate_and_stale():
    for bad in (bars[1:], bars[:1] + bars, bars[:-1]):
        with pytest.raises(ValueError):
            sessions(bad, calendar, 5, end)
    stale = sessions(bars[:-4], calendar, 5, end - timedelta(minutes=1))
    assert stale["abstained"] and len(stale["groups"][-1]) == 11
    with pytest.raises(ValueError):
        evaluate(stale, 1)
    with pytest.raises(ValueError):
        sessions(bars, calendar, 1, end.replace(tzinfo=None))


def test_evaluation_only():
    pytest.importorskip("lightgbm")
    data = [
        b.model_copy(
            update={
                "timestamp": b.timestamp + timedelta(days=d),
                "close": 100 + (i * 7) % 11,
            }
        )
        for d in range(12)
        for i, b in enumerate(bars[:60])
    ]
    # Valid fixture candles enclosing every close.
    data = [
        Bar(timestamp=b.timestamp, open=100, low=99, high=111, close=b.close, volume=10)
        for b in data
    ]
    dates = {b.timestamp.date(): (time(9, 15), time(10, 15)) for b in data}
    result = evaluate(sessions(data, dates, 1, start + timedelta(days=11, hours=1)), 1)
    assert result["abstained"] and "probability_up" not in result and result["holdout"]
