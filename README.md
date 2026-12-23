# MarketPrism AI

Read-only FastAPI research backend. All quotes, bars and scenarios are **DEMO**. No market-data provider or messaging transport is connected.

Use Python 3.12. From the repository root run `docker compose up --build backend` or follow [local setup](backend/README.md). Check [readiness](http://127.0.0.1:8000/ready) and [daily indicators](http://127.0.0.1:8000/v1/securities/INDEMO000001/indicators).

See [deployment](DEPLOYMENT.md) for database setup and [security](SECURITY.md) before granting access.

## Scheduled DEMO replay

The optional worker runs once a minute against local PostgreSQL. It validates 134 synthetic bars across two listings, calculates daily indicators, checks eight forecast candidates and evaluates only exact completed horizons. The clock is fixed. Replays never manufacture a new price or outcome. The default API alone uses memory and does not start a schedule.

Follow [local database setup](DEPLOYMENT.md) first, then run `docker compose --profile db --profile automation up -d --build worker`. Inspect /v1/monitor/database and /v1/monitor/automation. Stop with `docker compose stop worker`. For a single pass run `python -m app.workers.schedule --once` from backend with the local database environment set.

[Six inactive n8n previews](backend/n8n) produce DEMO event metadata only. Run `node tests/workflows.mjs` from backend to exercise the preview code. No market or messaging integration is active. An empty provider selection or DEMO uses local fixtures. Any other selection requests live operation and fails closed until a licensed implementation passes review.

## Database and workflow verification
See [deployment and restore checks](DEPLOYMENT.md) and [secret handling](SECURITY.md). From backend run `pytest -q` with TEST_DATABASE_URL set only to an empty disposable local PostgreSQL database on an isolated cluster with role creation privileges. The integration test creates two NOLOGIN groups and deliberately tests schema drift. Discard that cluster after testing. Run `node tests/workflows.mjs` for all six inactive preview exports.

For DEMO checks inspect /health, /ready, /v1/monitor/database, /v1/monitor/automation and /v1/reliability/status. A connected database alone does not imply that market data is available. Live requests remain blocked pending a licensed adapter and verified permissions.

## Hosted database verification
The dedicated Supabase database passed client TLS and migration checks. Two one-shot DEMO runs retained 134 unique candles, two indicator rows and eight predictions. No outcomes were due. All five health and monitoring routes returned HTTP 200 through the local FastAPI test client backed by Supabase. No public deployment or recurring hosted schedule was started. The automation monitor reports stale more than three minutes after a one-shot run. See [deployment](DEPLOYMENT.md) for the replay procedure.
