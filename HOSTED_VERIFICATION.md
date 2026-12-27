# Staging verification and release record

## Research chat acceptance from addbd5b

**PASS** on isolated local PostgreSQL. An API-role fixture resolves a BSE code, withholds stale evidence and rejects a daily row received after the replay cutoff. The restore rehearsal matched 34 tables across four schemas. **HOSTED_VERIFICATION_BLOCKED** because MARKETPRISM_STAGING_REF and ALLOW_STAGING_VERIFICATION=true are absent. The dedicated production project was not used.

On separately approved staging, run the read-only verifier below first. Confirm bearer isolation and read-only archive access. A normal chat POST writes audit metadata. Keep it outside the read-only catalog rehearsal. Never issue a signed sandbox event or change consent during this check.

## Current verification boundary

**HOSTED_VERIFICATION_BLOCKED**. The staging guard declined access without a separately approved target. No external database was accessed. The disposable PostgreSQL rehearsal ran core migrations twice, generated DEMO observations, applied the optional schemas and restored four schemas to a second database. The restricted catalog checks and ordered content digests matched across 34 tables. This does not verify hosted authentication, storage recovery or staging privileges.

## Restricted session checks

The staging verifier now checks the database session login as well as the
effective API role. It requires a read-only transaction, TLS visible in
`pg_stat_ssl`, a non-privileged login with only API membership and no CREATE
on the four application schemas. Use the direct staging endpoint if a pooler
cannot preserve these guarantees. Do not relax the checks for a pooled login.
Policy role targets and permissive mode are checked along with expressions.
Local negative probes rejected an owner switching roles and a retargeted
watchlist policy. A successful hosted login remains untested.

