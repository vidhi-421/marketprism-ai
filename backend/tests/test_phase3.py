"""Phase 3 tests: forecast card, NAV lump sum, orchestrator, mock WhatsApp, APIs."""

import hashlib
import hmac
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.adapters.whatsapp import MockWhatsAppTransport, mask_phone
from app.main import app
from app.services.forecast_view import build_forecast_card
from app.services.nav import metrics as nav_metrics
from app.services.notifications import (
    NotificationPreference,
    SharedEvent,
    fan_out_event,
    is_quiet_hour,
    revoke_consent,
    verify_webhook_signature,
)
from app.services.pipeline import run_research_cycle, summarize_sectors


def test_forecast_card_consistency_and_abstention():
    card = build_forecast_card(
        isin="INE002A01018",
        exchange="NSE",
        horizon="5D",
        reference_price=1000.0,
        prediction_timestamp=date(2025, 1, 20),
        data_status="HISTORICAL",
        model_version="daily-purged-v2",
        dataset_version="ds-1",
        model_report={
            "abstained": False,
            "selected": "xgboost",
            "evidence": "HISTORICAL_ONLY",
            "probability_up": 0.65,
            "expected_return": 0.02,
            "downside": 0.03,
            "interval90": [-0.03, 0.07],
            "importance": {"rsi14": 0.4, "macd_gap": 0.25},
        },
        freshness_days=1,
    )
    assert card["probability_up"] + card["probability_down"] == pytest.approx(1.0)
    assert card["expected_move_inr"] == pytest.approx(20.0)
    assert card["estimated_price_range"] == [970.0, 1070.0]
    assert card["expires_at"] == "2025-01-23"
    assert card["top_factors"][0]["feature"] == "rsi14"

    abstained = build_forecast_card(
        isin="INE002A01018",
        exchange="NSE",
        horizon="60D",
        reference_price=1000.0,
        prediction_timestamp=date(2025, 1, 20),
        data_status="HISTORICAL",
        model_report={
            "abstained": True,
            "selected": "logistic",
            "reasons": ["insufficient_independent_origins"],
        },
    )
    assert abstained["abstained"] is True
    assert abstained["probability_up"] is None
    assert abstained["expected_move_inr"] is None
    assert abstained["estimated_price_range"] is None


def test_nav_lump_sum_and_sip():
    rows = [
        (
            date(2024, 1, 1) + timedelta(days=i * 5),
            {"nav": 100.0 + i, "benchmark": 1000.0 + i * 8, "source": "AMFI NAV"},
        )
        for i in range(80)
    ]
    res = nav_metrics(rows, monthly=5000.0, goal=15000.0, lump_sum=10000.0)
    assert res["hypothetical_sip"]["paid"] > 0
    assert res["hypothetical_lump_sum"]["paid"] == 10000.0
    assert res["hypothetical_lump_sum"]["ending_value"] > 10000.0
    assert res["hypothetical_lump_sum"]["absolute_return"] > 0
    assert res["hypothetical_lump_sum"]["goal_first_reached"] is not None


def test_pipeline_orchestrator_retry_idempotency_and_sectors(tmp_path):
    calls = {"flaky": 0}

    def flaky(_ctx):
        calls["flaky"] += 1
        if calls["flaky"] < 2:
            raise RuntimeError("transient")
        return {"ok": True}

    ckpt = tmp_path / "cycle.json"
    out1 = run_research_cycle(
        "job-2025-01-02",
        {"directory_update": lambda _: {"count": 10}, "quality_check": flaky},
        checkpoint_path=ckpt,
        wait=lambda _: None,
    )
    assert out1["status"] == "ok" and calls["flaky"] == 2
    assert out1["delivery_enabled"] is False
    out2 = run_research_cycle(
        "job-2025-01-02",
        {"directory_update": lambda _: {"count": 10}},
        checkpoint_path=ckpt,
    )
    assert out2["status"] == "duplicate_skipped"

    sectors = summarize_sectors(
        [
            {"sector": "IT", "return_pct": 1.5, "volatility": 0.02, "abstained": False},
            {"sector": "IT", "return_pct": -0.5, "volatility": 0.04, "abstained": True},
            {
                "sector": "Bank",
                "return_pct": 0.0,
                "volatility": 0.01,
                "abstained": False,
            },
        ]
    )
    it = next(s for s in sectors if s["sector"] == "IT")
    assert (it["count"], it["advancing"], it["declining"], it["abstained"]) == (
        2,
        1,
        1,
        1,
    )


