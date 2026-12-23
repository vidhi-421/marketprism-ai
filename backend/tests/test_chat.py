import json
from datetime import datetime, timedelta
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters import nse_chat as nse
from app.api import chat
from app.main import app
from app.services.chat import IST, render

client = TestClient(app)
path = "/v1/chat/research"
today = datetime.now(IST).date()


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("RESEARCH_CHAT_MODE", "demo")
    monkeypatch.delenv("RESEARCH_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("RESEARCH_LLM_MODEL", raising=False)


def test_demo():
    with patch.object(nse, "select") as select:
        body = client.post(path, json={"question": "market overview"}).json()
        assert (
            body["data_status"] == "DEMO"
            and body["source_timestamp"]
            and "1–3" in body["delay_notice"]
        )
        assert client.post(
            path, json={"question": "stock price", "symbol": "TCS"}
        ).json()["abstained"]
        select.assert_not_called()


@pytest.mark.parametrize(
    "q",
    [
        "buy INFY",
        "SELL now",
        "order for TCS",
        "brokerage details",
        "trading tips",
        "kya kharidu",
        "guaranteed returns",
        "place an order and show market overview",
    ],
)
def test_block(q):
    with patch.object(nse, "select") as select, patch.object(chat, "audit") as audit:
        r = client.post(path, json={"question": q})
        assert r.status_code == 403 and r.json()["abstained"]
        assert q not in str(audit.call_args)
        select.assert_not_called()


def test_no_approval(monkeypatch):
    monkeypatch.setenv("RESEARCH_CHAT_MODE", "nse")
    assert client.post(path, json={"question": "market overview"}).status_code == 503


@pytest.mark.parametrize(
    "mode", ["ok", "timeout", "malformed", "unsupported", "wrong_symbol"]
)
@pytest.mark.parametrize("provider", ["ollama", "openai"])
def test_tool_path(mode, monkeypatch, provider):
    monkeypatch.setenv("RESEARCH_LLM_PROVIDER", provider)
    from app.api import private

    def identify(request):
        request.state.uid = "test-user"

    monkeypatch.setattr(private, "identify", identify)
    monkeypatch.setenv("RESEARCH_CHAT_MODE", "nse")
    if provider == "openai":
        monkeypatch.setenv("RESEARCH_LLM_MODEL", "test-model")
    # Network transport is entirely replaced. No credential is read or transmitted.
    monkeypatch.setattr(
        chat,
        "getenv",
        lambda key, default=None: (
            True
            if key == "OPENAI_API_KEY" and provider == "openai"
            else __import__("os").getenv(key, default)
        ),
    )
    calls = []

    def handle(req):
        calls.append(req)
        data = json.loads(req.content)
        if str(req.url) == (nse.LLM if provider == "openai" else nse.OLLAMA):
            plan = dict(
                day=today.isoformat(),
                symbols=["INFY" if mode == "wrong_symbol" else "TCS"],
                months=1,
                direction="",
            )
            if provider == "ollama":
                assert "authorization" not in req.headers
                assert (
                    data["model"] == "qwen3:4b"
                    and not data["stream"]
                    and not data["think"]
                )
                assert set(data["format"]["properties"]["tool"]["enum"]) == set(
                    nse.TOOLS
                )
                plan["tool"] = (
                    "force_gc" if mode == "unsupported" else "get_stock_history"
                )
                return httpx.Response(
                    200,
                    json=dict(
                        model=data["model"],
                        done=True,
                        done_reason="stop",
                        message=dict(content=json.dumps(plan)),
                    ),
                )
            assert data["store"] is False and data["tool_choice"] == "required"
            fn = dict(
                name="force_gc" if mode == "unsupported" else "get_stock_history",
                arguments=json.dumps(plan),
            )
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "tool_calls": [dict(type="function", function=fn)]
                            }
                        }
                    ]
                },
            )
        assert str(req.url) == nse.BHAV and "authorization" not in req.headers
        if mode == "timeout":
            raise httpx.ReadTimeout("simulated")
        if data["method"] == "notifications/initialized":
            return httpx.Response(202)
        if data["id"] == 1:
            result = {"capabilities": {"tools": {}}, "protocolVersion": "2025-06-18"}
        else:
            assert data["params"]["arguments"]["symbol"] == "TCS"
            history = dict(
                symbol="TCS",
                from_date=(today - timedelta(days=30)).isoformat(),
                to_date=today.isoformat(),
                summary=dict(first_close=100, last_close=110),
                data=[
                    dict(
                        symbol="TCS",
                        date=today.isoformat(),
                        close=110,
                        totalTradedValue=2000,
                    )
                ],
            )
            result = {
                "content": [
                    dict(
                        type="text",
                        text="bad" if mode == "malformed" else json.dumps(history),
                    )
                ]
            }
        return httpx.Response(
            200, json=dict(jsonrpc="2.0", id=data["id"], result=result)
        )

    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs),
    )
    with patch.object(chat, "audit") as audit:
        r = client.post(
            path, json=dict(question="TCS ka trend", symbol="tcs", locale="hinglish")
        )
        body = r.json()
        assert "TCS" not in str(audit.call_args)
        assert body["received_timestamp"] and "1–3" in body["delay_notice"]
        if mode == "ok":
            assert body["data_status"] == "NSE_DELAYED" and not body["abstained"]
            assert (
                body["source_timestamp"] == today.isoformat()
                and "badlav" in body["answer"]
                and "+10.00%" in body["answer"]
            )
        else:
            assert body["abstained"] and body["source_timestamp"] is None
            if mode == "timeout":
                assert r.status_code == 504 and len(calls) == 3
            if mode in ("unsupported", "wrong_symbol"):
                assert len(calls) == 1


