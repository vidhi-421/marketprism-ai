"""Explicitly approved staging audit. No migration, seed, scheduler or HTTP calls."""

import os
import re

from app.db.catalog import verify_storage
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


def verify_indexes(db):
    expected = {
        "worker_runs_latest": ("worker_runs", ["finished_at"], [3], None),
        "replay_bars_source_time": (
            "price_bars",
            ["source", "event_time"],
            [0, 3],
            "(adjusted = false)",
        ),
        "issued_by_model_horizon": (
            "demo_predictions",
            ["model_version", "horizon"],
            [0, 0],
            "(decision = 'issued'::text)",
        ),
    }
    # indoption 3 denotes DESC NULLS FIRST for the btree defaults in 007.
    indexes = db.execute(
        """
        select i.relname,t.relname,
          array(select pg_get_indexdef(i.oid,k,true) from generate_series(1,x.indnkeyatts) k),
          x.indoption::smallint[],pg_get_expr(x.indpred,t.oid)
        from pg_index x join pg_class i on i.oid=x.indexrelid
        join pg_class t on t.oid=x.indrelid join pg_am m on m.oid=i.relam
        where i.relnamespace='marketprism'::regnamespace and i.relname::text=any(%s)
          and x.indisvalid and x.indisready and m.amname='btree'
    """,
        (list(expected),),
    ).fetchall()
    if {
        name: (table, keys, options, predicate)
        for name, table, keys, options, predicate in indexes
    } != expected:
        raise ValueError("Monitoring index definition drift")


def verify_quant_ledger(db):
    """Inspect optional ledger metadata only. Never select observations or reports."""
    if not db.execute(
        "select to_regnamespace('marketprism_quant') is not null"
    ).fetchone()[0]:
        return
    rows = db.execute("""
        select c.relname, c.relrowsecurity,
            has_table_privilege('marketprism_api',c.oid,'SELECT'),
            has_any_column_privilege('marketprism_api',c.oid,'INSERT,UPDATE'),
            has_table_privilege('marketprism_worker',c.oid,'INSERT'),
            exists(select from pg_constraint k where k.conrelid=c.oid and k.contype='p'
                and k.convalidated and pg_get_constraintdef(k.oid)=case when c.relname='releases'
                    then 'PRIMARY KEY (id)' else 'PRIMARY KEY (series, origin, horizon, version)' end),
            exists(select from pg_constraint f where f.conrelid=c.oid and f.contype='f'
                and f.confrelid=to_regclass('marketprism_quant.registry') and f.convalidated
                and f.confdeltype='a' and f.confupdtype='a'
                and array(select a.attname::text from unnest(f.conkey) with ordinality u(num,pos)
                    join pg_attribute a on a.attrelid=f.conrelid and a.attnum=u.num order by pos)
                    = array['series','origin','horizon','version']
                and array(select a.attname::text from unnest(f.confkey) with ordinality u(num,pos)
                    join pg_attribute a on a.attrelid=f.confrelid and a.attnum=u.num order by pos)
                    = array['series','origin','horizon','version'])
        from pg_class c where c.relnamespace=to_regnamespace('marketprism_quant')
            and c.relkind='r' and c.relname in ('registry','outcomes','releases')
    """).fetchall()
    if not {"registry", "outcomes"}.issubset({row[0] for row in rows}):
        raise ValueError("Incomplete quant ledger")
    for name, rls, read, write, append, primary, linked in rows:
        if not (
            rls
            and read
            and not write
            and append
            and primary
            and (name == "registry" or linked)
        ):
            raise ValueError("Quant ledger integrity drift")