def test_notifications_quiet_hours_hmac_and_fan_out():
    assert is_quiet_hour(
        datetime(2025, 1, 2, 23, 0, tzinfo=UTC).astimezone(
            datetime.now().astimezone().tzinfo
        ),
        "22:00",
        "07:00",
    ) in (True, False)
    from zoneinfo import ZoneInfo

    ist = ZoneInfo("Asia/Kolkata")
    assert (
        is_quiet_hour(datetime(2025, 1, 2, 23, 30, tzinfo=ist), "22:00", "07:00")
        is True
    )
    assert (
        is_quiet_hour(datetime(2025, 1, 2, 10, 0, tzinfo=ist), "22:00", "07:00")
        is False
    )

    body = b'{"event":"receipt"}'
    sig = "sha256=" + hmac.new(b"test-secret", body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(body, sig, "test-secret") is True
    assert verify_webhook_signature(body, "sha256=deadbeef", "test-secret") is False
    assert verify_webhook_signature(body, sig, None) is False
    assert mask_phone("+919876543210").endswith("3210")
    assert "987654" not in mask_phone("+919876543210")

    u_ok = NotificationPreference(
        user_id="user-a",
        phone_e164="+919876543210",
        phone_verified=True,
        consent=True,
        language="hinglish",
        categories=["morning_summary"],
    )
    u_revoked = revoke_consent(u_ok.model_copy(update={"user_id": "user-b"}))
    u_unverified = u_ok.model_copy(
        update={"user_id": "user-c", "phone_verified": False}
    )
    event = SharedEvent(
        event_id="evt-1",
        category="morning_summary",
        template="morning_market_summary_v1",
        english_body="Morning DEMO summary.",
        hinglish_body="Subah ka DEMO summary.",
        estimated_cost_inr=0.0,
    )
    transport = MockWhatsAppTransport(fail_once_for={"user-a:evt-1"})
    seen: set[str] = set()
    res = fan_out_event(
        event,
        [u_ok, u_revoked, u_unverified],
        transport,
        seen,
        now=datetime(2025, 1, 2, 9, 15, tzinfo=ist),
    )
    statuses = {r["user_id"]: r["status"] for r in res}
    assert statuses["user-a"] == "mock_sent"
    assert statuses["user-b"] == "blocked_no_consent"
    assert statuses["user-c"] == "blocked_unverified_phone"
    assert transport.sent[0]["body"] == "Subah ka DEMO summary."
    assert transport.sent[0]["live_delivered"] is False

    dup = fan_out_event(
        event, [u_ok], transport, seen, now=datetime(2025, 1, 2, 9, 20, tzinfo=ist)
    )
    assert dup[0]["status"] == "duplicate"

    tomorrow = datetime(2025, 1, 3, 9, 15, tzinfo=ist)
    capped = u_ok.model_copy(update={"daily_cap": 1})
    another = event.model_copy(update={"event_id": "another"})
    assert (
        fan_out_event(
            another, [capped], transport, seen, now=tomorrow - timedelta(days=1)
        )[0]["status"]
        == "blocked_daily_cap"
    )
    assert (
        fan_out_event(another, [capped], transport, seen, now=tomorrow)[0]["status"]
        == "mock_sent"
    )
    with pytest.raises(ValueError):
        fan_out_event(event, [u_ok], MockWhatsAppTransport(live_enabled=True), set())
    from unittest.mock import Mock

    failing = Mock(live_enabled=False)
    failing.send_template.side_effect = TimeoutError("private provider detail")
    pending = set()
    result = fan_out_event(
        another, [u_ok], failing, pending, now=tomorrow, max_retries=3
    )
    assert result == [
        {"status": "failed", "user_id": u_ok.user_id, "error": "mock_transport_failed"}
    ]
    assert failing.send_template.call_count == 4 and not pending
    with pytest.raises(ValueError, match="retry bound"):
        fan_out_event(another, [u_ok], failing, pending, now=tomorrow, max_retries=4)
    assert failing.send_template.call_count == 4
    paid_event = event.model_copy(
        update={"event_id": "evt-paid", "estimated_cost_inr": 1.0}
    )
    blocked_spend = fan_out_event(
        paid_event, [u_ok], transport, seen, now=datetime(2025, 1, 2, 9, 25, tzinfo=ist)
    )
    assert blocked_spend[0]["status"] == "blocked_spend_limit"


def test_phase3_api_routes_demo_and_security(monkeypatch):
    client = TestClient(app)
    r_q = client.get(
        "/v1/securities/INDEMO000001/quant-analytics?exchange=NSE&source=demo"
    )
    assert r_q.status_code == 200 and r_q.json()["data_status"] == "DEMO"
    assert "monte_carlo20" in r_q.json() and "statistics" in r_q.json()

    r_ta = client.post(
        "/v1/securities/INDEMO000001/target-arrival",
        json={
            "exchange": "NSE",
            "source": "demo",
            "target_price": 105.0,
            "horizon_days": 20,
        },
    )
    assert r_ta.status_code == 200 and r_ta.json()["data_status"] == "DEMO"
    assert r_ta.json()["evidence"] in ("SCENARIO_ONLY", "INSUFFICIENT_EVIDENCE")

    r_fc = client.get(
        "/v1/securities/INDEMO000001/forecast-card?exchange=NSE&horizon=60D&source=demo"
    )
    assert r_fc.status_code == 200 and r_fc.json()["abstained"] is True

    # Archive & notifications endpoints fail closed without auth
    assert client.get(
        "/v1/securities/INE002A01018/quant-analytics?source=archive"
    ).status_code in (401, 503)
    assert client.get("/v1/notifications/preferences").status_code in (401, 503)

    # Webhook signature fails closed when secret unset or invalid
    monkeypatch.delenv("WHATSAPP_VERIFY_TOKEN", raising=False)
    assert (
        client.post("/v1/notifications/webhook/mock", content=b"{}").status_code == 503
    )
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "unit-verify-token")
    assert (
        client.post(
            "/v1/notifications/webhook/mock",
            content=b"{}",
            headers={"x-hub-signature-256": "sha256=bad"},
        ).status_code
        == 401
    )
    good_sig = (
        "sha256=" + hmac.new(b"unit-verify-token", b"{}", hashlib.sha256).hexdigest()
    )
    ok = client.post(
        "/v1/notifications/webhook/mock",
        content=b"{}",
        headers={"x-hub-signature-256": good_sig},
    )
    assert (
        ok.status_code == 200
        and ok.json()["verified"] is True
        and ok.json()["delivery_enabled"] is False
    )


