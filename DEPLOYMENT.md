Build with `docker build -t prism backend` and run `docker run --rm -p 127.0.0.1:8000:8000 prism`. Verify /ready locally. Keep private pending licensing, regulatory review, access controls, model validation and backup restore tests.

## Existing Render service and private cutover

Keep the existing Vercel proxy and exact allowed origin. Use the current Render Docker service on main. The private pilot uses a distinct NOINHERIT login named `marketprism_render` with membership only in `marketprism_api`. The dedicated project already has this login and the optional [credit ledger](backend/app/db/adaption_budget.sql). Do not rerun DDL or seed the database.

1. Install the verified PostgreSQL CA as the Render secret file `root.crt`. Set `PGSSLROOTCERT=/etc/secrets/root.crt`. Use the restricted session-pooler URI on port 5432, matching `SUPABASE_URL`, `APP_ENV=production` and the protected `PRIVATE_USERS` JSON map of UUIDs to bearer digests. Keep the bearer itself out of Render, Git, logs and frontend builds. Never use the owner URI. Apply all settings together.
2. Start with `ADAPTION_ENABLED=false`. Set the protected key, `ADAPTION_MODEL=qwen4-35b-a3b`, `ADAPTION_BUDGET_DB=postgres`, `ADAPTION_REQUEST_UNITS=1`, `ADAPTION_DAILY_UNITS=10`, `ADAPTION_TOTAL_UNITS=100` and `EXPLANATION_LOCAL_ENABLED=false`. No secondary model. Do not attach a paid disk.
3. After deploy, check HTTPS health and readiness through Vercel and Render. Require `database=connected`. DEMO describes fixture provenance even when persistent. Confirm the anonymous private watchlist fails with 401 and the pilot gets 200 on watchlist, preferences and database monitoring. Never paste a bearer into a URL. The forecast API must abstain absent a qualified release.
4. Verify ledger access and remaining caps before setting `ADAPTION_ENABLED=true`. Each attempted hosted selection reserves one whole credit, conservatively, regardless of actual token price. Use the [provider guide](backend/ADAPTION.md). Disable the flag on errors. The operator must reconcile provider spend before resuming after any restore.
5. Include schema `marketprism_budget` in backups. Restore into a separate isolated database. Compare all reservation slots, verify permissions and reconcile later attempts before re-enabling. Never erase the ledger or fall back to ephemeral budget storage. If acceptance fails, keep inference disabled and restore the last known working configuration without rolling back user data.

## Local PostgreSQL
Use a local shell or secret manager to set POSTGRES_PASSWORD set to a fresh URL-safe random value and DATABASE_URL set to a PostgreSQL URI using that value, user postgres, host postgres, port 5432 and database prism. Never commit these settings. Credentials for this isolated local profile are unsuitable for hosted environments.

    docker compose --profile db up -d --wait postgres
    docker compose run --rm --build backend python -m app.db.store
    docker compose up -d --build backend

Without DATABASE_URL, replay runs entirely in memory with no durable predictions. With it, setup applies all migrations in app/db/store.py in a dedicated database and seeds synthetic fixtures only with APP_ENV=development on localhost, loopback or the Compose postgres host. Existing records are retained. A configured but unreachable database fails readiness. Check /health separately for process liveness.

## Verified hosted baseline
The original 17 tables lacked migration history. A fresh PostgreSQL reference built from the first six SQL files matched the hosted columns, constraints, indexes, triggers, functions, policies and RLS settings. Those six checksums were adopted as the baseline without repeating DDL. Monitoring migration 007 and internal RLS migration 008 were applied once in the same transaction as role setup. The resulting registry has eight entries. Checks covered 18 tables, 24 indexes, 12 validated foreign keys and all four forecast and outcome guards. Do not rerun runtime_roles.sql or bootstrap the baseline again. Unregistered installations require independent schema comparison.

