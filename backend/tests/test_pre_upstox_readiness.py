"""Pre-Upstox final readiness tests (100% mocked, zero network or live activation)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.adapters.provider import Quote
from app.adapters.upstox_backfill import (
    UPSTOX_NOT_PROVIDED,
    UpstoxBackfillAdapter,
    plan_backfill_chunks,
)
from app.models.bar import Bar
from app.services.forecast_view import build_forecast_card
from app.services.post_upstox_pipeline import (
    POST_UPSTOX_STEPS,
    partial_publish_horizons,
    run_post_upstox_pipeline,
)


def _quote(isin, exchange, d, close=100.0):
    ts = datetime.combine(d, datetime.min.time(), UTC)
    return Quote(
        source="mock-upstox",
        source_timestamp=ts,
        received_timestamp=ts + timedelta(seconds=5),
        data_status="HISTORICAL",
        disclaimer="Mock fixture only.",
        isin=isin,
        exchange=exchange,
        interval="1D",
        bar=Bar(
            timestamp=ts,
            open=close,
            high=close + 1,
            low=close - 1,
            close=close,
            volume=1000,
        ),
    )


def test_upstox_backfill_disabled_by_default_and_chunking(monkeypatch):
    monkeypatch.delenv("UPSTOX_BACKFILL_ENABLED", raising=False)
    monkeypatch.delenv("UPSTOX_ANALYTICS_TOKEN", raising=False)
    adapter = UpstoxBackfillAdapter(license_reference="TEST-LIC-001")
    assert adapter.entitled("daily_eod") is False
    with pytest.raises(PermissionError):
        adapter.fetch_daily_chunk(
            "INE002A01018",
            "NSE",
            datetime(2024, 1, 1, tzinfo=UTC),
            datetime(2024, 1, 10, tzinfo=UTC),
        )

    chunks = plan_backfill_chunks(date(2023, 1, 1), date(2025, 1, 1), max_days=365)
    assert len(chunks) == 3
    assert chunks[0][0] == date(2023, 1, 1) and chunks[-1][1] == date(2025, 1, 1)
    assert all((b - a).days + 1 <= 365 for a, b in chunks)
    resumed = plan_backfill_chunks(
        date(2023, 1, 1), date(2025, 1, 1), max_days=365, resume_after=chunks[0][1]
    )
    assert resumed == chunks[1:]


def test_upstox_backfill_mock_resume_retry_and_dedup(tmp_path):
    calls = {"n": 0}
    waits = []

    def mock_fetch(isin, exchange, start, end):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("transient timeout")
        return [_quote(isin, exchange, start), _quote(isin, exchange, end)]

    adapter = UpstoxBackfillAdapter(
        license_reference="MOCK-RESEARCH",
        requests_per_second=10.0,
        fetcher=mock_fetch,
        wait=lambda s: waits.append(s),
    )
    ckpt = tmp_path / "upstox_ckpt.json"
    res1 = adapter.backfill_series(
        "INE002A01018",
        "NSE",
        date(2024, 1, 1),
        date(2024, 1, 5),
        checkpoint_path=ckpt,
        expected_days={date(2024, 1, i) for i in range(1, 6)},
    )
    assert res1["incomplete"]
    assert res1["chunks_fetched"] == 1 and res1["rows"] == 2
    assert res1["calendar"]["missing_sessions"] == [
        "2024-01-02",
        "2024-01-03",
        "2024-01-04",
    ]
    assert res1["missing_upstream_datasets"] == list(UPSTOX_NOT_PROVIDED)
    assert len(res1["sha256"]) == 64 and waits

    # Resuming after completion fetches zero extra chunks
    res2 = adapter.backfill_series(
        "INE002A01018",
        "NSE",
        date(2024, 1, 1),
        date(2024, 1, 5),
        checkpoint_path=ckpt,
    )
    assert res2["chunks_fetched"] == 0


def test_expected_return_vs_directional_probability_skew():
    # Asymmetric payoff: p(up)=0.60, avg_up=+1%, avg_down=-4% -> E[R] = -1.0% < 0!
    p_up = 0.60
    exp_ret = p_up * 0.01 + (1.0 - p_up) * (-0.04)
    assert p_up > 0.50 and exp_ret < 0.0
    card = build_forecast_card(
        isin="INE002A01018",
        exchange="NSE",
        horizon="5D",
        reference_price=1000.0,
        prediction_timestamp=date(2025, 1, 10),
        data_status="HISTORICAL",
        model_report={
            "abstained": False,
            "selected": "xgboost",
            "evidence": "HISTORICAL_ONLY",
            "probability_up": p_up,
            "expected_return": exp_ret,
            "downside": 0.05,
            "interval90": [-0.05, 0.03],
        },
    )
    assert card["probability_up"] == pytest.approx(0.60)
    assert card["probability_down"] == pytest.approx(0.40)
    assert card["expected_return_pct"] == pytest.approx(-1.0)
    assert card["expected_move_inr"] == pytest.approx(-10.0)


def test_partial_horizon_publication_and_22_step_orchestrator():
    assert len(POST_UPSTOX_STEPS) == 22
    pub = partial_publish_horizons(
        {
            "1D": {"abstained": False, "expected_return_pct": 0.4},
            "5D": {"abstained": False, "expected_return_pct": 1.1},
            "20D": {"abstained": True, "abstention_reasons": ["baseline_not_beaten"]},
            "60D": {
                "abstained": True,
                "abstention_reasons": ["insufficient_independent_origins"],
            },
            "5m": {"abstained": False},
        }
    )
    assert pub["published_horizons"] == ["1D", "5D"]
    assert pub["partial_publication"] is True
    assert "60D" in pub["withheld_horizons"]
    assert "5m" in pub["withheld_horizons"]

    handlers = {step: (lambda ctx, s=step: {"ok": s}) for step in POST_UPSTOX_STEPS}
    out = run_post_upstox_pipeline("NSE:INE002A01018", handlers, dry_run=True)
    assert out["status"] == "ok" and out["completed_steps"] == 22
    assert out["live_upstox_activated"] is False
    assert out["live_whatsapp_activated"] is False

    # Failure isolates cleanly and halts downstream steps
    bad = dict(
        handlers,
        data_quality_validation=lambda _: (_ for _ in ()).throw(ValueError("bad bar")),
    )
    fail_out = run_post_upstox_pipeline("NSE:INE002A01018", bad, dry_run=True)
    assert fail_out["status"] == "failed" and fail_out["failures"] == 1
    assert fail_out["completed_steps"] == 4