@pytest.mark.parametrize(
    "age,reason", [(4, "forecast_expired"), (-1, "future_observation")]
)
def test_expiry_precedes_model_and_technical(age, reason):
    card = build_forecast_card(
        isin="INE002A01018",
        exchange="NSE",
        horizon="60D",
        reference_price=100,
        prediction_timestamp=date.today() - timedelta(days=age),
        data_status="HISTORICAL",
        freshness_days=age,
        model_report={"abstained": False},
        technical_forecast={"abstained": False},
    )
    assert card["abstained"] and card["abstention_reasons"] == [reason]
    assert card["probability_up"] is None and card["expected_move_inr"] is None


def test_private_archive_cards(monkeypatch):
    import json
    from contextlib import nullcontext
    from types import SimpleNamespace
    from uuid import uuid4

    from app.api import analytics, private

    client = TestClient(app)
    assert client.get("/v1/research/kaggle").headers["cache-control"] == "no-store"
    monkeypatch.setenv(
        "PRIVATE_USERS", json.dumps({str(uuid4()): "0" * 64, str(uuid4()): "0" * 64})
    )
    assert client.get("/v1/research/kaggle").status_code == 503
    monkeypatch.setattr(private, "identify", lambda r: setattr(r.state, "uid", "test"))
    monkeypatch.setattr(analytics.coverage, "connection", lambda: nullcontext(None))
    monkeypatch.setattr(analytics.archive, "window", lambda *args: [])
    url = "/v1/securities/INE002A01018/forecast-card?source=archive&horizon=60D"
    missing = client.get(url).json()
    assert missing["abstained"] and not missing["available"]
    monkeypatch.setattr(analytics.archive, "window", lambda *args: [1])
    monkeypatch.setattr(
        analytics.archive,
        "validate",
        lambda rows: ([date.today() - timedelta(days=7)], [SimpleNamespace(close=100)]),
    )
    stale = client.get(url).json()
    assert stale["data_status"] == "STALE" and stale["abstention_reasons"] == [
        "forecast_expired"
    ]
    assert stale["probability_up"] is None


def test_mock_receipt_scope_failures_and_redacted_audit(caplog):
    from unittest.mock import Mock

    pref = NotificationPreference(
        user_id="fixture-user",
        phone_e164="+1" + "0" * 10,
        consent=True,
        phone_verified=True,
        categories=["watchlist"],
    )
    event = SharedEvent(
        event_id="private-id",
        category="watchlist",
        template="watchlist_event_v1",
        english_body="Private text",
        hinglish_body="Private text",
        isin="fixture",
    )
    with pytest.raises(ValueError, match="consent category"):
        SharedEvent.model_validate(event.model_dump() | {"template": "news_event_v1"})
    now = datetime(2025, 1, 2, 5, tzinfo=UTC)
    seen = set()
    transport = Mock(live_enabled=False)
    assert (
        fan_out_event(event, [pref], transport, seen, now=now)[0]["status"]
        == "skipped_watchlist"
    )
    transport.send_template.assert_not_called()
    pref.watchlist_isins = ["fixture"]
    caplog.set_level("INFO", logger="app.services.notifications")
    transport.send_template.return_value = {
        "status": "mock_sent",
        "live_delivered": True,
    }
    assert (
        fan_out_event(event, [pref], transport, seen, now=now)[0]["error"]
        == "invalid_mock_receipt"
    )
    assert not seen and transport.send_template.call_count == 1
    transport.send_template.side_effect = ValueError("Private detail")
    assert (
        fan_out_event(event, [pref], transport, seen, now=now)[0]["status"] == "failed"
    )
    assert not seen and transport.send_template.call_count == 2
    assert (
        fan_out_event(event, [pref], MockWhatsAppTransport(), seen, now=now)[0][
            "status"
        ]
        == "mock_sent"
    )
    assert "attempts=1" in caplog.text and "delivery_enabled=false" in caplog.text
    for private in (pref.user_id, pref.phone_e164, event.event_id, "Private"):
        assert private not in caplog.text