From backend with the protected variables and trusted CA in place, use `python -m app.workers.schedule --once --hosted-demo` for one explicit hosted cycle. The hosted option requires --once and never enables a timer. It expects the pre-provisioned demo directory, uses the worker role and wraps data writes in a savepoint. Run `python -m app.workers.evaluate` for a standalone evaluation. Repeating the same minute returns duplicate. Later slots recheck the same frozen data without adding duplicate forecasts. Check /v1/monitor/automation promptly. Scheduled local operation remains separate.

## Dedicated Supabase project
1. Confirm the project owner and reference explicitly identify a dedicated MarketPrism environment. Do not use a shared or unrelated project. Stop if none exists. Project creation, billing changes and credential provisioning are outside this deployment.
2. Supply SUPABASE_URL and DATABASE_URL to the backend via the process environment, never command-line literals. Use the project's HTTPS URL and the matching direct database or session pool connection on port 5432. Session usernames must end with a dot and the project reference. The target check detects configuration mismatch, not project ownership. Never use a transaction pool endpoint. The SQL client enforces verify-full for hosted targets. Mount the CA at the standard libpq trust location or configure PGSSLROOTCERT. Leave SUPABASE_SERVICE_ROLE_KEY unset for SQL. It is reserved for a separately approved server-side integration and never substituted for a database password.
3. With a dedicated migration login and an empty project or a verified backup, run `python -m app.db.store` from backend. Repeat to confirm checksum stability. Run `python -c "from app.db.store import health; print(health())"` to check the schema without starting a worker. A successful check prints connected. Errors require investigation before applying additional SQL. Keep marketprism out of exposed schemas.
4. As the database administrator review app/db/runtime_roles.sql and execute it once in a single transaction on the dedicated project. It creates two NOLOGIN groups and fails on existing role names. Assign only marketprism_api to a restricted API login and only marketprism_worker to a separate worker login. Never run normal traffic as owner, service role, superuser or a role with BYPASSRLS. The bootstrap script is separate from the migration command. Explicitly check effective grants after restoring or updating the schema.
5. Set APP_ENV=production and PRIVATE_USERS before serving the API. Keep CORS_ORIGINS empty unless specific HTTPS origins are required. Check /v1/monitor/database with authentication. Hosted setup never automatically seeds, schedules replay or calls any external provider. The unseeded database should fail /ready while /health remains available. For a new hosted environment provision the verified synthetic security directory separately before the first replay.

## Evaluation
Run python -m app.workers.evaluate after new authorized synthetic observations are staged. The demo clock uses exact elapsed 5m, 15m, 24h or 168h horizons. The worker ignores missing closes and duplicate evaluations. The supplied replay stops at issuance so there are no default outcomes. GET /v1/accuracy?horizon=1D reports sample size, MAE in rupees and fractional range coverage when available. Directional accuracy stays null because the baseline predicts no movement. Real market evaluation requires a trading calendar and a separately reviewed source adapter.

## Pilot configuration
Use a dedicated database. The migration command takes a transaction lock and checks recorded SQL checksums. Add new migrations to the ordered list in store.MIGRATIONS. Never edit applied migrations. The dedicated hosted database contains only the replay data provisioned for this verification. No authorized market-data adapter has been provisioned.

Set PRIVATE_USERS and HOOK_USERS via runtime secrets as separate JSON objects mapping canonical lowercase UUIDs to SHA-256 hex digests of independently generated high-entropy bearer tokens (at least 32 random bytes each). Use the same UUID for a user and their dedicated n8n token. Never use user passwords. Rotate by replacing the digest and restarting. Supply the original token only over HTTPS in Authorization Bearer. Compose passes the two settings from the shell. Use one API worker with upstream request limits and TLS. Each process limits authenticated users to 60 requests/minute and webhook tokens to 10/minute. Health and readiness are public. Disable proxy access logging of headers and query strings.

