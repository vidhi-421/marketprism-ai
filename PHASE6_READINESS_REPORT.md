# MarketPrism AI — Phase 6 Final Scientific & Engineering Readiness Report

Updated: 2026-12-25 · Branch: `main` · Baseline: `a0b52d66c45bdc0e48285ca952b1d319b6728370`

## Executive Verdict

- **Scientific, Backend, Frontend, Security, DB & Automation Readiness**: **PASS**
- **Real Historical Data, Real ML Training & Live Upstox/WhatsApp**: **BLOCKED (intentionally deferred to final Upstox integration stage)**

---

## 1. Confirmed Defects Found & Fixed

| # | Defect | Fix Applied | Verification |
|---|---|---|---|
| **1** | `compute_quant_suite` passed **logarithmic** returns into `risk_ratios()`, mixing `E[log(1+R)]` with **arithmetic** `rf_daily` (slightly biasing Sharpe/Sortino downward) | Switched `risk_ratios()` input to arithmetic returns; preserved `rolling_log_std20` and added explicit `annualized_log_volatility`. ([analytics.py](backend/app/services/analytics.py)) | `test_phase6_audit.py::test_quant_suite_arithmetic_sharpe_and_log_vol_separation` |
| **2** | `var_and_es()` clamped gain-only quantiles to `0.0` without exposing signed return quantile or sign convention | Added `convention="positive_loss_fraction"` and `tail_return_quantile`. ([analytics.py](backend/app/services/analytics.py)) | `test_phase6_audit.py` |
| **3** | Signed CQR `cqr_predict()` used `np.minimum`/`np.maximum` on crossed bounds when `q_hat < 0` shrank an over-covering interval past width `0`, flipping it wider | Collapsed crossed bounds cleanly to the midpoint `[mid, mid]`. ([conformal.py](backend/app/services/conformal.py)) | `test_phase6_audit.py::test_signed_cqr_midpoint_collapse_on_severe_overcoverage` |
| **4** | Frontend DEMO indicators view read `technical.py` keys (`rsi14`, `atr14`, `vwap20_typical`, `volume_ratio`) instead of DEMO `history.py` keys (`rsi14_simple`, `atr14_simple`, `vwap_window`, `volume_change`), rendering `—` | Mapped both schemas cleanly in [app.js](frontend/src/app.js). | Verified in unit/build/smoke run |
| **5** | Missing multiple-testing FWER correction helper | Added `holm_bonferroni()` (valid under arbitrary dependence). ([research_models.py](backend/app/services/research_models.py)) | `test_phase6_audit.py::test_holm_bonferroni_step_down` |
| **6** | No formal backfill protocol for final Upstox integration | Added `HistoricalBackfillProvider` Protocol ([provider.py](backend/app/adapters/provider.py)) + [UPSTOX_INTEGRATION_CHECKLIST.md](UPSTOX_INTEGRATION_CHECKLIST.md). | `test_phase6_audit.py::test_historical_backfill_provider_contract` |

## 2. Independent Mathematical Audit Summary

- **GBM drift vs log drift**: `monte_carlo_scenarios` simulates `S_T = S_0 * exp(sum(log_rets))` using `mu_log`; numerical 5,000-path mean (`0.01293`) matches theoretical `exp(20 * (mu_log + 0.5*sigma^2)) - 1` (`0.01262`).
- **RSI / MACD / ADX / CCI / ATR**: RSI all-gains = `100.0`, all-losses = `0.0`, all-flat = `None`; MACD(12,26,9) exact to `1e-9`; ADX flat = `0.0` (`+DI=0, -DI=0`); CCI uses `TP=(H+L+C)/3`, `0.015 * MAD`.
- **GARCH(1,1)**: Verified stationarity (`α+β = 0.8793 < 1`) and 50-day variance forecast convergence to unconditional volatility (`0.01586 → 0.01550`).
- **Signed CQR & exact split conformal**: Verified `q_hat = -5.0` when over-covering, `+inf` & `abstained=True` when `ceil((n+1)(1-α)) > n`, midpoint collapse when inverted.
- **ACI delayed outcomes & dependence CIs**: Verified 25-step `horizon=5` run executes exactly 20 updates (`0.10 → 0.2000`, `pending=5`); lag-1 `effective_sample_size` shrinks on clustered misses; `coverage_ci_mbb` and `coverage_ci_iid` reported distinctly.
- **SPCI vs weighted conformal**: Exponentially decayed quantile explicitly labeled as approximation, distinct from `spci_lagged_quantile_forecast`.
- **Cross-sectional & overlapping-label leakage**: `date_grouped_purged_splits` keeps all same-day stocks in one split with `>= horizon` purge; `effective_independent_dates` counts unique dates spaced by `horizon`; Haar wavelets verified energy-conserving & strictly causal.
- **Point-in-time news & fundamentals**: `published_at > as_of` and `known_at > as_of` strictly blocked.

## 3. Infrastructure Readiness Matrix

| Layer | Status | Notes |
|---|---|---|
| **ML training infrastructure** (`1D/5D/20D/60D`) | **PASS** | Logistic, RF, XGBoost, LightGBM, SVM, SGD, Quantile Reg, Ensemble, ARIMA, GARCH, Conformal, Abstention, Registry, Rollback, Outcome Ledger verified locally & in CI. Thresholds preserved (`1D=374`, `5D=780`, `20D=2970`, `60D=8810`). |
| **Backend APIs, Auth, Rate Limiting & RLS** | **PASS** | Bearer auth, CORS allowlist, rate limits, input validation, `no-store`, RLS (`008_internal_rls.sql`, `009_notifications.sql` verified live in Postgres 16 CI), immutability triggers, `detect-secrets` clean. |
| **Frontend (Cocktail AI)** | **PASS** | `#6E9ECC`, `#D1D5DB`, Poppins/Inter, light/dark, glassmorphism, charts/overlays, watchlist, ML dashboard, quant/target-arrival, funds, disclosures, reliability, DEMO/HISTORICAL/STALE/EXPERIMENTAL/INSUFFICIENT EVIDENCE labels. |
| **Automation & n8n** | **PASS** | 6 locked previews + 6 Phase 3 blueprints (`active: false`, `Asia/Kolkata`, zero credentials/URLs); mock WhatsApp transport with HMAC verification, quiet hours, consent revocation, `spend_limit_inr=0`. |
| **Upstox readiness** | **PASS (interface ready) / BLOCKED (activation)** | `HistoricalBackfillProvider` + checklist ready; zero API calls or credentials requested. |
| **Real datasets / ML promotion / live WhatsApp / hosting** | **BLOCKED** | Deferred to post-Upstox & manual rollout stages. |

## 4. Remaining External Dependencies & Exact Next Steps After Upstox

1. Obtain authorized Upstox API token (read-only analytics scope) and confirm dataset usage rights.
2. Implement `UpstoxBackfillAdapter` against `HistoricalBackfillProvider` (reusing `upstox.py` in `<= 365`-day chunks).
3. Run automated instrument sync, chunked backfill, corporate-action import, and `quality` validation.
4. Execute CPU-only `train` / `evaluate` / conformal audit / `promote` (strictly keeping non-qualifying models abstained).
5. Apply `009_notifications.sql` on staging/hosted Postgres after backup verification, deploy via HTTPS (`DEPLOYMENT.md`), and approve live WhatsApp/schedules only after explicit sign-off.

