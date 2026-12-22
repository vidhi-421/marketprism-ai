# MarketPrism DEMO
From backend with Python 3.12 run `pip install -r requirements.txt`, `pytest -q` and `uvicorn app.main:app`. Check /health and /ready. Timestamps use a frozen synthetic replay clock.

## Replay contract
GET /v1/securities returns one fictional ISIN, INDEMO000001. Append /INDEMO000001 to the directory URL for detail, then /candles?exchange=BSE&interval=5m or /research?horizon=1D&locale=hinglish. The /forecast route shares the research contract. English and NSE are defaults.

There is one unadjusted synthetic bar per venue and interval (1m, 5m, 15m, 30m, 1H, 1D, 1W, 1M). No history or gap filling. The fixed receipt time is one second after close. Set MAX_AGE_SECONDS in the process environment to change the freshness limit. Missing or rejected bars cause HTTP 503 and an abstention. Inspect /v1/reliability/status for affected keys.

Horizons 5m, 15m, 1D and 1W reuse the corresponding close and extremes. Equal odds are illustrative assumptions. /v1/accuracy abstains until evaluated outcomes exist. No model training or external feed runs.

app/db/schema.sql is a one-time PostgreSQL blueprint. It is disconnected from replay. Review policies and grant only required access before use. User tables default to denying ordinary users.
