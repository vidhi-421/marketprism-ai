# MarketPrism AI — Pre-Upstox Final Readiness Report

Updated: 2026-12-25 · Branch: `main` · Baseline: `675af0a31f80a0b4c310370813c34e770a56511b`

## Executive Summary

MarketPrism AI (Cocktail AI) is **engineering-ready** for authorized Upstox activation and automated real-data training **without requiring another major rebuild**. Zero live Upstox calls, real historical downloads, real ML training, paid API usage, live WhatsApp activation, or production hosting occurred during this stage.

## 1. Requirement Classification Matrix

| Requirement | Classification | Evidence / Notes |
|---|---|---|
| Core FastAPI backend, auth, CORS, rate limits | **VERIFIED** | Existing routes + error handling + `Cache-Control: no-store` verified in `pytest` & CI. |
| Mathematical & statistical correctness audit | **VERIFIED** | GBM log drift, VaR/ES positive-loss convention, first-passage `t=0` boundary, skewed `E[R]` vs `P(up)`, exact split conformal (`+inf` when small `n`), signed CQR midpoint collapse, delayed ACI (`horizon` buffer), weighted-conformal vs SPCI labeling, lag-1 `n_eff`, MBB coverage CI, Holm-Bonferroni, causal wavelets, PIT news/fundamentals fusion. |
| Automated 22-step post-Upstox ML pipeline | **COMPLETED** | [post_upstox_pipeline.py](backend/app/services/post_upstox_pipeline.py) + `quant.py`, `ensemble.py`, `research_models.py`, `conformal.py`, `releases.py`. Tested purely on synthetic fixtures. |
| Multi-horizon & partial publication (`1D/5D/20D/60D`) | **COMPLETED** | `partial_publish_horizons()` publishes only qualifying horizons and withholds insufficient-evidence & intraday horizons (`1m/5m/15m/30m` disabled). |
| `UpstoxBackfillAdapter` (disabled by default, mock-verified) | **COMPLETED** | [upstox_backfill.py](backend/app/adapters/upstox_backfill.py) satisfies `HistoricalBackfillProvider` with `<= 365`-day chunks, rate throttling, retry/backoff, checkpoint resume, dedup, SHA-256 provenance, and missing-dataset reporting. |
| PostgreSQL migrations, Supabase compatibility & RLS | **VERIFIED** | Base migrations (`schema.sql`..`008_internal_rls.sql`), `intelligence.sql`, `releases.sql` (append-only privileges), and `009_notifications.sql` verified live in GitHub Actions Postgres 16. Note: `009_notifications.sql` is kept standalone/optional so hosted DEMO `store.verify()` checksums remain undisturbed until manual staging rollout. |
| Scheduled automation, n8n & mock WhatsApp/Kapso | **VERIFIED** | 6 locked previews (`workflows.mjs`) + 6 Phase 3 blueprints (`phase3_workflows.mjs`), all `active: false`, `Asia/Kolkata`, zero credentials/URLs; mock transport with HMAC verification, quiet hours, consent revocation, `spend_limit_inr=0`. |
| Cocktail AI frontend | **VERIFIED** | Sky blue `#6E9ECC`, grey `#D1D5DB`, Poppins/Inter, light/dark themes, glassmorphism, charts/overlays, watchlist, ML dashboard, quant/target-arrival, funds, disclosures, reliability, DEMO/HISTORICAL/STALE/EXPERIMENTAL/INSUFFICIENT EVIDENCE labels, DEMO indicator key fix. |
| Security & secret scanning | **VERIFIED** | `detect-secrets==1.5.0` → `{}`, `ruff` clean, bearer auth, RLS, rate limits, zero trading/execution buttons. |
| PID conformal controller (`Angelopoulos et al. 2023`) | **DEFERRED** | Standard proportional ACI (Gibbs & Candès 2021) retained; avoid extra PID hyperparameters until real market data warrants benchmarking. |
| FinBERT, LSTM+attention, EGARCH/GJR-GARCH, original papers | **DEFERRED** | Postponed per startup engineering focus; CPU-first linear/GBDT/conformal stack ready. |
| Actual Upstox live activation & historical backfill | **BLOCKED** | Awaiting authorized credentials, entitlement review, and explicit operator sign-off. |
| Real-data ML training, calibration & promotion | **BLOCKED** | Depends on authorized post-Upstox historical dataset (`1D >= 374`, `5D >= 780`, `20D >= 2970`, `60D >= 8810` sessions). |
| Live WhatsApp / Kapso delivery & production hosting | **BLOCKED** | Manual final-stage approval & secret provisioning required. |

