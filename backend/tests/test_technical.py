"""Synthetic unit fixtures only. The API never falls back to these observations."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.adapters.exchanges import Prices
from app.main import app
from app.services.candlesticks import detect
from app.services.technical import HORIZONS, WINDOW, analyze, features, walk_forward


def bar(o, h, low, c, v=100):
    return Prices(open=o, high=h, low=low, close=c, volume=v)


def sequence(n=120, step=1):
    return [bar(p - 0.5, p + 1, p - 1, p) for p in (200 + i * step for i in range(n))]


@pytest.mark.parametrize(
    "name,rows",
    [
        ("Doji", [bar(10, 11, 9, 10)]),
        ("Hammer", sequence(4, -1) + [bar(196, 199, 189, 198)]),
        ("Inverted Hammer", sequence(4, -1) + [bar(190, 199, 189, 192)]),
        ("Shooting Star", sequence(4) + [bar(204, 213, 203, 206)]),
        ("Bullish Engulfing", [bar(11, 12, 9, 10), bar(9, 13, 8, 12)]),
        ("Bearish Engulfing", [bar(10, 12, 9, 11), bar(12, 13, 8, 9)]),
        ("Morning Star", [bar(20, 20, 10, 10), bar(9, 10, 7, 8), bar(9, 18, 9, 17)]),
        (
            "Evening Star",
            [bar(10, 20, 10, 20), bar(21, 23, 20, 22), bar(21, 21, 12, 13)],
        ),
        ("Harami", [bar(12, 13, 8, 9), bar(10, 12, 9, 11)]),
        ("Marubozu", [bar(9, 12, 9, 12)]),
        ("Pin Bar", [bar(17, 20, 10, 19)]),
        ("Inside Bar", [bar(10, 15, 8, 14), bar(9, 13, 9, 12)]),
    ],
)
def test_patterns(name, rows):
    match = next(p for p in detect(rows, 1) if p["name"] == name)
    assert 0 < match["strength"] <= 1 and 0 < match["confidence"] < 1
    assert (
        match["confidence"]
        < next(p for p in detect(rows, 2) if p["name"] == name)["confidence"]
    )


def test_context_and_boundaries():
    assert detect([bar(10, 10, 10, 10)], 1) == []
    assert [p["name"] for p in detect([bar(204, 213, 203, 206)], 1)] == ["Pin Bar"]
    assert not detect([bar(9, 12, 8, 11), bar(9, 12, 8, 11)], 1)


def test_indicators():
    rows = sequence(WINDOW)
    info = features(rows)
    m = info["indicators"]
    assert m == pytest.approx(
        dict(
            rsi14=100,
            macd=7,
            signal9=7,
            atr14=2,
            atr_percent=200 / 249,
            vwap20_typical=239.5,
            volume_ratio=1,
        )
    )
    assert info["support_zone"] == [229, 230]
    assert info["resistance_zone"] == [249, 250]
    assert not info["volume_confirmed"]
    rows[-1].volume = 200
    info = features(rows)
    assert info["volume_confirmed"]
    assert info["indicators"]["vwap20_typical"] == pytest.approx(
        (239.5 * 20 + 249) / 21
    )
    assert features(sequence(WINDOW, -1))["indicators"]["rsi14"] == 0


def dates(n):
    return [date(2025, 1, 1) + timedelta(days=i) for i in range(n)]


@pytest.mark.parametrize("step,expected", [(1, "up"), (-1, "down")])
def test_chronology(step, expected):
    rows = sequence(step=step)
    days = dates(len(rows))
    report = analyze(rows, days, days[-1])
    assert report["trend"] == expected and not report["abstained"]
    for h in HORIZONS:
        pred = report["forecasts"][f"{h}D"]
        n = len(rows) - WINDOW + 1
        assert pred["direction"] == expected
        assert pred["matching_outcomes"] == n - h
        assert pred["walk_forward"] == dict(
            eligible=n - h, evaluated=n - 11 - 2 * h, correct=n - 11 - 2 * h, accuracy=1
        )
        assert pred["confidence"] == round((n - h + 1) / (n - h + 2), 4)


@pytest.mark.parametrize("h", HORIZONS)
def test_twelfth_close(h):
    n = WINDOW + h + 11
    days = dates(n)
    for size in [n - 1, n]:
        f = analyze(sequence(size), days[:size], days[size - 1])["forecasts"][f"{h}D"]
        assert f["matching_outcomes"] == 12 + size - n
        assert f["abstained"] == (size < n)


def test_walk_forward_matches_independent_prefixes():
    rows = sequence(100)
    rows[80:] = list(reversed(rows[80:]))
    days = dates(len(rows))
    h = 5
    predictions = [
        analyze(rows[:i], days[:i], days[i - 1])["forecasts"]["5D"]
        for i in range(WINDOW, len(rows) - h + 1)
    ]
    observed = [
        (p["direction"], rows[i + h].close > rows[i].close)
        for i, p in enumerate(predictions, WINDOW - 1)
        if not p["abstained"]
    ]
    scores = analyze(rows, days, days[-1])["forecasts"]["5D"]["walk_forward"]
    assert scores["evaluated"] == len(observed) > 0
    assert (
        scores["correct"]
        == sum((d == "up") == rising for d, rising in observed)
        < len(observed)
    )


def test_abstentions():
    days = dates(120)
    for step, age, reason in [
        (0, 0, "weak_or_uncertain_signal"),
        (1, 4, "stale_archive"),
    ]:
        report = analyze(sequence(step=step), days, days[-1] + timedelta(days=age))
        assert report["abstained"]
        assert all(
            f["reason"] == reason and f["direction"] is None
            for f in report["forecasts"].values()
        )
    short = analyze(sequence(60), days[:60], days[59])
    assert short["forecasts"]["1D"]["reason"] == "insufficient_matured_examples"
    weak = walk_forward(
        sequence(step=-1), 5, dict.fromkeys(range(WINDOW - 1, 120), "up")
    )
    assert weak["reason"] == "low_confidence" and weak["direction"] is None


def test_bad_history():
    rows = sequence()
    days = dates(len(rows))
    for obs, times in [
        (rows, days[::-1]),
        (rows, days[:-1] + days[-2:-1]),
        (rows[:20], days[:20]),
        (rows, days[:-1] + [days[-1] + timedelta(days=10)]),
        (rows[:-1] + [bar(10, 11, 9, 10)], days),
        (rows[:-1] + [bar(318, 320, 317, 319, 0)], days),
    ]:
        with pytest.raises(ValueError):
            analyze(obs, times, days[-1] + timedelta(days=10))
    with pytest.raises(ValueError):
        analyze(rows, days, days[-2])


def test_analysis_never_uses_demo_or_upstox():
    client = TestClient(app)
    path = "/v1/securities/INE002A01018/analysis?exchange=NSE"
    for suffix, code in [("", 401), ("&source=demo", 422), ("&source=upstox", 422)]:
        response = client.get(path + suffix)
        assert response.status_code == code
        assert (
            response.json()["abstained"]
            and response.json()["data_status"] == "UNAVAILABLE"
        )
