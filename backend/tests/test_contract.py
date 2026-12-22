from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.adapters.demo import ISIN, bars, insert
from app.config import EVENT
from app.main import app
from app.models.bar import Bar

client = TestClient(app)
root = f"/v1/securities/{ISIN}"
key = (ISIN, "NSE", "1D", EVENT)


@pytest.mark.parametrize(
    "path",
    [
        "/health",
        "/ready",
        "/v1/reliability/status",
        "/v1/securities",
        root,
        root + "/candles",
        root + "/research",
        root + "/forecast",
        "/v1/accuracy",
        "/v1/securities/no",
        root + "/candles?interval=2m",
    ],
)
def test_contract(path):
    response = client.get(path)
    body = response.json()
    assert response.status_code == (
        404 if path.endswith("/no") else 422 if "2m" in path else 200
    )
    assert body["data_status"] == body["source_status"] == "DEMO"
    assert "LIVE" not in response.text
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert body["request_id"] != client.get(path).json()["request_id"]
    assert body["source"] and body["source_timestamp"] and body["received_timestamp"]
    assert "No guaranteed returns" in body["disclaimer"]
    if response.is_error:
        assert body["error"]["code"] and body["abstained"]


@pytest.mark.parametrize("period", "1m 5m 15m 30m 1H 1D 1W 1M".split())
def test_bars(period):
    prices = []
    for venue in ("NSE", "BSE"):
        body = client.get(
            root + "/candles", params={"exchange": venue, "interval": period}
        ).json()
        assert body["exchange"] == venue
        (bar,) = body["candles"]
        assert bar["low"] <= bar["open"] <= bar["high"]
        assert bar["low"] <= bar["close"] <= bar["high"]
        prices.append(bar["close"])
    assert prices == [100, 101]


def test_invalid():
    with pytest.raises(ValueError, match="Duplicate"):
        insert(*key[:3], bars[key])
    for field in ("open", "close"):
        with pytest.raises(ValueError, match="OHLC"):
            Bar.model_validate({**bars[key].model_dump(), field: 200})


@pytest.mark.parametrize("reason", ["missing", "stale", "future"])
def test_abstain(monkeypatch, reason):
    if reason == "missing":
        monkeypatch.delitem(bars, key)
    else:
        monkeypatch.setitem(
            bars,
            key,
            bars[key].model_copy(
                update={
                    "timestamp": EVENT + timedelta(days=1 if reason == "future" else -1)
                }
            ),
        )
    assert client.get("/ready").status_code == 503
    assert client.get("/v1/reliability/status").json()["issues"][0]["reason"] == reason
    for endpoint in ("research", "forecast", "candles"):
        response = client.get(root + "/" + endpoint)
        assert response.status_code == 503 and response.json()["abstained"]
        assert "current_price" not in response.json()


def test_languages():
    for locale, word in [("english", "unknown"), ("hinglish", "nahi")]:
        body = client.get(root + "/research?locale=" + locale).json()
        assert word in body["explanation"] and "₹100" in body["explanation"]
        assert body["forecast_range"] == [94, 106]
        assert body["probability_up"] + body["probability_down"] == 1
        assert body["historical_performance"] is None
