# MarketPrism AI — Mathematical Research Validation Report

Updated: 2026-12-24 · Phase 4 Supplement · Scientific Validation & Audit

## 1. Technique Comparison Matrix

| Technique | Status | Repository Location / Reason |
|---|---|---|
| AR, ARMA, ARIMA | **IMPLEMENTED (experimental)** | [research_models.py](backend/app/services/research_models.py) (`arima_forecast`, CSS MLE, stationarity/invertibility bounded) |
| GARCH(1,1) | **IMPLEMENTED (experimental)** | `research_models.py` (`garch11_volatility`, Gaussian QMLE, `α+β < 0.999`) |
| EGARCH / GJR-GARCH | **NOT REQUIRED (deferred)** | Adds asymmetric parameters needing deeper real histories; justify only if GARCH(1,1) beats baselines on authorized data |
| Logistic Regression | **IMPLEMENTED** | `backend/app/services/quant.py` (`daily-purged-v2`) |
| Random Forest | **IMPLEMENTED** | `backend/app/services/quant.py` (`daily-purged-v2`) |
| XGBoost | **IMPLEMENTED** | `backend/app/services/quant.py` (`daily-purged-v2`) |
| LightGBM | **IMPLEMENTED** | `backend/app/services/quant.py` (`daily-purged-v2`) |
| Technical indicators (RSI, MACD, ATR, Bollinger, SMA, EMA, WMA, ADX, ROC, Stochastic, OBV, CCI) | **IMPLEMENTED** | `technical.py`, `analytics.py`, `research_models.py` (`cci`) |
| Lagged features & rolling stats | **IMPLEMENTED** | `technical.py` & `quant.py` (`WINDOW=50`, rolling 20D/50D, relative sector return) |
| Monte Carlo simulation (GBM log-returns) | **IMPLEMENTED (`SCENARIO_ONLY`)** | `analytics.py` (`monte_carlo_scenarios`, seeded `421`) |
| First-passage target-price probability | **IMPLEMENTED (`SCENARIO_ONLY`)** | `analytics.py` (`target_arrival_analysis`, boundary `target==last` fixed) |
| Walk-forward validation | **IMPLEMENTED** | `quant.py` (3 expanding purged folds) |
| Purged chronological splitting | **IMPLEMENTED** | `quant.py` (`partitions` & `calibration_split`) |
| Probability calibration (Sigmoid / Platt) | **IMPLEMENTED** | `quant.py` (separate purged `prob_cal` split) |
| Beta calibration | **IMPLEMENTED (experimental)** | `research_models.py` (`beta_calibration_fit` / `predict`, monotonic `a,b >= 0`) |
| Prediction intervals (residual quantiles) | **IMPLEMENTED** | `quant.py` (separate `residual` calibration split, distinct from CI around mean) |
| Quantile regression | **IMPLEMENTED (experimental)** | `research_models.py` (`quantile_regression_bands`, L1 regularized, sorted non-crossing) |
| Dependence-aware bootstrap intervals | **IMPLEMENTED (experimental)** | `research_models.py` (`moving_block_bootstrap_interval`) |
| Performance-weighted ensembles | **IMPLEMENTED (experimental)** | `ensemble.py` (inverse validation-Brier soft voting, `daily-ensemble-v1`) |
| Time-series stacking | **IMPLEMENTED (experimental)** | `research_models.py` (`purged_stacking_oof`, expanding purged OOF) |
| Market regime detection | **IMPLEMENTED (experimental)** | `research_models.py` (`detect_market_regime`, trend × vol without unverified correlation claims) |
| Feature selection & regularization | **IMPLEMENTED (experimental)** | `research_models.py` (`select_regularized_features`, training-only variance + L1) |
| Model drift monitoring | **IMPLEMENTED** | `quant.py` (`drift_z > 3.0` triggers abstention & bypasses retrain cadence) |
| Automated retraining & champion/challenger | **IMPLEMENTED** | `workers/intelligence.py`, `services/releases.py`, `research_models.py` (`champion_challenger`) |

