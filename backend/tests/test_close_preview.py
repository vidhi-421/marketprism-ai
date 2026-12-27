from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

from app.adapters.upstox_backfill import UpstoxBackfillAdapter
from app.api import process_preview as p
from app.services.notifications import NotificationPreference
from app.workers import intelligence


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "kaggle"))
    import close_report
    import package_close
    import raw_close

    return raw_close, package_close, close_report


def test_lag_and_gaps(modules):
    raw, _, _ = modules
    data = np.arange(100.0, 180.0)
    x, price = raw.design(data)
    data[50:] *= 2
    assert price[0] == 150 and np.allclose(x[0], raw.design(data)[0][0])
    assert x[0, 0] == pytest.approx(149 / 148 - 1)
    dates = pd.date_range("2024-01-01", periods=6)
    group = pd.DataFrame(
        dict(
            DATE=dates,
            SEGMENT=["a"] * 4 + ["b"] * 2,
            CLOSE_RAW=[12, 12, None, 12, 12, 6],
        )
    )
    assert list(map(len, raw.runs(group, dates))) == [2, 1, 1, 1]
    with pytest.raises(ValueError):
        raw.runs(pd.concat([group, group]), dates)


def test_package_approval(modules, monkeypatch):
    _, package, report = modules
    for flag in package.FLAGS:
        monkeypatch.setenv(flag, "true")
    compile(package.bundle(), "panel.py", "exec")
    with pytest.raises(PermissionError):
        report.checkpoint(b"{}", "invalid")
    for flag in package.FLAGS:
        monkeypatch.delenv(flag)
        with pytest.raises(PermissionError):
            package.bundle()
        monkeypatch.setenv(flag, "true")


def test_weighted_metrics(modules):
    _, _, report = modules
    row = dict.fromkeys(
        [
            "accuracy",
            "balanced_accuracy",
            "precision",
            "recall",
            "f1",
            "mae",
            "brier",
            "ece",
            "mce",
            "coverage",
            "width",
        ],
        0.5,
    )
    row["confidence_screen"] = {"accepted": 1}
    stats = report.combine([dict(row, n=1, rmse=1), dict(row, n=3, rmse=0, accuracy=1)])
    assert (
        stats["rmse"] == 0.5
        and stats["accuracy"] == 0.875
        and stats["screen_abstention"] == 0.5
    )


def test_confirmation_no_network():
    day = intelligence.today() - timedelta(days=1)
    q = SimpleNamespace(
        source_timestamp=datetime.combine(day, datetime.min.time(), p.IST),
        bar=SimpleNamespace(open=1, low=1, high=2, close=1, volume=10),
    )
    records = [(day, vars(q.bar).copy(), {})]
    with patch.object(
        UpstoxBackfillAdapter,
        "backfill_series",
        return_value={"incomplete": False, "quotes": [q]},
    ):
        intelligence.confirm_archive("NSE:INE002A01018", records)
        q.bar.close = 2
        with pytest.raises(ValueError, match="OHLCV"):
            intelligence.confirm_archive("NSE:INE002A01018", records)


@pytest.mark.parametrize(
    "kind", ["morning_summary", "evening_summary", "weekly_report"]
)
def test_summary_gates(kind):
    spec = p.Preview(kind=kind)
    req = SimpleNamespace(state=SimpleNamespace(uid="a"))
    pref = NotificationPreference(
        user_id="a",
        categories=[kind],
        language="hinglish",
        phone_e164="+919999999999",
        phone_verified=True,
        quiet_start_ist="00:00",
        quiet_end_ist="00:00",
    )
    summary = dict(
        day="2025-04-02",
        prior="2025-04-01",
        advances=7,
        declines=4,
        unchanged=1,
        excluded=2,
    )
    with (
        patch.object(p, "connection"),
        patch.object(p.sandbox, "_require_local"),
        patch.object(p.sandbox, "_profile", return_value=pref),
        patch.object(p.sandbox, "_used", return_value=0) as count,
        patch.object(p, "breadth", return_value=summary) as read,
    ):
        assert p.preview(req, spec)["status"] == "blocked_recipient"
        read.assert_not_called()
        pref.consent = True
        result = p.preview(req, spec)
        assert (
            result["status"] == "preview_only"
            and not result["sent"]
            and "7 badhe" in result["body"]
        )
        assert result == p.preview(req, spec)
        assert read.call_args.args[1] == (kind == "weekly_report")
        count.return_value = pref.daily_cap
        assert p.preview(req, spec)["status"] == "blocked_daily_cap"


def test_crossing_only():
    spec = p.Preview(kind="price", isin="INE002A01018", level=42)
    data = dict(
        abstained=False,
        source_timestamp="2025-01-01",
        source="NSE",
        data_status="HISTORICAL",
        crossing=None,
    )
    with patch.object(p.desk, "alert", return_value=data):
        assert not p.compose(None, spec, None, False)
        data["crossing"] = "above"
        assert "above" in p.compose(None, spec, None, False)[2]
        data["abstained"] = True
        assert not p.compose(None, spec, None, False)