For recovery, use the [manual runbook](backend/DATABASE.md#manual-recovery-checklist).
On disposable loopback DEMO copies named `prism_test` and `restored`, the
migration workflow runs `PYTHONPATH=. python tests/verify_demo_restore.py`
from backend. It compares per-table counts and ordered row digests, then
checks the catalog under the restricted API role on each copy. This helper
does not migrate or restore databases. Never aim it at staging or production.
Record recovery time, archive age and operator sign-off independently.

**HOSTED_VERIFICATION_BLOCKED** for this review. No separately approved staging project, API origin or hosted dashboard URL was supplied. No hosted database was queried. Earlier hosted results in deployment notes are historical.

## Before connecting

1. Obtain explicit permission for the staging audit and identify a separate, operator-owned staging project. Verify its reference independently in the project console. Never use the existing MarketPrism production target or another application's project. Record the permitted actions and expiry. Read access does not authorize writes.
2. Start a clean process without inherited production credentials. Supply the following only through protected environment settings. Never paste values into tickets, screenshots, command lines or Git.

| Setting | Required state |
|---|---|
| APP_ENV | staging |
| MARKETPRISM_STAGING_REF | Independently verified 20-character staging reference |
| SUPABASE_URL, DATABASE_URL | Matching project HTTPS origin and port 5432 direct or session pool connection. Use the restricted API login for the audit. |
| PGSSLROOTCERT | Approved CA file readable by the service. The SQL client enforces verify-full. |
| PRIVATE_USERS | Separate test UUIDs with distinct bearer digests. No access tokens in the mapping. |
| CORS_ORIGINS | Empty for same-origin or explicitly approved HTTPS origins without paths |
| MARKET_DATA_PROVIDER | demo |
| ALLOW_STAGING_VERIFICATION | Literal true for the approved read-only audit process only |

Leave the service-role key, provider credentials, hook configuration and real-training flags unset. Keep external explanations disabled. Do not point TEST_DATABASE_URL at staging. Pytest requires disposable loopback databases and intentionally tests schema drift.

## Database checks

- On a pre-provisioned staging copy, from backend run `python -m app.workers.verify_staging`. The command has no migration or seeding path. Exit 2 blocks unapproved configuration. Exit 1 means configuration, connection or audit failure. Stop and review privately. Exit 0 confirms only the catalog checks. Clear the approval flag immediately.
- The verifier checks core migration digests, indexes, immutable triggers, RLS, runtime role attributes, append-only grants, notification isolation predicates and restricted phone access. It requires the optional notification tables and grants. A PostgreSQL version that formats policy predicates differently requires manual review. Inspect inherited role memberships, schema usage, views and function privileges separately. Confirm no internal schema is exposed through the Data API.
- If staging requires provisioning, obtain separate write approval. Follow [deployment order](DEPLOYMENT.md), starting with an encrypted backup and a restore rehearsal in an empty isolated database. Never install an optional schema twice. Compare restored migration hashes, source counts, latest ledger timestamps and RLS. Run the read-only audit again with the API login.
- With two pre-provisioned synthetic identities and different watchlists, read `/v1/private/watchlist` and `/v1/notifications/preferences` in separate sessions. Compare with the expected fixtures. Neither response may contain the other identity's rows. Record only pass/fail and request IDs. Audit-generating API checks require approval for staging audit writes. An authorized reviewer should correlate each request ID with one scoped action and confirm that logs omit request bodies, tokens and financial fields.
- Confirm unauthenticated protected requests return 401 when private access is configured. In an isolated approved rate-limit window use a fresh test identity on a single replica. Request the read-only database monitor 60 times within one minute. The next request should return 429. Stop there and confirm recovery after 60 seconds. Do not load-test shared environments. Verify the distributed limit separately at ingress.
- Check `/health` for liveness and `/ready` for readiness. With authentication check `/v1/monitor/database`, `/v1/monitor/automation` and `/v1/reliability/status`. Expect connected, verified migrations, DEMO labels and delivery disabled. Treat missing seed data, stale results or a failed readiness check as a release blocker. Never start a worker merely to obtain a green check.

## Restore and privilege review

1. Confirm the restored database is a separate isolated staging target. Keep the API, worker and notification schedules disconnected during recovery. Restore the approved role definitions before database objects. Retain the failed target unchanged for investigation.
2. Compare migration checksums, the latest audit timestamp and per-table counts against the backup record. Use the restricted API login to rerun the verifier. It now checks table, ordered keys, sort direction and predicate for each monitoring index in migration 007. A matching name alone cannot pass. It also rejects inherited runtime roles, replication authority, schema creation, API access to audit rows and unauthorized contact-column privileges.
3. Review grants to login roles separately. Confirm phone and verification fields are inaccessible, two independent test identities see only their own fixtures and anonymous requests cannot read private routes. Check that the API can append an audit event for each authorized staging request without reading audit history. Only an authorized reviewer may inspect the audit records.
4. Repeat liveness, readiness and authenticated monitor checks. If anything differs, hold traffic, record redacted findings and revert routing to the last verified compatible environment after operator approval. Do not bypass the verifier by editing checksums or relaxing RLS.

## Hosted browser acceptance

Wait for the approved HTTPS dashboard URL and browser-test permission. Use an isolated browser profile with synthetic inputs. Avoid network exports, persistent login, screenshots containing identifiers and real profile details. Repeat each row at 375, 768 and 1440 CSS pixels. Check keyboard focus, readable tables and absence of page overflow.

| Screen | Expected evidence |
|---|---|
| Access and dashboard | Invalid login cannot read private data. Valid login shows the correct watchlist. Disconnect clears private views. |
| Listing and stock research | Verify exchange, ISIN, candle cutoff, source and status. Synthetic fixtures must always show DEMO. |
| ML and forecasts | Exercise 1D, 5D, 20D and 60D. Compare version, timestamp and metric horizon with the API. Withheld forecasts must have no direction or estimate. Check stale, REAL_DATA_PENDING and RESEARCH_ONLY separately. Replay hides current model results. |
| Risk and planning | Use synthetic scenarios. Check allocation caps, unavailable Kelly evidence, impact amounts, disclaimers and English/Hinglish copy. Do not enable external AI. |
| Mutual funds | Check scheme identity, plan, NAV date, missing-history abstention and comparisons. |
| Failure handling | Simulate slow, empty, 401, 429 and 503 responses in the isolated browser only. Verify clear loading, empty and error text, recovery on refresh and no stale cross-user content. |

Record commit, environment alias, viewport, screen, expected and observed result, timestamp and redacted request ID. Stop on isolation, freshness or provenance failure. Do not activate messaging, schedules, live providers or production hosting as part of verification.

## Forecast acceptance record

HOSTED_VERIFICATION_BLOCKED. The read-only verifier stopped before connecting
because staging authorization was absent. Record the restricted catalog result,
migration and index checks, RLS, two-user isolation evidence, authentication and
unauthorized privilege checks separately. On an approved isolated restore compare
per-version registry, outcome and release counts, timestamps and artifact digests
with the signed backup. Verify that an empty release returns no numerical fields.
The catalog verifier cannot prove restore success or hosted user isolation alone.

## Local rehearsal evidence

PASS on an isolated local cluster only. The restricted catalog checks ran
against both the source and restored copy with 34 tables across four schemas.
Checks include primary keys, expected references, validated constraints,
index readiness, RLS, grants and integrity triggers. Optional local sandbox
objects are checked when installed. Do not install them on staging.

Hosted session pooling, two authenticated users, backup recovery time and
hosted API behavior remain NOT TESTED. The verifier cannot prove restore
success or user isolation through the deployed API. Use the separate
[manual recovery checklist](backend/DATABASE.md#manual-recovery-checklist)
under independent authorization.
