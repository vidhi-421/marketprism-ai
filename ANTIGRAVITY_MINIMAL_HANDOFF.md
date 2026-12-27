# Upstox live preflight

1. Add the approved read-only `UPSTOX_ANALYTICS_TOKEN` to the protected backend environment after account activation and licensing approval.
2. Run the live preflight with a verified listing. Check authenticated `GET /v1/securities/{isin}/quote?exchange=NSE` and `GET /v1/securities/{isin}/candles?source=upstox&exchange=NSE&interval=1D&start=YYYY-MM-DD&end=YYYY-MM-DD&limit=60` for completed sessions. Verify the instrument match, provider, timestamps, freshness and nonempty OHLCV. DEMO, stale or abstained results cannot validate access.
3. Report token status, provider status and quote/candle results without credentials or raw records.
