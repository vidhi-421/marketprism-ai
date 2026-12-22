Build with `docker build -t prism backend` and run `docker run --rm -p 127.0.0.1:8000:8000 prism`. Verify /ready locally. Keep private pending licensing, regulatory review, access controls, model validation and backup restore tests.

## Local PostgreSQL
Create an ignored root .env with POSTGRES_PASSWORD set to a fresh URL-safe random value and DATABASE_URL set to a PostgreSQL URI using that value, user postgres, host postgres, port 5432 and database prism. Never commit these settings. Credentials for this isolated local profile are unsuitable for hosted environments.

    docker compose --profile db up -d --wait postgres
    docker compose run --rm --build backend python -m app.db.store
    docker compose up -d --build backend

Without DATABASE_URL, replay runs entirely in memory with no durable predictions. With it, setup installs schema.sql and ledger.sql in a dedicated database and seeds only synthetic fixtures. Existing records are retained. A configured but unreachable database fails readiness. Check /health separately for process liveness.

## Hosted PostgreSQL or Supabase
Use a separate private demo database. Set APP_ENV=production, DATABASE_URL via secret management and PGSSLROOTCERT to the mounted CA file. Use a direct PostgreSQL connection or session pool endpoint with a matching certificate hostname. TLS certificate and host verification are required in this mode. Leave CORS_ORIGINS empty or list exact HTTPS origins separated by commas. Keep marketprism outside exposed API schemas.

Run python -m app.db.store from backend once with a migration role. Use a separate runtime role with schema USAGE, SELECT on securities, exchange_listings, price_bars, demo_predictions and demo_results, INSERT on demo_predictions and USAGE on its identity sequence. Give the evaluation worker INSERT on demo_results separately. Keep DELETE, UPDATE and TRUNCATE revoked. Back up before migration and verify restore in isolation.

## Evaluation
Run python -m app.workers.evaluate after new authorized synthetic observations are staged. The demo clock uses exact elapsed 5m, 15m, 24h or 168h horizons. The worker ignores missing closes and duplicate evaluations. The supplied replay stops at issuance so there are no default outcomes. GET /v1/accuracy?horizon=1D reports sample size, MAE in rupees and fractional range coverage when available. Directional accuracy stays null because the baseline predicts no movement. Real market evaluation requires a trading calendar and a separately reviewed source adapter.
