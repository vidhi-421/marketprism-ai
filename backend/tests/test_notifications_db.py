"""PostgreSQL 16 integration test for 009_notifications.sql (rolled back cleanly).

Runs automatically in GitHub Actions CI where TEST_DATABASE_URL points to a
disposable loopback Postgres 16 container. Skips locally when unset.
"""

from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest


def test_notifications_migration_rls_and_immutability():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires disposable loopback TEST_DATABASE_URL")
    if not any(h in url for h in ("localhost", "127.0.0.1")):
        pytest.fail("Refusing non-loopback database for migration test")

    sql_path = Path(__file__).parents[1] / "app" / "db" / "009_notifications.sql"
    migration_sql = sql_path.read_text(encoding="utf-8")
    user_a = str(uuid4())
    user_b = str(uuid4())

    # Everything executes in one transaction and rolls back so test order never leaks state.
    with psycopg.connect(url, autocommit=False) as db:
        try:
            exists = db.execute("select to_regnamespace('marketprism')").fetchone()[0]
            if exists is None:
                db.execute("create schema marketprism")
                db.execute(
                    """create function marketprism.deny_change() returns trigger
                    language plpgsql as $$ begin raise exception 'immutable table'; end $$"""
                )
            db.execute(migration_sql)

            # Use a temporary non-superuser role so PostgreSQL actually enforces RLS.
            role = "prism_rls_probe_" + uuid4().hex[:8]
            db.execute(f"create role {role} nologin")
            db.execute(f"grant usage on schema marketprism to {role}")
            db.execute(
                f"grant select, insert, update, delete on marketprism.notification_profiles, marketprism.notification_receipts to {role}"
            )
            db.execute(f"set local role {role}")

            # User A creates profile and receipt
            db.execute("select set_config('marketprism.uid', %s, true)", (user_a,))
            db.execute(
                """insert into marketprism.notification_profiles
                (user_id, phone_e164, phone_verified, consent, language, categories)
                values (%s, '+919876543210', true, true, 'hinglish', '["morning_summary"]'::jsonb)""",
                (user_a,),
            )
            db.execute(
                """insert into marketprism.notification_receipts
                (user_id, event_id, template, language, status, receipt_id)
                values (%s, 'evt-1', 'morning_market_summary_v1', 'hinglish', 'mock_sent', 'mock-1')""",
                (user_a,),
            )

            # User B cannot read User A rows or spoof User A id
            db.execute("select set_config('marketprism.uid', %s, true)", (user_b,))
            assert (
                db.execute(
                    "select count(*) from marketprism.notification_profiles"
                ).fetchone()[0]
                == 0
            )
            assert (
                db.execute(
                    "select count(*) from marketprism.notification_receipts"
                ).fetchone()[0]
                == 0
            )
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                with db.transaction():
                    db.execute(
                        "insert into marketprism.notification_profiles (user_id) values (%s)",
                        (user_a,),
                    )

            # Spend cap and live_delivered SQL constraints reject unsafe rows
            with pytest.raises(psycopg.errors.CheckViolation):
                with db.transaction():
                    db.execute(
                        "insert into marketprism.notification_profiles (user_id, spend_limit_inr) values (%s, 10)",
                        (user_b,),
                    )
            with pytest.raises(psycopg.errors.CheckViolation):
                with db.transaction():
                    db.execute(
                        """insert into marketprism.notification_receipts
                        (user_id, event_id, template, language, status, live_delivered)
                        values (%s, 'evt-live', 'morning_market_summary_v1', 'english', 'mock_sent', true)""",
                        (user_b,),
                    )

            # User A duplicate receipt and immutability trigger
            db.execute("select set_config('marketprism.uid', %s, true)", (user_a,))
            with pytest.raises(psycopg.errors.UniqueViolation):
                with db.transaction():
                    db.execute(
                        """insert into marketprism.notification_receipts
                        (user_id, event_id, template, language, status)
                        values (%s, 'evt-1', 'morning_market_summary_v1', 'hinglish', 'mock_sent')""",
                        (user_a,),
                    )
            with pytest.raises(psycopg.errors.RaiseException):
                with db.transaction():
                    db.execute(
                        "update marketprism.notification_receipts set status='failed' where user_id=%s",
                        (user_a,),
                    )
            with pytest.raises(psycopg.errors.RaiseException):
                with db.transaction():
                    db.execute(
                        "delete from marketprism.notification_receipts where user_id=%s",
                        (user_a,),
                    )
        finally:
            db.rollback()

