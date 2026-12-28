from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.api import routes
from app.services import coverage


@pytest.mark.parametrize(
    "age,expected", [(None, "UNAVAILABLE"), (0, "HISTORICAL"), (4, "STALE")]
)
def test_archive_summary_uses_observed_dates(age, expected):
    today = date(2026, 12, 28)
    stamp = today - timedelta(days=age) if age is not None else None
    db = MagicMock()
    db.execute.return_value.fetchone.return_value = (
        1 if stamp else 0,
        1 if stamp else 0,
        None,
        0,
        stamp,
        stamp,
    )
    req = SimpleNamespace(state=SimpleNamespace(id="test", uid="test"))
    with (
        patch.object(coverage, "connection") as conn,
        patch.object(coverage, "today", return_value=today),
    ):
        conn.return_value.__enter__.return_value = db
        result = coverage.summary(req)
    assert result["data_status"] == expected
    assert result["source_timestamp"] == stamp
    assert result["abstained"] == (expected != "HISTORICAL")


def test_archive_directory_and_legacy_forecast_do_not_use_replay():
    req = SimpleNamespace(state=SimpleNamespace(id="test", uid="test"))
    with (
        patch.object(routes, "demo_mode", return_value=False),
        patch.object(
            coverage, "directory", return_value={"securities": []}
        ) as directory,
        patch.object(routes.store, "snapshot", side_effect=AssertionError("replay")),
    ):
        assert routes.securities(req)["securities"] == []
        directory.assert_called_once()
        result = routes.report(req, "INE000000000", "NSE", "1D", "english")
        assert result["data_status"] == "UNAVAILABLE"
        assert result["evidence"] == "INSUFFICIENT_EVIDENCE"