## 2. Datasets Upstox Does NOT Supply Directly

Even after Upstox integration, verify separate authorized sources for (`UPSTOX_NOT_PROVIDED` in `upstox_backfill.py`):
1. Verified corporate-action adjustment factors with `KNOWN_ON` dates (splits/bonuses/dividends).
2. Audited quarterly/annual financial statements and issuer filings.
3. Historical delisted/suspended equity universes (needed to eliminate survivorship bias).
4. Authorized sector and benchmark index histories (separate exchange/index licensing).
5. AMFI mutual-fund scheme master and historical NAV series.
6. Licensed Indian macroeconomic time series (e.g., RBI DBIE with attribution).

## 3. Exact Manual Upstox Requirements

1. Obtain an authorized read-only **Upstox Analytics token** (`UPSTOX_ANALYTICS_TOKEN`) with confirmed license reference (`license_reference`).
2. Confirm whether your intended usage is personal/internal research vs commercial SaaS display/redistribution (see commercial checklist below).
3. Configure secrets in secret manager (never commit to Git): `UPSTOX_ANALYTICS_TOKEN`, `UPSTOX_BACKFILL_ENABLED=true`, `MARKET_DATA_PROVIDER=upstox`, `DATABASE_URL`, `PRIVATE_USERS`, `HOOK_USERS`.

## 4. Automatic Post-Upstox Execution Procedure

1. Sync instruments (`python -m app.workers.coverage download-instruments --exchange NSE|BSE --as-of YYYY-MM-DD`).
2. Connect live HTTP backfill inside `UpstoxBackfillAdapter` (`<= 365`-day chunks, checkpoint resume, rate-limit compliance) and persist atomic EOD rows into `marketprism_coverage.daily`.
3. Import verified corporate-action factors (`marketprism_quant.observations`) with `KNOWN_ON <= DAY`, then run `python -m app.workers.intelligence quality --series NSE:<ISIN>`.
4. Run `python -m app.workers.intelligence train --series NSE:<ISIN>` and `evaluate` (CPU-only, purged chronological splits, calibration, conformal intervals, untouched holdout).
5. Run `promote` strictly for horizons passing every unchanged gate (partial publication keeps failing/short horizons abstained!).
6. Verify staging backup/restore, apply `009_notifications.sql` explicitly on staging, and deploy over HTTPS per `DEPLOYMENT.md`.

## 5. Commercial Data Licensing & Regulatory Items Still Requiring Verification

- **SEBI compliance**: MarketPrism AI is read-only educational research (no execution/brokerage); obtain legal review before offering personalized advice or paid recommendations to Indian retail users (SEBI IA/RA regulations).
- **Exchange / broker redistribution rights**: Confirm Upstox API terms permit storing, ML training, and displaying derived analytics/charts to end users; otherwise license NSE Data & Analytics / BSE / NSE Indices commercial feeds directly.
- **AMFI / MF redistribution**: Written consent or licensed vendor (Morningstar/Value Research/CAMS/KFintech) required for commercial mutual-fund display.
- **WhatsApp Business / Kapso**: Approved templates, verified opt-in consent, quiet hours, and spending limits before enabling live delivery.

