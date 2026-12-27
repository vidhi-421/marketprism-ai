import asyncio
import json
import logging
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters import explanations as providers
from app.api import private
from app.main import app
from app.services.explanations import NOTICE, annotate, explain

MODEL = "gemma-4-26b-a4b-it"
REQUEST = SimpleNamespace(
    state=SimpleNamespace(uid=True), query_params={"explain": "true"}
)
LOCAL = dict(
    done=True,
    done_reason="stop",
    model=providers.LOCAL_MODEL,
    message={"content": "plain"},
)
DATA = dict(
    source="NSE UDiFF EOD",
    data_status="HISTORICAL",
    source_timestamp=date(2025, 1, 2),
    last_close=102.7,
    abstained=False,
)


def response(value="context"):
    return dict(
        model=MODEL,
        status="completed",
        output=[
            dict(
                type="message",
                role="assistant",
                content=[dict(type="output_text", text=value)],
            )
        ],
    )


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(providers, "_choices", {})
    monkeypatch.setenv("ADAPTION_ENABLED", "true")
    monkeypatch.setenv("ADAPTION_MODEL", MODEL)
    # Simulate presence at the config boundary. No credential or network access.
    original = providers.getenv
    monkeypatch.setattr(
        providers,
        "getenv",
        lambda name, *args: (
            "present" if name == "ADAPTION_API_KEY" else original(name, *args)
        ),
    )


@pytest.mark.parametrize(
    "settings", [{}, {"ADAPTION_ENABLED": "true", "ADAPTION_MODEL": MODEL}]
)
def test_default_or_missing_key(monkeypatch, settings):
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    with patch.object(providers, "post", return_value=LOCAL) as send:
        assert (
            annotate(REQUEST, "stock", DATA.copy())["explanation"]["provider"]
            == "Local"
        )
        assert send.await_count == 1 and send.call_args.args[0] == providers.OLLAMA


def test_disabled_with_configuration(configured, monkeypatch):
    monkeypatch.setenv("ADAPTION_ENABLED", "false")
    with patch.object(providers, "post", return_value=LOCAL) as send:
        annotate(REQUEST, "stock", DATA.copy())
        assert send.await_count == 1 and send.call_args.args[0] == providers.OLLAMA


def test_success_preserves_facts_and_never_sends_private_fields(configured, caplog):
    original = DATA | dict(
        question="private content",
        profile={"savings": 987654},
        token="private content",
        risk_level="High risk",
    )
    with (
        patch.object(providers, "post", return_value=response()) as send,
        caplog.at_level(logging.INFO),
    ):
        result = annotate(REQUEST, "risk", original.copy())
    note = result.pop("explanation")
    assert result == original
    assert note["provider"] == "Adaption" and not note["abstained"]
    assert "nuksaan" in note["hinglish"].lower() and note["disclaimer"] == NOTICE
    url, body, _ = send.call_args.args
    assert url == providers.URL and body["store"] is False
    assert set(json.loads(body["input"])) == {
        "topic",
        "data_status",
        "abstained",
        "risk_level",
        "plain",
        "context",
    }
    for value in (
        "private content",
        "987654",
        "102.7",
        "Authorization",
        "Bearer",
        "present",
    ):
        assert value not in str(body) + caplog.text + str(note)
    assert "provider=Adaption success=True latency_ms=" in caplog.text


@pytest.mark.parametrize(
    "invalid",
    [
        TimeoutError(),
        httpx.ConnectError("private content"),
        {},
        response("buy now"),
        response("context 99"),
        response() | dict(status="incomplete"),
    ],
)
def test_rejects_invalid_or_failed_output(configured, invalid, caplog):
    with (
        patch.object(providers, "post", side_effect=[invalid, LOCAL]) as send,
        caplog.at_level(logging.INFO),
    ):
        result = annotate(REQUEST, "stock", DATA.copy())
    assert result["explanation"]["provider"] == "Local"
    assert [c.args[0] for c in send.call_args_list] == [providers.URL, providers.OLLAMA]
    assert "private content" not in caplog.text and "success=False" in caplog.text


def test_deadline_and_safe_abstention(configured, monkeypatch):
    monkeypatch.setenv("ADAPTION_TIMEOUT_SECONDS", "0.005")

    async def slow(url, *args):
        if url == providers.URL:
            await asyncio.sleep(1)
        return {}

    with patch.object(providers, "post", side_effect=slow):
        result = annotate(REQUEST, "stock", DATA.copy())
    assert not result["abstained"]
    assert (
        result["explanation"]["abstained"]
        and result["explanation"]["provider"] == "Fallback"
    )