Use a dedicated non-owner database role without BYPASSRLS. In addition to the read grants above, grant SELECT, INSERT and DELETE on watchlists, SELECT, INSERT and UPDATE on notification_preferences, SELECT and INSERT on delivery_events, INSERT on audit_events and USAGE on the audit identity sequence. Keep the schema private. Validate policies with a restricted role before provisioning users.

GET /v1/private/watchlist lists own items. PUT or DELETE /v1/private/watchlist/{isin} changes membership. PUT /v1/private/notifications accepts {"consent":true} or {"consent":false} for immediate opt-out. POST /v1/hooks/{event} accepts only an event_id UUID. Supported events are morning-market-summary, evening-market-summary, watchlist-event, forecast-update, news-event and prediction-evaluation-completed. Use a fresh UUID per event. Duplicate IDs are suppressed per user even after opt-out. All delivery records cost zero. No transport is enabled.

## Backup and recovery
Before migration, use a restricted backup service with access to every row. Supply credentials through a protected PostgreSQL service file. Run `pg_dump -Fc --schema=marketprism --schema=marketprism_coverage --schema=marketprism_quant --schema=marketprism_funds --file=prism.dump service=backup` outside the repository. Encrypt backups, restrict access and test restoration into an empty isolated database using `pg_restore --exit-on-error --no-owner --dbname=service=restore prism.dump`. Review grants and compare migration checksums, ledger counts and outcomes before switching traffic. Never restore over the active database.

## Worker operations
Keep APP_ENV set to development for local replay. Set the database connection in the process environment or Compose configuration. Local replay uses the same local database as the API. Rebuild both images and run the migration command after each upgrade before starting the worker. For local Python scheduling omit --once. Run a single scheduler under supervision. One PostgreSQL advisory lock prevents overlap, and one completed slot per UTC minute prevents duplicates. Provider reads retry transient failures three times after 0.25, 0.5 and 1 second. A 50-second child process timeout bounds scheduled runs. Failures log exception categories without payloads. Database outages and hard timeouts can only be logged to stderr. The next minute retries with idempotent keys.

The role bootstrap grants the API read access to migrations and worker_runs. The worker needs the documented forecast and evaluation privileges plus SELECT and INSERT on price_bars, demo_indicators and worker_runs. Keep the migration owner separate. Monitor /health for liveness, /ready for replay and migration integrity, /v1/reliability/status for candle problems, /v1/monitor/database for storage mode, and /v1/monitor/automation for the last completed slot. Alert on HTTP 503, ABSTAINED, UNAVAILABLE or stale (over three minutes). Worker timestamps use wall time. Source fields refer to the frozen replay.

## Daily backup schedule
Inventory the installed schemas before each run. The command includes core, archive, model and fund schemas. Compare the archive catalog with the inventory and reject omissions. Roles and external model files need separate backups. Schedule a single daily job at 02:00 UTC on the database maintenance host using a restricted service file and an encrypted backup volume outside Git. Use the following shell script with a scheduler such as cron (0 2 * * *). Protect the volume and service file with owner-only permissions.

```sh
set -eu
umask 077
dest="/encrypted/backups/prism-$(date -u +%Y%m%d).dump"
pg_dump --format=custom --schema=marketprism --schema=marketprism_coverage --schema=marketprism_quant --schema=marketprism_funds --file="$dest.partial" service=backup
pg_restore --list "$dest.partial" >/dev/null
mv "$dest.partial" "$dest"
```

Alert on failure or missing daily files. Retain 30 daily encrypted copies plus weekly off-host copies according to the pilot retention policy. Each month restore to a disposable database and verify ledger counts, migration checksums and role isolation. No backup host or scheduler has been provisioned.

## n8n previews
Import the six files individually into a private test workspace and keep them inactive. The morning and evening schedules are 09:00 and 16:00 Asia/Kolkata on weekdays, without holiday filtering. Other workflows accept subworkflow events. Each also supports manual preview. Pass an event_id and source_timestamp for stable preview keys. The output names a backend hook but makes no HTTP request. It is not a price, news or WhatsApp feed. A real connector would require separate authorization, a stable UUID, token scope, opt-in, approved templates and a reviewed spend policy.