def verify_staging_login(db):
    """A privileged login can SET ROLE too. Check the original staging identity."""
    if not db.execute("""
        select current_setting('transaction_read_only') = 'on'
        and current_user = 'marketprism_api'
        and exists (select from pg_stat_ssl where pid=pg_backend_pid() and ssl)
        and exists (
            select from pg_roles u
            where u.rolname=session_user and u.rolcanlogin
              and not (u.rolsuper or u.rolbypassrls or u.rolcreaterole
                       or u.rolcreatedb or u.rolreplication)
              and pg_has_role(u.oid,'marketprism_api','MEMBER')
              and not exists (
                  select from pg_roles r where r.oid<>u.oid
                  and r.rolname<>'marketprism_api'
                  and pg_has_role(u.oid,r.oid,'MEMBER'))
              and not exists (
                  select from pg_namespace n
                  where n.nspname in ('marketprism','marketprism_quant','marketprism_coverage','marketprism_funds')
                  and (n.nspowner=u.oid or has_schema_privilege(u.oid,n.oid,'CREATE')))
        )
    """).fetchone()[0]:
        raise ValueError("Unsafe staging session")


def verify_catalog(db):
    from app.db.store import verify

    if db.execute("show transaction_read_only").fetchone()[0] != "on":
        raise ValueError("Read-only transaction required")
    if db.execute("select current_user").fetchone()[0] != "marketprism_api":
        raise ValueError("Restricted API role required")
    verify(db)
    verify_indexes(db)
    verify_quant_ledger(db)
    verify_storage(db)
    if db.execute("""
        select exists(select from pg_auth_members m join pg_roles r on m.member=r.oid
            where r.rolname in ('marketprism_api','marketprism_worker'))
        or exists(select from pg_roles r cross join pg_namespace n
            where r.rolname in ('marketprism_api','marketprism_worker','anon','authenticated')
            and n.nspname in ('marketprism','marketprism_quant','marketprism_coverage','marketprism_funds')
            and has_schema_privilege(r.oid,n.oid,'CREATE'))
    """).fetchone()[0]:
        raise ValueError("Excess runtime privileges")
    roles = db.execute("""
        select rolname from pg_roles
        where rolname in ('marketprism_api','marketprism_worker')
        and not (rolreplication or rolcanlogin or rolsuper or rolbypassrls or rolcreaterole or rolcreatedb)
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
              (has_table_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
               or has_any_column_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,REFERENCES'))) or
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
    if db.execute(
        "select to_regclass('marketprism.kapso_events') is not null"
    ).fetchone()[0]:
        required["kapso_events"] = "own_kapso_events"
    policies = db.execute(
        """
        select c.relname,p.polname,p.polcmd,pg_get_expr(p.polqual,c.oid),pg_get_expr(p.polwithcheck,c.oid),
            p.polpermissive and p.polroles = case when c.relname='kapso_events'
                then array[(select oid from pg_roles where rolname='marketprism_sandbox')]
                else array[0::oid] end
        from pg_class c join pg_policy p on p.polrelid=c.oid
        where c.relnamespace='marketprism'::regnamespace and c.relforcerowsecurity
        and c.relname::text=any(%s)
    """,
        (list(required),),
    ).fetchall()
    # Fail closed on policy rewrites, including same-name USING(true).
    own = "(user_id = (NULLIF(current_setting('marketprism.uid'::text, true), ''::text))::uuid)"
    if set(policies) != {
        (table, name, "*", own, own, True) for table, name in required.items()
    }:
        raise ValueError("Missing or unexpected isolation policy")
    if not db.execute("""
        select has_column_privilege('marketprism_api','marketprism.notification_profiles','consent','UPDATE')
        and not has_column_privilege('marketprism_api','marketprism.notification_profiles','phone_e164','SELECT')
        and not has_any_column_privilege('marketprism_worker','marketprism.watchlists','SELECT')
        and not has_column_privilege('marketprism_api','marketprism.notification_profiles','phone_verified','SELECT,INSERT,UPDATE')
        and not has_column_privilege('marketprism_api','marketprism.notification_profiles','phone_e164','INSERT,UPDATE')
        and has_table_privilege('marketprism_api','marketprism.audit_events','INSERT')
        and not has_any_column_privilege('marketprism_api','marketprism.audit_events','SELECT')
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
            verify_staging_login(db)
            verify_catalog(db)
    except Exception:
        print("STAGING_CHECK_FAILED")
        return 1
    print("STAGING_CATALOG_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