def test_no_consent_or_no_auth_or_demo(configured):
    with patch.object(providers, "post") as send:
        for req in (
            SimpleNamespace(state=REQUEST.state, query_params={}),
            SimpleNamespace(state=SimpleNamespace(), query_params=REQUEST.query_params),
        ):
            assert asyncio.run(explain(req, "stock", DATA)) is None
        annotate(REQUEST, "stock", DATA | dict(data_status="DEMO"))
        send.assert_not_called()


def test_hinglish_chat_preserves_nse_provenance(configured, monkeypatch):
    monkeypatch.setenv("RESEARCH_CHAT_MODE", "nse")
    monkeypatch.setenv("RESEARCH_LLM_PROVIDER", "ollama")
    with (
        patch.object(
            private, "identify", side_effect=lambda r: setattr(r.state, "uid", "test")
        ),
        patch("app.api.chat.nse.select", return_value=("get_stock_history", {})),
        patch("app.api.chat.nse.fetch", return_value={}),
        patch(
            "app.api.chat.render", return_value=(date(2025, 1, 2), "Verified result")
        ),
        patch.object(providers, "post", return_value=response()) as send,
    ):
        result = (
            TestClient(app)
            .post(
                "/v1/chat/research?explain=true",
                json=dict(question="TCS historical trend", locale="hinglish"),
            )
            .json()
        )
    assert (
        result["data_status"] == "NSE_DELAYED"
        and result["source_timestamp"] == "2025-01-02"
    )
    assert result["source"].endswith("bhavcopy/cm/mcp")
    assert (
        result["answer"] == "Verified result"
        and "jaankari" in result["explanation"]["hinglish"]
    )
    assert "TCS" not in str(send.call_args.args[1])


def test_local_fallback_can_be_disabled(configured, monkeypatch):
    monkeypatch.setenv("EXPLANATION_LOCAL_ENABLED", "false")
    with patch.object(providers, "post", side_effect=TimeoutError) as send:
        note = annotate(REQUEST, "stock", DATA.copy())["explanation"]
    assert send.await_count == 1 and note["abstained"]


def test_abstention_cannot_be_reversed(configured):
    with patch.object(providers, "post", return_value=response()):
        result = annotate(REQUEST, "funds", DATA | dict(abstained=True, reason="stale"))
    assert result["abstained"] and result["reason"] == "stale"
    assert result["explanation"]["abstained"]


def test_assessment_api_is_private_and_numerically_identical(configured):
    profile = dict(
        monthly_income=80000,
        monthly_expenses=20000,
        emi=10000,
        savings=200000,
        emergency_fund=180000,
        financial_goal="Private goal",
        goal_remaining=240000,
        timeline_months=24,
        monthly_investable=25000,
        risk_preference="balanced",
        stock_exposure=15,
        mutual_fund_exposure=20,
        sector_exposure=21,
        loss_budget_percent=1,
    )
    path = "/v1/planning/assessment"
    client = TestClient(app)
    with (
        patch.object(
            private, "identify", side_effect=lambda r: setattr(r.state, "uid", "test")
        ),
        patch.object(providers, "post", return_value=response()) as send,
    ):
        baseline = client.post(path, json=profile).json()
        send.assert_not_called()
        enhanced = client.post(path + "?explain=true", json=profile).json()
    assert enhanced.pop("explanation")["provider"] == "Adaption"
    for item in (baseline, enhanced):
        item.pop("request_id")
    assert baseline == enhanced
    facts = json.loads(send.call_args.args[1]["input"])
    assert set(facts) == {"topic", "data_status", "plain", "context", "abstained"}
    assert "Private goal" not in str(facts) and "80000" not in str(facts)


def test_selector_budget_retry_and_cache(configured):
    provider = providers.AdaptionProvider()
    with patch.object(
        providers, "post", side_effect=[httpx.ConnectTimeout("offline"), response()]
    ) as send:
        assert asyncio.run(provider.select("verified")) == "context"
        assert asyncio.run(provider.select("verified")) == "context"
        assert send.call_count == 2
        assert send.call_args.args[1]["max_output_tokens"] <= 256
        with pytest.raises(ValueError):
            asyncio.run(provider.select("x" * 4097))
        assert send.call_count == 2
    with patch.object(
        providers, "post", side_effect=httpx.ReadTimeout("ambiguous")
    ) as send:
        with pytest.raises(httpx.ReadTimeout):
            asyncio.run(provider.select("other"))
        assert send.call_count == 1
