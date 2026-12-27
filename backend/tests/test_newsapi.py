"""No external requests or real credentials."""

import os
from datetime import UTC, datetime, timedelta
from secrets import token_hex

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters import newsapi
from app.main import app
from app.services.fundamentals_intel import analyze_news_batch

NOW = datetime(2025, 5, 10, 14, tzinfo=UTC)
PATH = "/v1/desk/INE002A01018/news?exchange=NSE"


def test_cutoff_before_dedupe_and_scoring():
    def item(title, delta, delay=0):
        t = NOW + delta
        return dict(
            headline=title, published_at=t, received_at=t + timedelta(seconds=delay)
        )

    zero = timedelta()
    items = [
        item("Profit", timedelta(microseconds=1)),
        item("Profit", zero, 1),
        item("Profit!", zero),
        item("PROFIT", zero),
        item("Loss", timedelta(days=-7, microseconds=-1)),
        item("Neutral", timedelta(days=-7)),
        item("[Removed]", zero),
        dict(headline="Loss", published_at=NOW.replace(tzinfo=None)),
    ]
    result = analyze_news_batch(items, as_of=NOW)
    assert result["weighted_sentiment"] == pytest.approx(0.5)
    assert result["explanatory_only"] and len(result["items"]) == 2
    assert all(
        result[k] == 1
        for k in (
            "duplicates_removed",
            "future_items_blocked",
            "invalid_receipts_blocked",
            "stale_items_blocked",
        )
    )
    assert result == analyze_news_batch(items, as_of=NOW.astimezone())
    assert analyze_news_batch(items[4:5], as_of=NOW)["weighted_sentiment"] is None


def test_route_security(monkeypatch):
    monkeypatch.delenv("PRIVATE_USERS", raising=False)
    client = TestClient(app)
    assert client.get(PATH).status_code == 401


@pytest.fixture
def provider(monkeypatch):
    calls = []
    queue = []
    secret = token_hex()
    monkeypatch.setenv("NEWS_API_KEY", secret)
    monkeypatch.setenv("NEWS_API_ENABLED", "true")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setattr(newsapi.time, "sleep", lambda seconds: None)

    def handle(_, req):
        assert req.url.host == "newsapi.org" and req.url.path == "/v2/everything"
        assert secret not in str(req.url) and req.headers["X-Api-Key"] == secret
        calls.append(req.url.path)
        value = queue.pop(0)
        if value == "timeout":
            raise httpx.ReadTimeout("private failure")
        return httpx.Response(
            value,
            json=dict(
                status="ok",
                articles=[
                    dict(
                        title="Fixture profit",
                        source={"name": "Fixture"},
                        publishedAt=NOW.isoformat(),
                    ),
                    dict(
                        title="Future",
                        source={"name": "Fixture"},
                        publishedAt="2100-01-01T00:00:00Z",
                    ),
                    None,
                    {},
                ],
            ),
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    return newsapi.Headlines(), calls, queue


def test_cache_retry_redaction(provider, caplog, monkeypatch):
    adapter, calls, queue = provider
    caplog.set_level("DEBUG")
    secret = os.environ["NEWS_API_KEY"]
    queue.extend(["timeout", 200, 503, 503])
    articles, status = adapter.fetch("Fixture")
    assert status == "fetched" and len(articles) == 1
    assert adapter.fetch("Fixture") == (articles, "cached")
    assert len(calls) == 2
    adapter.cache["Fixture"] = (0, articles)
    assert adapter.fetch("Fixture") == ([], "unavailable")
    assert len(calls) == 4 and "private failure" not in caplog.text
    assert secret not in caplog.text and secret not in repr(articles)
    monkeypatch.delenv("NEWS_API_KEY")
    assert adapter.fetch("Fixture") == ([], "disabled")


def test_shared_budget(provider):
    adapter, calls, queue = provider
    queue.extend([200] * 5)
    for i in range(5):
        assert adapter.fetch("Fixture" + str(i))[1] == "fetched"
    assert adapter.fetch("Other") == ([], "rate_limited")
    assert len(calls) == 5


@pytest.mark.parametrize(
    "code,expected", [(401, "unavailable"), (429, "rate_limited"), (302, "unavailable")]
)
def test_no_retry_on_rejection(provider, code, expected):
    adapter, calls, queue = provider
    queue.append(code)
    assert adapter.fetch("Fixture") == ([], expected)
    if code == 429:
        assert adapter.fetch("Other") == ([], expected)
    assert len(calls) == 1


def test_disabled_and_invalid(provider, monkeypatch):
    adapter, calls, _ = provider
    monkeypatch.delenv("NEWS_API_ENABLED")
    assert adapter.fetch("Fixture") == ([], "disabled") and not calls
    with pytest.raises(ValueError):
        newsapi.parse_articles({"status": "ok", "articles": {}}, NOW)
