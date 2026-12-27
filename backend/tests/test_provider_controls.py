from unittest.mock import patch

import pytest

isin = "INE002A01018"


def test_budget_ceiling(tmp_path, monkeypatch):
    from app.adapters.credit_budget import reserve

    monkeypatch.setenv("ADAPTION_BUDGET_DB", str(tmp_path / "budget.sqlite"))
    for field, n in (("REQUEST", 2), ("DAILY", 4), ("TOTAL", 6)):
        monkeypatch.setenv("ADAPTION_" + field + "_UNITS", str(n))
    reserve()
    reserve()
    with pytest.raises(PermissionError):
        reserve()


def test_preflight_offline(monkeypatch):
    from types import SimpleNamespace

    from app.workers import provider_preflight as probe

    monkeypatch.delenv("UPSTOX_ANALYTICS_TOKEN", raising=False)
    assert probe.check("NSE", isin) == "TOKEN_MISSING"
    with (
        patch.object(probe.os, "getenv", return_value="fixture"),
        patch.object(
            probe.upstox,
            "instruments",
            return_value=[SimpleNamespace(isin=isin, instrument_key="NSE_EQ|" + isin)],
        ),
        patch.object(
            probe.upstox,
            "read",
            side_effect=[
                dict(data_status="DELAYED", age_seconds=12),
                dict(data_status="HISTORICAL", candles=[{}]),
                dict(data_status="DELAYED", age_seconds=301),
            ],
        ),
    ):
        assert probe.check("NSE", isin) == "PASS"
        assert probe.check("NSE", isin) == "QUOTE_STALE"


def test_backfill_transport_normalization():
    from datetime import UTC, datetime

    from app.adapters.upstox_backfill import UpstoxBackfillAdapter

    stamp = datetime(2024, 1, 1, tzinfo=UTC)
    row = dict(timestamp=stamp, open=11, high=13, close=12, low=10, volume=5)
    adapter = UpstoxBackfillAdapter(license_reference="research-fixture")
    with (
        patch.object(adapter, "entitled", return_value=True),
        patch(
            "app.adapters.upstox.read",
            return_value=dict(
                data_status="HISTORICAL", received_timestamp=stamp, candles=[row]
            ),
        ),
    ):
        result = adapter.backfill_series(
            isin, "NSE", stamp.date(), stamp.date(), expected_days={stamp.date()}
        )
        assert not result["incomplete"] and result["quotes"][0].bar.close == 12
