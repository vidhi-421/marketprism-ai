# MarketPrism DEMO
From backend with Python 3.12 run `pip install -r requirements.txt`, `pytest -q` and `uvicorn app.main:app`. Check /health and /ready. Timestamps use a frozen synthetic replay clock.

## Replay contract
GET /v1/securities returns one fictional ISIN, INDEMO000001. Append /INDEMO000001 to the directory URL for detail, then /candles?exchange=BSE&interval=5m or /research?horizon=1D&locale=hinglish. The /forecast route shares the research contract. English and NSE are defaults.

The default response contains one unadjusted synthetic bar per venue and interval (1m, 5m, 15m, 30m, 1H, 1D, 1W, 1M). Use `?interval=1D&limit=60` for up to 60 synthetic weekdays. Other intervals have only one observation. No gap filling. The fixed receipt time is one second after close. Set MAX_AGE_SECONDS in the process environment to change the freshness limit. Missing or rejected bars cause HTTP 503 and an abstention. Inspect /v1/reliability/status for affected keys.

Horizons 5m, 15m, 1D and 1W reuse the corresponding close and extremes. Equal odds are illustrative assumptions. /v1/accuracy abstains until evaluated outcomes exist. No model training or external feed runs.

GET /v1/market/overview summarizes directory coverage. GET /v1/securities/INDEMO000001/indicators?exchange=NSE uses 60 unadjusted daily candles. RSI and ATR use simple 14-period windows, MACD uses 12/26 EMAs and a 9-period signal, volatility is the sample deviation of 20 daily fractional returns, and VWAP weights typical prices across the full window. The replay ignores exchange holidays.

See [deployment](../DEPLOYMENT.md) for optional PostgreSQL persistence. Run pytest with TEST_DATABASE_URL pointing at an empty disposable database to include the integration test. It creates and modifies fixtures and refuses an existing marketprism schema.
