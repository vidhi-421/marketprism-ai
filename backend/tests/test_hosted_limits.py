import os
from contextlib import nullcontext
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import psycopg
import pytest

from app.adapters import credit_budget, explanations
from app.api import process_preview as preview
from app.config import validate_environment
from app.db import store
from app.services.explanations import annotate
from app.services.notifications import NotificationPreference


def test_render_rejects_owner_and_public_runtime(monkeypatch):
    import json
    from secrets import token_hex
    from uuid import uuid4

    ref = "jfqtnyhptkoltrywiqvo"
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "marketprism-ai.onrender.com")
    monkeypatch.setenv("SUPABASE_URL", f"https://{ref}.supabase.co")
    host = f".{ref}@example.pooler.supabase.com:5432/postgres"
    monkeypatch.setenv("DATABASE_URL", "postgresql://marketprism_render" + host)
    with pytest.raises(ValueError):
        validate_environment()
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("PRIVATE_USERS", json.dumps({str(uuid4()): token_hex(32)}))
    validate_environment()
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres" + host)
    with pytest.raises(ValueError):
        validate_environment()


@pytest.fixture
def hosted(monkeypatch):
    for key, value in {
        "BUDGET_DB": "postgres",
        "REQUEST_UNITS": "1",
        "DAILY_UNITS": "10",
        "TOTAL_UNITS": "100",
        "MODEL": "qwen4-35b-a3b",
        "ENABLED": "true",
    }.items():
        monkeypatch.setenv("ADAPTION_" + key, value)
    monkeypatch.setattr(explanations, "_choices", {})
    original = explanations.getenv
    monkeypatch.setattr(
        explanations,
        "getenv",
        lambda name, *args: (
            "present" if name == "ADAPTION_API_KEY" else original(name, *args)
        ),
    )
    return SimpleNamespace(
        state=SimpleNamespace(uid="pilot"), query_params={"explain": "true"}
    )


@pytest.mark.parametrize(
    "field,value", [("REQUEST", "2"), ("DAILY", "11"), ("TOTAL", "101"), ("DAILY", "0")]
)
def test_refuse_excess_limits(hosted, monkeypatch, field, value):
    monkeypatch.setenv("ADAPTION_" + field + "_UNITS", value)
    with pytest.raises(ValueError):
        credit_budget.reserve()


def test_unavailable_no_model_substitution(hosted):
    with patch.object(
        explanations, "post", side_effect=httpx.ConnectTimeout("timeout")
    ) as post:
        for status in ("DEMO", "HYPOTHETICAL", "UNAVAILABLE"):
            note = annotate(
                hosted, "risk", dict(data_status=status, source_timestamp=date.today())
            )["explanation"]
            assert note["provider"] == "UNAVAILABLE"
        post.assert_not_called()
        note = annotate(
            hosted,
            "risk",
            dict(data_status="HISTORICAL", source_timestamp=date.today()),
        )["explanation"]
        assert note["provider"] == "UNAVAILABLE" and note["abstained"]
        assert post.call_count == 1


def test_postgres_reservation_limits(hosted, monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires disposable loopback PostgreSQL")
    monkeypatch.setenv("DATABASE_URL", url)
    assert store.local_demo()
    root = Path(store.__file__).parent
    with psycopg.connect(url) as db:
        try:
            store.migrate(db)
            for name in ("runtime_roles", "adaption_budget"):
                db.execute((root / (name + ".sql")).read_text())
            db.execute("set local role marketprism_api")
            monkeypatch.setattr(store, "connection", lambda: nullcontext(db))
            for _ in range(10):
                credit_budget.reserve()
            with pytest.raises(PermissionError):
                credit_budget.reserve()
            assert db.execute(
                "select count(*) from marketprism_budget.reservations"
            ).fetchone() == (10,)
            with pytest.raises(psycopg.errors.InsufficientPrivilege), db.transaction():
                db.execute("delete from marketprism_budget.reservations")
            db.execute("reset role")
            db.execute("""insert into marketprism_budget.reservations(slot,day_slot,utc_day)
                select i,1,current_date-i from generate_series(11,100) i""")
            db.execute("set local role marketprism_api")
            with pytest.raises(PermissionError):
                credit_budget.reserve()
        finally:
            db.rollback()


@pytest.mark.parametrize(
    "kind,category",
    [
        ("change", "forecast_revision"),
        ("risk", "watchlist"),
        ("morning_summary", "morning_summary"),
        ("evening_summary", "evening_summary"),
        ("weekly_report", "weekly_report"),
    ],
)
def test_process_never_dispatches_live(kind, category):
    isin = "INE002A01018" if kind in ("change", "risk") else None
    req = SimpleNamespace(state=SimpleNamespace(uid="pilot"))
    pref = NotificationPreference(
        user_id="pilot",
        categories=[category],
        consent=True,
        phone_verified=True,
        phone_e164="+919999999999",
        quiet_start_ist="00:00",
        quiet_end_ist="00:00",
    )
    spec = preview.Preview(kind=kind, isin=isin)
    with (
        patch.object(preview, "connection"),
        patch.object(preview.sandbox, "_require_local"),
        patch.object(preview.sandbox, "_profile", return_value=pref),
        patch.object(preview.sandbox, "_used", return_value=0),
        patch.object(preview.private, "watchlist", return_value={"items": [isin]}),
        patch.object(
            preview, "compose", return_value=("unique", category, "fixture only")
        ),
        patch.object(
            preview.sandbox, "_record", side_effect=[True, True, False]
        ) as record,
        patch.object(preview.sandbox.kapso, "provider") as provider,
    ):
        result = preview.process_mock(req, spec)
        assert (
            result["status"] == "mock_sent"
            and not result["sent"]
            and not result["delivery_enabled"]
        )
        assert [c.args[-1] for c in record.call_args_list] == ["reserved", "mock_sent"]
        assert preview.process_mock(req, spec)["status"] == "duplicate"
        assert "fixture only" not in str(record.call_args_list)
        pref.consent = False
        assert preview.process_mock(req, spec)["status"] == "blocked_recipient"
        provider.assert_not_called()
