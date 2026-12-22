# MarketPrism AI

Read-only FastAPI research backend. All quotes, bars and scenarios are **DEMO**. No provider, broker or external account is connected.

Use Python 3.12. From the repository root run `docker compose up --build backend` or follow [local setup](backend/README.md). Check [readiness](http://127.0.0.1:8000/ready) and [daily indicators](http://127.0.0.1:8000/v1/securities/INDEMO000001/indicators).

See [deployment](DEPLOYMENT.md) for database setup and [security](SECURITY.md) before granting access.

## Scheduled DEMO replay

The optional worker runs once a minute against local PostgreSQL. It validates 134 synthetic bars across two listings, calculates daily indicators, checks eight forecast candidates and evaluates only exact completed horizons. The clock is fixed. Replays never manufacture a new price or outcome. The default API alone uses memory and does not start a schedule.

Follow [local database setup](DEPLOYMENT.md) first, then run `docker compose --profile db --profile automation up -d --build worker`. Inspect /v1/monitor/database and /v1/monitor/automation. Stop with `docker compose stop worker`. For a single pass run `python -m app.workers.schedule --once` from backend with the local database environment set.

[Six inactive n8n previews](backend/n8n) produce DEMO event metadata only. Run `node tests/workflows.mjs` from backend to exercise the preview code. No market or messaging integration is active. An empty provider selection or DEMO uses local fixtures. Any other selection requests live operation and fails closed until a licensed implementation passes review.