## 2. Mathematical Research Claims Audited & Corrected

1. **MACD standard parameters**: Confirmed **EMA(12) − EMA(26)** with **EMA(9)** signal line in `technical.py` (verified against independent reference EMA sequence to `1e-9`).
2. **Wilder ADX**: Confirmed Wilder smoothing (`+DI`, `−DI`, `ADX`) in `analytics.py`, bounded in `[0, 100]`.
3. **CCI typical price**: Implemented exact Lambert formula `(TP - SMA(TP, 20)) / (0.015 * MAD)` with `TP = (H + L + C) / 3` and safe zero-MAD handling.
4. **GBM drift & volatility scaling**: `analytics.py` simulates `S_T = S_0 * exp(sum(log_returns))` using empirical **log-return** mean `μ_log` (which already contains the Itô `-0.5 σ²` adjustment relative to arithmetic drift `μ_arith`). Never mix arithmetic mean into log-space without subtracting `0.5 σ²`.
5. **First-passage boundary condition (FIXED)**: Added exact `target_price == reference_price` handling (`already_reached=True`, `hit_prob=1.0`, `miss_prob=0.0`, `median_days=0.0`) instead of waiting for step 1.
6. **Conditional arrival time**: Reported `p25/median/p75` strictly **conditional on hitting within horizon** (`T | T <= H`), paired alongside `mc_miss_probability` so unconditional expectation is never misrepresented.
7. **Confidence vs prediction intervals**: `wilson_interval` quantifies uncertainty in **accuracy / coverage rates** (CI for a proportion), while residual quantiles / MBB / quantile regression measure **future return spread** (prediction intervals).
8. **Time-series calibration & stacking**: Both `prob_cal` and `purged_stacking_oof` enforce `train_end + horizon < val_start` label purging; no random K-fold shuffling allowed.
9. **Regime classification**: Uses observable trend spread (`close/SMA20 - 1`) and realized annualized volatility with train-only thresholds — avoiding unsupported cross-asset correlation assumptions.

## 3. Exact Historical Data Requirements (`app.services.quant.readiness(0)`)

With `WINDOW = 50`, chronological splits `50% / 15% / 15% / 20%`, purged overlapping labels, and `≥ 30` non-overlapping holdout origins (`len(test[::h]) >= 30`):

| Horizon | Min Fit Sessions | Fit Holdout Indep. Origins | Min Evidence Sessions (`≥ 30` indep.) | Approx. Trading Years (`÷ 252`) | Split Breakdown at Min Evidence |
|---|---:|---:|---:|---:|---|
| **1D** | 374 | 65 | **374** | **1.48 yrs** | `train_fit=120, prob_cal=40, res_cal=47, val=48, holdout=65` |
| **5D** | 394 | 14 | **780** | **3.10 yrs** | `train_fit=282, prob_cal=71, res_cal=103, val=104, holdout=146` |
| **20D** | 469 | 4 | **2,970** | **11.79 yrs** | `train_fit=1124, prob_cal=286, res_cal=415, val=415, holdout=581` |
| **60D** | 774 | 3 | **8,810** | **34.96 yrs** | `train_fit=3372, prob_cal=858, res_cal=1245, val=1245, holdout=1741` |

> **Scientific conclusion**: Existing thresholds are intentionally **preserved unchanged**. For a typical NSE stock with 10–15 years (~2,500–3,780 sessions), `1D`, `5D`, and (at ≥ 11.8 yrs) `20D` can reach statistical evidence minimums; single-stock `60D` requires ~35 years and will **correctly abstain** (`insufficient_independent_origins`) until pooled cross-sectional evidence is separately validated.

## 4. Remaining Blockers

- Zero licensed real historical NSE/BSE/AMFI datasets are present in the checkout; therefore real-market model benchmarking, promotion, and accuracy claims remain **BLOCKED**.
- Experimental candidates in `research_models.py` and `ensemble.py` are strictly separated from promoted production models and are **never** exposed as verified predictions.