## Restore acceptance and n8n import checks
Restore into an empty isolated target with matching NOLOGIN groups. For a different owner use --no-owner and review the restored ACLs. Where roles are unavailable use --no-acl and reapply reviewed grants before starting any API. Compare migration version/checksum pairs, counts of demo_predictions and demo_results, and the most recent worker slot with the backup manifest. Check the database monitor, readiness and reliability. Verify a repeated evaluation adds no rows for already evaluated predictions. A schema-only backup omits other application schemas, database roles and Supabase Auth.

Before import, run `node tests/workflows.mjs` from backend. Require six OK results. In a private n8n workspace use Import from File on each backend/n8n JSON. Keep the workflows inactive, leave credentials empty and use Manual only. Inspect Preview for DEMO, consent=false, sent=false, delivery_enabled=false and whatsapp_enabled=false. Repeated manual runs share the same per-event fallback key. Never attach send, HTTP or messaging nodes to these previews.

## Phase 3 manual rollout checklist

- **Additional migration**: After base migrations and `008_internal_rls.sql`, apply `backend/app/db/009_notifications.sql` once on a staging database first (adds RLS-protected `notification_profiles` and append-only `notification_receipts` with `spend_limit_inr = 0` and `live_delivered = false`).
- **Authorized historical data batch inspection**: Use `app.services.history_pipeline.scan_dataset_directory(...)` with a dedicated checkpoint JSON and explicit `source_label` / `license_note` before running `python -m app.workers.coverage` and `python -m app.workers.intelligence`. Re-running skips identical SHA-256 files and quarantines invalid rows without inserting synthetic records.
- **Orchestrator dry run**: From `backend`, run `python -m app.workers.cycle --dry-run` to inspect ordered research stages without writing to the database or activating delivery.
- **Phase 3 n8n blueprints**: Validate with `node tests/phase3_workflows.mjs` from `backend` (six OK results under `backend/n8n/phase3-specs/`). Keep all workflows inactive until explicit approval and secret configuration.
- **Mock WhatsApp / Kapso webhook testing**: Configure `WHATSAPP_VERIFY_TOKEN` only in backend secrets when verifying signed mock webhook payloads (`POST /v1/notifications/webhook/mock` checks HMAC-SHA256 via `X-Hub-Signature-256` or `X-Kapso-Signature`). Keep `delivery_enabled=false` and `whatsapp_enabled=false` until live provider approval and approved templates are in place.
- **Production checklist**:
  1. Confirm TLS, `APP_ENV=production`, `PRIVATE_USERS`, and `HOOK_USERS` are configured via secret manager.
  2. Back up PostgreSQL and verify restore into a disposable database before applying migrations.
  3. Confirm `ADAPTION_ENABLED=false`, `UPSTOX_ANALYTICS_TOKEN` unset (until final stage), and `QUANT_IMPORT_AUTHORIZED=false` outside explicit import windows.
  4. Verify `GET /health`, `GET /ready`, `GET /v1/reliability/status`, `GET /v1/monitor/database`, and `GET /v1/monitor/automation`.
  5. Confirm both GitHub Actions workflows (`Frontend` and `Backend`) pass on the target commit SHA.


## Release and recovery checks

