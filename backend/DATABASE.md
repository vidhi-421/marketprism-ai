# Database verification and recovery

## Installation order

Use an empty, isolated development database and the schema owner for installation.
For an existing database, inventory installed objects first. Do not replay one-time
scripts over existing objects or mark an unidentified schema as migrated.
All paths below are relative to app/db. The transaction boundary for each
one-time SQL script is the operator's responsibility.

| Order | Scripts | Contents |
|---|---|---|
| 1 | python -m app.db.store from backend | Core migrations in store.MIGRATIONS order. schema.sql, ledger.sql and 003 through 008. Re-entry verifies SHA-256 and pending migrations under a transaction advisory lock. Local DEMO mode also seeds fixtures. |
| 2 | runtime_roles.sql | Restricted NOLOGIN API and worker groups. Create only once per cluster. Review login memberships separately. |
| 3 | 009_notifications.sql then notification_access.sql | Scoped preferences, receipts and restricted profile grants. |
| 4 | 010_kapso_sandbox.sql | Optional local-only sandbox group, unique verified recipient, append-only event and status journal. No production installation. |
| 5 | coverage.sql then research.sql and nse.sql | Exchange master, daily OHLCV, disclosures including corporate actions, dated scans, source receipts and retrieval gate. |
| 6 | intelligence.sql then releases.sql | Matched daily factors, model registry, forecast outcomes and manual promotion or rollback history. |
| 7 | funds.sql | Optional fund snapshot archive. |

Steps 2 through 7 are operator-managed additions outside the core checksum ledger.
Record their file digests separately. Preserve existing SQL, data and grants on drift.
The optional sandbox schema requires a dedicated local login authorized to assume
marketprism_sandbox. Do not grant it to the API or worker groups.

## Evidence and access

- Securities link to exchange listings, OHLCV and feature snapshots. Forecasts
  reference snapshots. Outcomes reference forecasts. The DEMO ledger has a
  separate one-outcome-per-prediction key and a scoring trigger.
- Registry entries use series, origin, horizon and version. Outcomes and releases
  reference that composite key. Evaluation excludes other model versions.
  Model artifacts stay in the protected worker store. Restore them and check
  digests separately. Only the active, fresh release is eligible for the private API.
- Kaggle reports are separate research checkpoints. The API checks report
  identity and hashes without promoting a benchmark or copying raw data into SQL.
- Watchlists and consent use transaction-local user identity. The read-only
  price alert computes a threshold result on request. It creates no execution
  or delivery instruction. Hook events, consent profiles, mock receipts and the
  optional sandbox journal have independent idempotency and isolation checks.
- The read-only staging command checks the eight core migration checksums,
  RLS, selected policy expressions, role privileges, primary keys, expected
  foreign-key links, validated constraints, index readiness, named extension
  indexes and integrity triggers. A passing catalog check cannot establish
  data quality, deployment authorization or the presence of every optional feature.

## Connections and testing

Use protected DATABASE_URL and a separate loopback TEST_DATABASE_URL for tests.
Remove hosted settings from the test process. The app opens a psycopg connection
per context, reusing the active transaction for worker batches. It has no local
connection pool. Supported hosted targets use TLS verify-full and the matching
direct or session pool host on port 5432. Transaction pooling on 6543 is rejected.
Connect timeout is four seconds, statement timeout five seconds. Automatic
prepared statements are disabled. SQL failures return a generic database error.

Run the full suite from backend with python -m pytest -q in an isolated environment.
The session tests reuse a physical connection across transactions and check identity
reset, statement cancellation, recovery and sanitized errors. Session-pool routing
and TLS options use a connector spy. Actual hosted pooling is unverified.

## Manual recovery checklist

1. Freeze writes on the recovery copy. Confirm the target is empty, isolated and
   distinct from the source. Keep messaging, imports and schedules off.
2. Inventory installed schemas, core checksums, role definitions, policy grants,
   row counts by version and horizon, latest timestamps and external artifact hashes.
3. Verify the encrypted archive digest and pg_restore catalog. Recreate reviewed
   NOLOGIN roles on the isolated cluster before restoring grants. Never reset
   the source or use a destructive restore option.
4. Follow the [four-schema backup procedure](../DEPLOYMENT.md#daily-backup-schedule).
   Restore with exit-on-error and a separate owner. Do not rerun seed or migration
   commands as a substitute for checking the restored state.
5. Compare inventory and counts, run store.health and the restricted read-only
   catalog verifier, then exercise authorized test identities in isolation.
   Check denied cross-user reads and writes, duplicate event rejection, prediction
   expiry, rollback, outcome alignment and model digests.
6. Record elapsed recovery time and remaining data loss against the approved targets.
   Stop on any mismatch and retain both copies. Sign-off and any routing change
   are separate actions. No hosted cutover was attempted.
