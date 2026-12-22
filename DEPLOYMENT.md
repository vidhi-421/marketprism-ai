Build with `docker build -t prism backend` and run `docker run --rm -p 127.0.0.1:8000:8000 prism`. Verify /ready locally. Keep private pending licensing, regulatory review, access controls, model validation and backup restore tests.

## Local PostgreSQL
Create an ignored root .env with POSTGRES_PASSWORD set to a fresh URL-safe random value and DATABASE_URL set to a PostgreSQL URI using that value, user postgres, host postgres, port 5432 and database prism. Never commit these settings. Credentials for this isolated local profile are unsuitable for hosted environments.

    docker compose --profile db up -d --wait postgres
    docker compose run --rm --build backend python -m app.db.store
    docker compose up -d --build backend

Without DATABASE_URL, replay runs entirely in memory with no durable predictions. With it, setup installs schema.sql and ledger.sql in a dedicated database and seeds synthetic fixtures only with APP_ENV=development on localhost, loopback or the Compose postgres host. Existing records are retained. A configured but unreachable database fails readiness. Check /health separately for process liveness.

## Hosted PostgreSQL or Supabase
Use a separate private demo database. Set APP_ENV=production, DATABASE_URL via secret management and PGSSLROOTCERT to the mounted CA file. Use a direct PostgreSQL connection or session pool endpoint with a matching certificate hostname. TLS certificate and host verification are required in this mode. Leave CORS_ORIGINS empty or list exact HTTPS origins separated by commas. Keep marketprism outside exposed API schemas.

Set PRIVATE_USERS as below before starting production. Run python -m app.db.store from backend once with a migration role. Use a separate runtime role with schema USAGE, SELECT on securities, exchange_listings, price_bars, demo_predictions and demo_results, INSERT on demo_predictions and USAGE on its identity sequence. Give the evaluation worker INSERT on demo_results separately. Keep DELETE, UPDATE and TRUNCATE revoked. Back up before migration and verify restore in isolation.

## Evaluation
Run python -m app.workers.evaluate after new authorized synthetic observations are staged. The demo clock uses exact elapsed 5m, 15m, 24h or 168h horizons. The worker ignores missing closes and duplicate evaluations. The supplied replay stops at issuance so there are no default outcomes. GET /v1/accuracy?horizon=1D reports sample size, MAE in rupees and fractional range coverage when available. Directional accuracy stays null because the baseline predicts no movement. Real market evaluation requires a trading calendar and a separately reviewed source adapter.

## Pilot configuration
Use a dedicated database. The migration command takes a transaction lock and checks recorded SQL checksums. Add new migrations to the ordered list in store.initialize. Never edit applied migrations. The hosted database is deliberately unseeded. Readiness will fail without the expected replay dataset. No authorized provider adapter has been provisioned. Use the local profile for this release.

Set PRIVATE_USERS and HOOK_USERS via runtime secrets as separate JSON objects mapping canonical lowercase UUIDs to SHA-256 hex digests of independently generated high-entropy bearer tokens (at least 32 random bytes each). Use the same UUID for a user and their dedicated n8n token. Never use user passwords. Rotate by replacing the digest and restarting. Supply the original token only over HTTPS in Authorization Bearer. Compose passes the two settings from the shell. Use one API worker with upstream request limits and TLS. Each process limits authenticated users to 60 requests/minute and webhook tokens to 10/minute. Health and readiness are public. Disable proxy access logging of headers and query strings.

Use a dedicated non-owner database role without BYPASSRLS. In addition to the read grants above, grant SELECT, INSERT and DELETE on watchlists, SELECT, INSERT and UPDATE on notification_preferences, SELECT and INSERT on delivery_events, INSERT on audit_events and USAGE on the audit identity sequence. Keep the schema private. Validate policies with a restricted role before provisioning users.

GET /v1/private/watchlist lists own items. PUT or DELETE /v1/private/watchlist/{isin} changes membership. PUT /v1/private/notifications accepts {"consent":true} or {"consent":false} for immediate opt-out. POST /v1/hooks/{event} accepts only an event_id UUID. Supported events are morning-market-summary, evening-market-summary, watchlist-event, forecast-update, news-event and prediction-evaluation-completed. Use a fresh UUID per event. Duplicate IDs are suppressed per user even after opt-out. All delivery records cost zero. No transport is enabled.

## Backup and recovery
Before migration, use a restricted backup service with access to every row. Supply credentials through a protected PostgreSQL service file. Run `pg_dump -Fc --schema=marketprism --file=prism.dump service=backup` outside the repository. Encrypt backups, restrict access and test restoration into an empty isolated database using `pg_restore --exit-on-error --no-owner --dbname=service=restore prism.dump`. Review grants and compare migration checksums, ledger counts and outcomes before switching traffic. Never restore over the active database.

## Worker operations
Keep APP_ENV set to development for local replay. Set the database connection in the process environment or Compose configuration. The single-pass worker requires the same local database as the API. Rebuild both images and run the migration command after each upgrade before starting the worker. For local Python scheduling omit --once. Run a single scheduler under supervision. One PostgreSQL advisory lock prevents overlap, and one completed slot per UTC minute prevents duplicates. Provider reads retry transient failures three times after 0.25, 0.5 and 1 second. A 50-second child process timeout bounds scheduled runs. Failures log exception categories without payloads. Database outages and hard timeouts can only be logged to stderr. The next minute retries with idempotent keys.

Grant the API read access to migrations and worker_runs. The worker needs the documented forecast and evaluation privileges plus SELECT and INSERT on price_bars, demo_indicators and worker_runs. Keep the migration owner separate. Monitor /health for liveness, /ready for replay and migration integrity, /v1/reliability/status for candle problems, /v1/monitor/database for storage mode, and /v1/monitor/automation for the last completed slot. Alert on HTTP 503, ABSTAINED, UNAVAILABLE or stale (over three minutes). Worker timestamps use wall time. Source fields refer to the frozen replay.

## Daily backup schedule
Schedule a single daily job at 02:00 UTC on the database maintenance host using a restricted service file and an encrypted backup volume outside Git. Use the following shell script with a scheduler such as cron (0 2 * * *). Protect the volume and service file with owner-only permissions.

```sh
set -eu
umask 077
dest="/encrypted/backups/prism-$(date -u +%Y%m%d).dump"
pg_dump --format=custom --schema=marketprism --file="$dest.partial" service=backup
pg_restore --list "$dest.partial" >/dev/null
mv "$dest.partial" "$dest"
```

Alert on failure or missing daily files. Retain 30 daily encrypted copies plus weekly off-host copies according to the pilot retention policy. Each month restore to a disposable database and verify ledger counts, migration checksums and role isolation. No backup host or scheduler has been provisioned.

## n8n previews
Import the six files individually into a private test workspace and keep them inactive. The morning and evening schedules are 09:00 and 16:00 Asia/Kolkata on weekdays, without holiday filtering. Other workflows accept subworkflow events. Each also supports manual preview. Pass an event_id and source_timestamp for stable preview keys. The output names a backend hook but makes no HTTP request. It is not a price, news or WhatsApp feed. A real connector would require separate authorization, a stable UUID, token scope, opt-in, approved templates and a reviewed spend policy.