1. Use an isolated staging restore with delivery and scheduling disabled. Verify the encrypted backup checksum and restore to a new empty database. Retain the source and last known good backup. Record recovery time and the newest recovered event.
2. Run the core migration command twice. Check migration digests, readiness, indexes, immutable triggers and both restricted roles. The optional notification tables remain outside the core checksum ledger.
3. After runtime roles and optional `009_notifications.sql` are present, apply `backend/app/db/notification_access.sql` in one transaction as the owner. Do not rerun the policy creation script on installed tables. Inspect existing grants, including inherited roles. Verify anonymous denial, no API phone access, profile isolation for two test users and immutable receipts. Check opt-out against both consent stores.
4. Verify HTTPS, allowed origins, short request limits and redacted logs. Probe health, readiness, database, automation and reliability endpoints. Stop on unexpected LIVE data, schema drift or missing isolation. Roll back the application release and use a validated restore target if recovery is necessary. Hosting requires separate approval.

## WhatsApp and n8n manual activation checklist

- Keep all 12 definitions inactive. Import privately and inspect manual previews without connection credentials. Confirm DEMO, false consent, sent and delivery flags, and zero spend.
- Before any future implementation, obtain explicit authorization, opt-in records, verified recipients, approved templates and a reviewed signing configuration. Keep provider secrets server-side. A dry-run consent flag does not authorize delivery.
- Require transactionally enforced per-user quotas and deduplication, retry limits, quiet hours, revocation, durable receipt audits and a tested global stop control. Current mock quota state is process-local. Do not activate from this release.

## Production change record and incident response

- Require a hosted HTTPS URL, named release owner, approved commit, tested restore, successful [staging record](HOSTED_VERIFICATION.md) and separate deployment authorization. Configure APP_ENV for production, server-only database and private identities, trusted CA and exact CORS origins. Remove staging approval variables. Disable external features by default. Use separate migration, API and worker logins.
- For a fresh authorized environment, install core migrations, then runtime roles once. For optional modules install coverage before research, NSE and intelligence, then releases after intelligence. Install funds separately. Install notification profiles before notification_access.sql. Review each optional schema against the installed version. Never reapply role bootstrap or mark mismatched checksums as accepted.
- Back up all installed schemas, including optional coverage, quant and funds schemas. The core-only example above does not cover extensions. Preserve role definitions separately under access controls. Rehearse recovery into a separate empty target with no outbound workers and compare the audit evidence before switching traffic.
- Monitor readiness failures, migration drift, authentication failures, rate limits, forecast age and unexpected delivery attempts. Use request IDs and aggregate counts. Exclude headers, user inputs and query strings.
- On isolation failure, unexplained LIVE output, secret exposure or delivery activity, restrict ingress and suspend affected workers. Preserve redacted evidence, notify the authorized incident owner and rotate affected credentials. Return to the prior compatible image. If data recovery is required, reconcile an isolated restore before approved cutover. Do not overwrite the source. Repeat the staging acceptance checks before reopening traffic.

### Release evidence before manual activation

- [ ] Confirm the intended commit is on main, all GitHub Actions jobs passed and the intercepted dashboard suite completed. Record the build identity and rollback image.
- [ ] Run the [staging restore and privilege review](HOSTED_VERIFICATION.md) with separate approval. Require a clean result, authorized two-user checks and a successful recovery drill before changing routing.
- [ ] Record separate decisions for hosting, real training, data feeds and messaging. None follows automatically from a green build.

### Messaging sign-off

**WhatsApp deferred.** Keep all workflows inactive, including when local previews succeed. Verify zero spend, disabled delivery, suppression after opt-out and per-user quotas. The mock retry limit allows at most three retries after the initial attempt. Verify one stable event key, a redacted failure result and no successful receipt after exhaustion. Real delivery still requires separate authorization and durable enforcement.

Record a separate approval for each workspace and delivery channel. In a private inactive import, compare all 12 definitions with the checked-in files. Verify that a duplicate preview retains its key, revocation blocks both consent stores, retries stop at the configured bound and the audit trail contains no payload or contact details. Mock caps and retries do not provide durable distributed delivery. Keep schedules and external delivery off until the controls above have been independently verified.

## Release holds for the private forecast API

