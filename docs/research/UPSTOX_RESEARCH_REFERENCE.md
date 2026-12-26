# Upstox Research Reference

**Purpose:** verified Upstox API facts for research/data planning. No activation, no tokens stored.

---

## 1. Access models

- Analytics Token: read-only, no OAuth flow; suitable for research data fetch.
- OAuth: full access; required for order placement (not used).

## 2. Endpoints (verified)

- Historical Candle V3: OHLCV for instruments.
- Instrument master / ISIN lookup.
- Rate limits: documented per endpoint; respect strictly.

## 3. Commercial restrictions

- API access is free but commercial multi-user display/redistribution restricted.
- Derived analytics commercial use unverified; treat as internal/research only.

## 4. Data backfill design (research)

- Respect rate limits; batch with delays.
- Store raw candles; derive features separately.
- No live trading activation.

## 5. Licensing note

- Upstox data not freely redistributable; internal use only unless commercial terms clarified.

---

*End of Upstox Research Reference.*