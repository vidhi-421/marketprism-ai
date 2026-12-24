from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import private, risk
from app.main import app
from app.services.risk import (
    SHORT_HISTORY,
    Evidence,
    Scenario,
    capped_amount,
    fractional_kelly,
    simulate,
)

client = TestClient(app)
path = "/v1/securities/INE002A01018/risk-guidance"


def test_fractional_formula_and_caps():
    def evidence(p):
        return Evidence(
            outcomes=1000, win_probability=p, average_win=0.1, average_loss=0.1
        )

    assert fractional_kelly(evidence(0.501), "quarter", 0.04, 0.01) == pytest.approx(
        0.005
    )
    assert fractional_kelly(evidence(0.501), "half", 0.04, 0.01) == pytest.approx(0.01)
    assert fractional_kelly(evidence(0.8), "half", 0.04, 0.01) == 0.05
    assert fractional_kelly(evidence(0.4), "quarter", 0.04, 0.01) == 0
    assert fractional_kelly(evidence(0.8), "quarter", 0.04, 0.001) == 0.025
    assert capped_amount(100.19, 0.05) == 5.0
    with pytest.raises(ValueError):
        fractional_kelly(evidence(0.8), "quarter", 0, 0.01)
    different = Evidence(
        outcomes=500, win_probability=0.334, average_win=0.1, average_loss=0.05
    )
    assert fractional_kelly(different, "half", 0.04, 0.01) == pytest.approx(
        (0.334 / 0.05 - 0.666 / 0.1) / 2
    )


@pytest.mark.parametrize(
    "bad",
    [
        dict(win_probability=0),
        dict(win_probability=1.1),
        dict(average_loss=0),
        dict(average_win=-0.2),
        dict(outcomes=29),
    ],
)
def test_invalid_kelly(bad):
    with pytest.raises(ValidationError):
        Evidence.model_validate(
            dict(outcomes=30, win_probability=0.6, average_win=0.1, average_loss=0.05)
            | bad
        )


def test_sector_and_scenario():
    def scenario(exposure):
        return simulate(
            Scenario(
                capital=100000,
                allocation=10000,
                sector_exposure=exposure,
                exchange="NSE",
            ),
            0.04,
        )

    s = scenario(0.2)
    assert s.concentration_warning
    assert s.at_stop.loss_inr == 400
    assert [r.loss_inr for r in s.declines] == [100, 300, 500, 1000]
    assert [r.portfolio_loss for r in s.declines] == [0.001, 0.003, 0.005, 0.01]
    assert scenario(0.15).concentration_warning is False
    assert scenario(None).concentration_warning is None


def test_private_and_demo():
    assert client.get(path + "?exchange=NSE").status_code == 401
    demo = client.get(
        path.replace("INE002A01018", "INDEMO000001") + "?exchange=NSE"
    ).json()
    assert demo["data_status"] == "DEMO" and demo["abstained"] and demo["kelly"] is None


@pytest.fixture
def observations(monkeypatch):
    stamp = date(2026, 1, 1)
    history = [
        dict(
            origin=stamp - timedelta(days=i + 1),
            target=stamp - timedelta(days=i),
            direction="up",
            origin_close=100,
            observed_close=104 if i % 5 < 3 else 98,
        )
        for i in range(30)
    ]
    record = dict(
        source="NSE UDiFF EOD",
        source_timestamp=stamp,
        received_timestamp=datetime(2026, 1, 2, tzinfo=UTC),
        as_of=stamp,
        model_version="fixture",
        data_status="HISTORICAL",
        last_close=100,
        indicators={"atr14": 2},
        forecasts={
            "1D": dict(
                history=history, direction="up", abstained=False, confidence=0.83
            )
        },
    )
    monkeypatch.setattr(
        private, "identify", lambda request: setattr(request.state, "uid", "fixture")
    )

    def analysis(*args, **kwargs):
        assert kwargs["replay"]
        return record

    monkeypatch.setattr(risk, "analysis", analysis)
    return record


@pytest.mark.parametrize(
    ("atr", "level"), [(1, "Low risk"), (2, "Medium risk"), (4, "High risk")]
)
def test_volatility_bands(observations, atr, level):
    observations["indicators"]["atr14"] = atr
    d = client.get(path + "?exchange=NSE").json()
    assert d["risk_level"] == level and d["stop_loss_reference"] == 100 - 2 * atr


def test_overlapping_targets_do_not_enable_kelly(observations):
    for row in observations["forecasts"]["1D"]["history"]:
        row["origin"] -= timedelta(days=4)
    data = client.get(path + "?exchange=NSE").json()
    assert data["abstained"] and data["outcomes"] == 6 and data["kelly"] is None


def test_api_uses_realized_returns_only(observations):
    response = client.post(
        path,
        json=dict(
            exchange="NSE",
            capital=100000,
            allocation=10000,
            sector_exposure=0.2,
            fraction="half",
        ),
    )
    assert (
        response.status_code == 200 and response.headers["cache-control"] == "no-store"
    )
    d = response.json()
    assert d["evidence"] == dict(
        outcomes=30, win_probability=0.6, average_win=0.04, average_loss=0.02
    )
    assert d["confidence"] == 0.83 and d["risk_level"] == "Medium risk"
    assert (
        d["kelly"]["allocation_max_inr"] == 5000
        and d["kelly"]["maximum_acceptable_loss_inr"] == 1000
    )
    assert d["stop_loss_reference"] == 96 and d["reward_per_risk"] == 1
    assert d["scenario"]["at_stop"]["loss_inr"] == 400
    assert d["scenario"]["concentration_warning"] and d["hinglish"] and d["english"]


@pytest.mark.parametrize(
    "bad",
    [
        {"capital": 0},
        {"capital": -1},
        {"capital": True},
        {"allocation": 0},
        {"allocation": -1},
        {"allocation": 110},
        {"sector_exposure": -0.1},
        {"loss_budget": 0},
        {"confidence": 0.9},
        {"win_probability": 0.9},
        {"outcomes": 100},
    ],
)
def test_scenario_validation(observations, bad):
    assert (
        client.post(path, json={"exchange": "NSE", "capital": 100} | bad).status_code
        == 422
    )


@pytest.mark.parametrize(
    "issue",
    [
        "insufficient",
        "stale",
        "unverified",
        "low",
        "future",
        "duplicate",
        "flat",
        "wrong_direction",
        "missing_loss",
    ],
)
def test_fail_closed(observations, issue):
    f = observations["forecasts"]["1D"]
    history = f["history"]
    if issue == "insufficient":
        history.pop()
    elif issue == "stale":
        observations["as_of"] += timedelta(days=4)
    elif issue == "unverified":
        observations["received_timestamp"] = None
    elif issue == "low":
        f["confidence"] = 0.55
    elif issue == "future":
        history[0]["target"] += timedelta(days=1)
    elif issue == "duplicate":
        history.append(history[0])
    elif issue == "flat":
        history[0]["observed_close"] = 100
    elif issue == "wrong_direction":
        history[0]["direction"] = "down"
    else:
        for row in history:
            row["observed_close"] = 104
    d = client.get(path + "?exchange=NSE").json()
    assert d["abstained"] and d["risk_level"] == "Insufficient evidence"
    assert d["kelly"] is d["stop_loss_reference"] is None
    assert d["kelly_message"] == SHORT_HISTORY