- [ ] Hosting remains off. Complete [staging verification](HOSTED_VERIFICATION.md), isolated recovery and private authentication review before requesting deployment.
- [ ] Keep Upstox and other external feeds disabled pending the [provider checklist](UPSTOX_INTEGRATION_CHECKLIST.md). A successful forecast API test grants no feed permissions.
- [ ] Keep WhatsApp and n8n inactive. Require separate approval, consent and revocation tests, delivery caps and an authorized sandbox test before any activation decision.

## Mock notification checklist

1. Keep delivery and schedules off. Use a disposable local database and install the notification schema and restricted grants in the documented order. Do not supply real phone numbers or provider credentials.
2. Exercise authenticated `GET` and `PUT /v1/notifications/preferences` and `POST /v1/notifications/unsubscribe` using two isolated test identities. Confirm revocation and audit events. User input cannot grant phone verification.
3. Run `python -m pytest tests/test_phase3.py tests/test_notifications_db.py` from backend with a disposable test database. A preview requires consent, a verified fixture recipient, matching template and category, explicit membership for watchlist events, available daily IST quota and a zero cost.
4. Mock fan-out retries only timeouts and connection failures, with two retries by default and three maximum. Keep the same idempotency set across previews. Only a matching zero-cost mock receipt consumes quota. In-memory preview state is scoped to the caller and does not persist across restarts. Preview logs contain category, attempts and outcome counts only.
5. Run `node tests/workflows.mjs` and `node tests/phase3_workflows.mjs` from backend. Keep all twelve definitions inactive. The six delivery previews must retain false consent, sent, WhatsApp and delivery flags. No external provider is contacted.

## Database verification boundary

Follow [installation order and manual recovery](backend/DATABASE.md) before
testing any restored copy. Include optional schemas and restricted groups in
the inventory. The application opens connections per context with a four-second
connect timeout and five-second statement timeout. Use verify-full TLS and
port 5432 for approved direct or session pool connections. Do not use transaction
pooling. See [staging variables](HOSTED_VERIFICATION.md) for read-only checks.

Keep 010_kapso_sandbox.sql and its role local. [Sandbox configuration](backend/WHATSAPP.md)
is independent of deployment. Leave KAPSO_ENABLED=false and all delivery off.

## Static frontend handoff

Use the existing project. With repository root, [Vercel configuration](vercel.json) builds frontend/dist. With frontend as root, [the nested configuration](frontend/vercel.json) builds dist. Remove conflicting dashboard output overrides. Both use [same-origin rewrites](https://vercel.com/docs/routing/rewrites) for /v1 requests to the existing HTTPS Render service and disable API caching. No secrets belong in frontend settings.

Before public use, verify the Render domain belongs to this backend, confirm plan eligibility, HTTPS, bearer forwarding, unauthenticated rejection and cache behavior. Set CORS_ORIGINS to the exact approved HTTPS frontend origin for direct browser requests. Keep staging DB credentials on the server only and follow [hosted verification](HOSTED_VERIFICATION.md). Benchmark memory and latency on approved artifacts before enabling inference. Keep training on Kaggle. [Sleeping Render services](https://render.com/docs/free) cannot guarantee callbacks or scheduled jobs. Leave n8n and sending disabled until a persistent runtime and consent checks are approved.
## Production historical archive

The production API defaults to the imported archive. Synthetic replay is available only to the local test harness. A connected database with an empty archive can be ready for requests while market data remains unavailable.

Use the existing coverage worker with authorized exchange master and EOD files. Verify storage and serving rights for each source before import. The worker requires the actual master publication date. Import the master before its corresponding EOD files and check the archive cutoff and matched listing counts. Keep private Kaggle research artifacts outside the serving archive until rights and reliability gates pass.

Use the existing Render service and Vercel proxy. Verify connected readiness, authenticated archive reads and unavailable states after deployment. Keep Adaption disabled until the protected runtime settings and persistent credit ledger are confirmed. Keep the existing Upstox integration inactive pending its separate provider preflight.