def test_stale_and_false_rank():
    now = datetime.now(IST)
    with pytest.raises(ValueError):
        render(
            "cm_get_market_wrap",
            {},
            {"nseTimestamp": (now - timedelta(days=1)).strftime("%d-%b-%Y %H:%M:%S")},
            now,
            False,
        )
    with pytest.raises(ValueError):
        render(
            "get_top_movers",
            dict(direction="loss", date=today.isoformat()),
            dict(
                date=today.isoformat(),
                count=1,
                stocks=[dict(symbol="TCS", pct_change=20)],
                direction="gainers",
            ),
            now,
            False,
        )


@pytest.mark.parametrize("mode", ["offline", "invalid", "timeout", "abstain"])
def test_local_failure_never_calls_cloud(mode, monkeypatch):
    from app.api import private

    monkeypatch.setattr(
        private, "identify", lambda req: setattr(req.state, "uid", "test-user")
    )
    monkeypatch.setenv("RESEARCH_CHAT_MODE", "nse")
    assert nse.provider() == "ollama"

    async def respond(client, url, body, headers):
        assert url == nse.OLLAMA and not headers
        if mode == "timeout":
            raise httpx.ReadTimeout("local")
        if mode == "offline":
            raise httpx.ConnectError("local")
        content = (
            json.dumps(
                dict(
                    tool="abstain",
                    symbols=[],
                    direction="",
                    months=1,
                    day=today.isoformat(),
                )
            )
            if mode == "abstain"
            else "not JSON"
        )
        return dict(
            model=nse.LOCAL_MODEL,
            done=True,
            done_reason="stop",
            message={"content": content},
        ), {}

    with (
        patch.object(nse, "post", side_effect=respond) as post,
        patch.object(nse, "fetch") as fetch,
    ):
        assert client.post(path, json=dict(question="buy TCS")).status_code == 403
        post.assert_not_called()
        r = client.post(path, json=dict(question="market overview"))
        assert r.json()["abstained"] and r.json()["source_timestamp"] is None
        post.assert_awaited_once()
        fetch.assert_not_called()


def test_local_schema_grounds_tickers():
    assert (
        nse.local_schema("Top losers today", None)["properties"]["symbols"]["maxItems"]
        == 0
    )
    symbols = nse.local_schema("Compare TCS and INFY for 2 months", None)["properties"][
        "symbols"
    ]
    assert symbols["items"]["enum"] == ["INFY", "TCS"]
    assert nse.local_schema("price today", "TCS")["properties"]["symbols"]["items"][
        "enum"
    ] == ["TCS"]


def test_unknown_provider_closed(monkeypatch):
    from app.api import private

    monkeypatch.setattr(
        private, "identify", lambda req: setattr(req.state, "uid", "test-user")
    )
    monkeypatch.setenv("RESEARCH_CHAT_MODE", "nse")
    monkeypatch.setenv("RESEARCH_LLM_PROVIDER", "unknown")
    with patch.object(nse, "select") as select:
        assert (
            client.post(path, json={"question": "market overview"}).status_code == 503
        )
        select.assert_not_called()
