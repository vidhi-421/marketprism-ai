"""Explicitly approved staging audit. No migration, seed, scheduler or HTTP calls."""

import os
import re

from app.db.target import target


def approved_target() -> bool:
    ref = os.getenv("MARKETPRISM_STAGING_REF", "")
    return bool(
        os.getenv("APP_ENV") == "staging"
        and os.getenv("ALLOW_STAGING_VERIFICATION") == "true"
        and re.fullmatch("[a-z0-9]{20}", ref)
        and ref != "jfqtnyhptkoltrywiqvo"
        and os.getenv("SUPABASE_URL") == f"https://{ref}.supabase.co"
        and not os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        and target() == "supabase"
    )


def verify_catalog(db):
    from app.db.store import verify

    if db.execute("show transaction_read_only").fetchone()[0] != "on":
        raise ValueError("Read-only transaction required")
    if db.execute("select current_user").fetchone()[0] != "marketprism_api":
        raise ValueError("Restricted API role required")
    verify(db)
    roles = db.execute("""
        select rolname from pg_roles
        where rolname in ('marketprism_api','marketprism_worker')
        and not (rolcanlogin or rolsuper or rolbypassrls or rolcreaterole or rolcreatedb)
    """).fetchall()
    if len(roles) != 2:
        raise ValueError("Runtime role drift")
    if db.execute("""
        select exists (
          select from pg_roles r cross join pg_class c
          join pg_namespace n on n.oid=c.relnamespace
          where n.nspname in ('marketprism','marketprism_quant','marketprism_coverage','marketprism_funds')
          and c.relkind in ('r','p') and (
            not c.relrowsecurity or
            (r.rolname in ('anon','authenticated') and
              (has_table_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE')
               or has_any_column_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE'))) or
            (r.rolname in ('marketprism_api','marketprism_worker')
              and c.relname in ('forecasts','forecast_outcomes','demo_predictions','demo_results',
                  'audit_events','delivery_events','notification_receipts','registry','outcomes','releases')
              and (has_table_privilege(r.oid,c.oid,'UPDATE,DELETE,TRUNCATE')
                   or has_any_column_privilege(r.oid,c.oid,'UPDATE')))
          ))
    """).fetchone()[0]:
        raise ValueError("Unsafe table access")
    required = {
        "watchlists": "own_watchlist",
        "notification_preferences": "own_preferences",
        "delivery_events": "own_delivery",
        "notification_profiles": "own_notification_profile",
        "notification_receipts": "own_notification_receipt",
    }
    policies = db.execute(
        """
        select c.relname,p.polname,p.polcmd,pg_get_expr(p.polqual,c.oid),pg_get_expr(p.polwithcheck,c.oid)
        from pg_class c join pg_policy p on p.polrelid=c.oid
        where c.relnamespace='marketprism'::regnamespace and c.relforcerowsecurity
        and c.relname::text=any(%s)
    """,
        (list(required),),
    ).fetchall()
    # Fail closed on policy rewrites, including same-name USING(true).
    own = "(user_id = (NULLIF(current_setting('marketprism.uid'::text, true), ''::text))::uuid)"
    if set(policies) != {
        (table, name, "*", own, own) for table, name in required.items()
    }:
        raise ValueError("Missing or unexpected isolation policy")
    if not db.execute("""
        select has_column_privilege('marketprism_api','marketprism.notification_profiles','consent','UPDATE')
        and not has_column_privilege('marketprism_api','marketprism.notification_profiles','phone_e164','SELECT')
        and not has_table_privilege('marketprism_worker','marketprism.watchlists','SELECT')
        and exists (select from pg_trigger where tgrelid='marketprism.notification_receipts'::regclass
          and tgname='immutable_receipts' and tgenabled in ('O','A')
          and tgfoid='marketprism.deny_change()'::regprocedure)
    """).fetchone()[0]:
        raise ValueError("Notification protection drift")


def main() -> int:
    try:
        if not approved_target():
            print("HOSTED_VERIFICATION_BLOCKED")
            return 2
        from app.db.store import connection

        with connection() as db:
            db.execute("set transaction read only")
            verify_catalog(db)
    except Exception:
        print("STAGING_CHECK_FAILED")
        return 1
    print("STAGING_CATALOG_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
