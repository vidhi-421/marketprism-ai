# MarketPrism AI — Phase 3 Status Checkpoint

Updated: 2026-12-24 · Branch: `main` · Starting checkpoint: `a6e6e2cc48a8161d003be258a390e312ecad4ba0`

## Status Legend

- `PASS` — Implemented and successfully verified in tests.
- `PARTIAL` — Implemented, with remaining gaps or only partially verified.
- `BLOCKED` — Requires unavailable licensed data, credentials, permissions, or infrastructure.
- `NOT TESTED` — Implemented but not yet executed.

## 1. Initial Audit Snapshot (Verified Directly in Code)

| Component | Baseline Status | Notes |
|---|---|---|
| FastAPI backend, auth, CORS, rate limiting | PASS | Verified `ruff`, `pytest`, live DEMO server. |
| PostgreSQL / Supabase migrations + RLS | PASS | Verified via `backend-ci.yml` (`migrations` & `tests` jobs) and live DEMO DB (`connected`, `migrations: verified`). |
| Historical EOD ingestion (`exchanges.py`, `workers/coverage.py`) | PARTIAL | CSV/ZIP/UDiFF, ISIN checksum, advisory locks exist; needs batch directory runner, quarantine report, optional SME/non-EQ series flag, checksum/license metadata, missing-session calendar helper. |
| Technical indicators (`technical.py`, `candlesticks.py`) | PARTIAL | RSI14, MACD, ATR14, VWAP20 proxy, SMA20, EMA20, Bollinger, drawdown, 12 patterns exist; missing WMA, ADX, ROC, Stochastic, OBV, Vol SMA, annualized volatility, downside deviation, breakout/breakdown, correlation, covariance, beta, sector-relative strength, Sharpe, Sortino, Historical VaR, Expected Shortfall, Monte Carlo, target-arrival first-passage analysis. |
| ML pipeline (`quant.py`, `releases.py`, `workers/intelligence.py`) | PASS (pipeline) / BLOCKED (real data) | `daily-purged-v2` with purged chronological splits, Logistic/RF/XGBoost/LightGBM vs baselines, calibration, drift `z`, promotion/rollback gates, append-only outcomes. Zero authorized historical archive files in checkout. |
| Intraday processing (`intraday.py`) | PARTIAL / BLOCKED (live feed) | Evaluation-only `1m`, `5m`, `15m` with IST calendar exist; add `30m` interval support while keeping live intraday disabled until authorized minute feed exists. |
| Prediction output contract (`forecast_view.py`) | PARTIAL | Raw registry JSON exists; add unified rich forecast envelope (INR move, price range, consistent up/down probs, expiry, freshness, factors, abstention reason). |
| Mutual-fund analytics (`nav.py`, `adapters/funds.py`, `workers/funds.py`) | PARTIAL | AMFI `.txt`/CSV/ZIP, CAGR, benchmark CAGR, rolling 1Y, volatility, max drawdown, SIP simulation exist; add lump-sum simulation and goal-based comparison. |
| Market-wide research orchestrator (`workers/cycle.py`, `services/pipeline.py`) | PARTIAL | `schedule.py` (DEMO), `research.py` (scan/monitor), `intelligence.py` (`cycle`) exist; add unified checkpointed batch orchestrator + sector summary aggregator with bounded retry/backoff and rate limiting. |
| n8n workflows (`backend/n8n/*.json`) | PASS (6 inactive previews) | Six inactive previews validated by `test_automation.py` & `workflows.mjs`. Add Phase 3 inactive blueprints under `backend/n8n/phase3-specs/` without breaking locked base previews. |
| Multi-user WhatsApp / Kapso architecture | PARTIAL (missing) | Only boolean `consent` + `dry_run` hook events exist; add mock transport, multi-user preferences (language, categories, preferred time, quiet hours, unsubscribe/revoke, spending caps, templates), HMAC webhook verification, delivery receipt state machine, shared-research fan-out, RLS migration `009_notifications.sql`. Keep live delivery disabled. |
| Ollama & Adaption AI explanations | PASS | Local Ollama default, Adaption disabled by default, zero private profile exposure. |
| Cocktail AI frontend (`frontend/`) | PASS | Phase 2 completed (`#6E9ECC`, `#D1D5DB`, Poppins, Inter, light/dark, glassmorphism, watchlist, ML dashboard, funds, disclosures, reliability). Needs integration of Phase 3 quant analytics, target-arrival, forecast card, and notification preferences. |
| Upstox integration | BLOCKED (final stage only) | Preserved untouched, inactive by policy. |
| Production hosting / live messaging | BLOCKED (manual only) | Docker, Compose, env templates, `DEPLOYMENT.md` maintained; no deployment or live delivery performed. |

## 2. External Blockers

1. No licensed NSE/BSE security master, historical UDiFF EOD, corporate-action factors, or sector index files exist in the checkout (`REAL-DATA TRAINING: BLOCKED`).
2. No authorized AMFI / verified mutual-fund snapshot is bundled (`LIVE FUND DATA: BLOCKED`).
3. No licensed minute-level feed or Upstox token is active (`LIVE INDICES & INTRADAY: BLOCKED`).
4. No Kapso / WhatsApp credentials exist; live messaging stays strictly disabled (`LIVE MESSAGING: BLOCKED`).
5. No disposable local PostgreSQL server is installed in this Windows workspace (`LOCAL PG TESTS: run in GitHub Actions CI Postgres 16`).

## 3. Phase 3 Implementation Queue

- [x] **A.** Audit repository & create `PHASE3_STATUS.md`
- [ ] **B.** Historical data pipeline hardening (`history_pipeline.py`, optional SME series, quarantine report, trading-calendar validation, checksum/license metadata)
- [ ] **C.** Quantitative research engine (`analytics.py` + `tests/test_analytics.py`)
- [ ] **D/E.** Rich forecast envelope, `30m` intraday support (evaluation-only), target-arrival & quant API endpoints (`forecast_view.py`, `api/analytics.py`)
- [ ] **F.** Mutual-fund lump-sum simulation (`nav.py`, `api/intelligence.py`)
- [ ] **G.** Automated research orchestrator & sector summary (`services/pipeline.py`, `workers/cycle.py`)
- [ ] **H.** Multi-user notification & mock WhatsApp/Kapso architecture + Phase 3 n8n blueprints (`adapters/whatsapp.py`, `services/notifications.py`, `api/notifications.py`, `db/009_notifications.sql`, `n8n/phase3-specs/`)
- [ ] **I.** Frontend integration (quant analytics, target-arrival, forecast card, notification preferences)
- [ ] **J.** Full security, regression, ML fixture smoke training, frontend & browser smoke tests
- [ ] **K.** Update `DEPLOYMENT.md`, `.env.example`, `PHASE3_STATUS.md`, push to `origin/main`, verify GitHub Actions CI
