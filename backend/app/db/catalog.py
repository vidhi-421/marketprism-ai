"""Read-only checks for the core schema and any installed archive extensions."""

SCHEMAS = (
    "marketprism",
    "marketprism_coverage",
    "marketprism_quant",
    "marketprism_funds",
)

# Child table, ordered child keys, referenced table, ordered parent keys.
CORE_LINKS = {
    ("exchange_listings", "isin", "securities", "isin"),
    ("price_bars", "isin,exchange", "exchange_listings", "isin,exchange"),
    ("evidence", "isin", "securities", "isin"),
    ("fundamentals", "isin", "securities", "isin"),
    ("fundamentals", "document", "evidence", "id"),
    ("feature_snapshots", "isin,exchange", "exchange_listings", "isin,exchange"),
    ("forecasts", "snapshot", "feature_snapshots", "id"),
    ("forecast_outcomes", "forecast_id", "forecasts", "id"),
    ("watchlists", "isin", "securities", "isin"),
    ("demo_predictions", "isin,exchange", "exchange_listings", "isin,exchange"),
    ("demo_results", "prediction_id", "demo_predictions", "id"),
    ("demo_indicators", "isin,exchange", "exchange_listings", "isin,exchange"),
}


def verify_storage(db):
    schemas = list(SCHEMAS)
    tables = db.execute(
        """
        select n.nspname,c.relname,c.relrowsecurity,
          exists(select from pg_constraint k where k.conrelid=c.oid and k.contype='p'),
          exists(select from pg_constraint k where k.conrelid=c.oid and not k.convalidated),
          exists(select from pg_index i where i.indrelid=c.oid and not (i.indisvalid and i.indisready))
        from pg_class c join pg_namespace n on c.relnamespace=n.oid
        where n.nspname::text=any(%s) and c.relkind in ('r','p')
    """,
        (schemas,),
    ).fetchall()
    installed = {}
    for schema, name, rls, primary, unvalidated, bad_index in tables:
        if not rls or not primary or unvalidated or bad_index:
            raise ValueError("Unprotected or invalid application table")
        installed.setdefault(schema, set()).add(name)
    coverage = installed.get("marketprism_coverage", set())
    if coverage and not {"listings", "instruments", "tags", "daily"} <= coverage:
        raise ValueError("Incomplete archive")
    for pair in ({"scans", "disclosures"}, {"nse_receipts", "nse_gate"}):
        if coverage & pair and not pair <= coverage:
            raise ValueError("Incomplete archive extension")
    quant = installed.get("marketprism_quant", set())
    if quant and (not coverage or "observations" not in quant):
        raise ValueError("Missing quant inputs")
    links = db.execute(
        """
        select n.nspname,c.relname,
          (select string_agg(a.attname,',' order by u.pos) from unnest(k.conkey)
           with ordinality u(num,pos) join pg_attribute a on a.attrelid=c.oid and a.attnum=u.num),
          p.relname,
          (select string_agg(a.attname,',' order by u.pos) from unnest(k.confkey)
           with ordinality u(num,pos) join pg_attribute a on a.attrelid=p.oid and a.attnum=u.num)
        from pg_constraint k join pg_class c on c.oid=k.conrelid
        join pg_class p on p.oid=k.confrelid and p.relnamespace=c.relnamespace
        join pg_namespace n on n.oid=c.relnamespace
        where n.nspname::text=any(%s) and k.contype='f' and k.convalidated
          and k.confdeltype='a' and k.confupdtype='a'
    """,
        (schemas,),
    ).fetchall()
    expected = {("marketprism", *link) for link in CORE_LINKS}
    if "scans" in coverage:
        expected.add(
            (
                "marketprism_coverage",
                "scans",
                "isin,exchange,day",
                "daily",
                "isin,exchange,day",
            )
        )
    if not expected.issubset(set(links)):
        raise ValueError("Foreign key drift")
    required = {
        "registry": "quant_recent",
        "releases": "quant_release_latest",
        "disclosures": "disclosures_latest",
        "kapso_events": "kapso_daily",
    }
    indexes = set(
        db.execute(
            """
        select n.nspname,t.relname,i.relname from pg_index x
        join pg_class i on x.indexrelid=i.oid join pg_class t on t.oid=x.indrelid
        join pg_namespace n on t.relnamespace=n.oid where n.nspname::text=any(%s)
    """,
            (schemas,),
        ).fetchall()
    )
    for schema, names in installed.items():
        for name in names & required.keys():
            if (schema, name, required[name]) not in indexes:
                raise ValueError("Missing extension index")
    if not db.execute("""select exists(select from pg_trigger where
        tgrelid='marketprism.demo_results'::regclass and tgname='score'
        and tgenabled in ('O','A') and tgfoid='marketprism.score_result()'::regprocedure)""").fetchone()[
        0
    ]:
        raise ValueError("Missing outcome scoring trigger")
    if "kapso_events" in installed["marketprism"]:
        verify_sandbox(db)


def verify_sandbox(db):
    if not db.execute("""
        select exists(select from pg_roles where rolname='marketprism_sandbox'
            and not (rolsuper or rolcanlogin or rolbypassrls or rolcreatedb or rolcreaterole or rolreplication)
            and not exists(select from pg_auth_members where member=pg_roles.oid))
        and exists(select from pg_trigger where tgrelid='marketprism.kapso_events'::regclass
          and tgname='immutable_kapso' and tgenabled in ('O','A')
          and tgfoid='marketprism.deny_change()'::regprocedure)
        and not exists(select from pg_roles where rolname in ('marketprism_api','marketprism_worker')
          and has_any_column_privilege(oid,'marketprism.kapso_events','SELECT,INSERT,UPDATE'))
        and not has_table_privilege('marketprism_sandbox','marketprism.kapso_events','UPDATE,DELETE,TRUNCATE')
        and not has_any_column_privilege('marketprism_sandbox','marketprism.kapso_events','UPDATE')
        and not has_column_privilege('marketprism_sandbox','marketprism.notification_profiles','phone_verified','INSERT,UPDATE')
        and (select count(*)=2 from pg_index where indisunique and indpred is not null
          and indexrelid in (to_regclass('marketprism.kapso_message'),to_regclass('marketprism.kapso_verified_recipient')))
    """).fetchone()[0]:
        raise ValueError("Sandbox privilege or integrity drift")
