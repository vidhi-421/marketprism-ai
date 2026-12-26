# Prediction Engine Architecture

**Purpose:** horizon-by-horizon design for 1D, 5D, 20D, 60D forecasts: target, data frequency, minimum history, features, models, validation, calibration, intervals, abstention, limitations, compute.

**Hard rule:** intraday (1m/5m/15m/30m) forecasting is disabled until sufficient authorized data and validation evidence exist. Do not enable it.

**Hard rule:** do not weaken the existing `minimum_evidence` formula (including the `145*h` term) to make 60D pass.

---

## 0. Common outputs (all horizons)

For every published forecast, report: expected percentage movement; expected price range; calibrated directional probability; prediction interval; downside risk (VaR/ES); target-hit probability (conditional, under GBM); conditional target-arrival distribution; market regime; reliability assessment; abstention status and reason. Partial publication is allowed when only some horizons are reliable.

## 1. 1D (1 trading day)

- **Target:** direction (up/down) and magnitude (return) over 1 trading day.
- **Data frequency:** daily OHLCV (available from Jan 2000) plus point-in-time features.
- **Minimum practical history:** the structural `minimum_evidence` for h=1 (~322 sessions per `quant.py` logic) plus class-balance and evidence gates; effectively ~1–2 years minimum, more is better.
- **Features:** momentum, volatility, volume, simple ratios, point-in-time fundamentals; no intraday.
- **Suitable models:** naive baseline, logistic regression, random forest, LightGBM/XGBoost challenger, quantile regression, split conformal/CQR.
- **Validation:** purged walk-forward with purge 1; expanding-window folds; independent holdout; dependence-aware tests.
- **Calibration:** dedicated calibration block; temperature scaling on calibration only; split conformal/CQR.
- **Uncertainty:** prediction intervals (CQR preferred), conformal coverage; adaptive calibration (ACI) optional.
- **Abstention:** low evidence, low skill vs naive, miscalibration, drift, stale data, small calibration set.
- **Statistical limitations:** 1D returns are noisy; edge is small and must be dependence-aware; transaction costs are not modeled.
- **Compute:** CPU, small; fast daily recompute.

## 2. 5D (5 trading days)

- **Target:** direction and magnitude over 5 trading days.
- **Data frequency:** daily OHLCV + features.
- **Minimum practical history:** structural minimum for h=5 (~730 sessions) plus evidence gates; effectively ~3–5 years.
- **Features:** as 1D plus multi-day momentum/volatility; no lookahead.
- **Suitable models:** as 1D; ARIMA/GARCH for volatility scaling; quantile regression.
- **Validation:** purge 5; overlapping-return effective sample size $n_{\text{eff}}\approx n/5$ heuristic; block bootstrap.
- **Calibration:** dedicated calibration block; CQR.
- **Uncertainty:** intervals; target-hit probability under GBM (conditional).
- **Abstention:** as 1D plus insufficient independent evidence for h=5.
- **Statistical limitations:** overlapping windows reduce effective sample size; returns are more persistent but still noisy.
- **Compute:** CPU, moderate.

## 3. 20D (20 trading days)

- **Target:** direction and magnitude over 20 trading days.
- **Data frequency:** daily OHLCV + features.
- **Minimum practical history:** structural minimum for h=20 (~2900 sessions) plus evidence gates; effectively ~12+ years of daily data.
- **Features:** trend, momentum, volatility regime, point-in-time fundamentals.
- **Suitable models:** as 1D/5D; simpler models preferred given fewer independent observations.
- **Validation:** purge 20; non-overlapping evaluation preferred; block bootstrap with block length ≥ 20.
- **Calibration:** dedicated calibration block; CQR; ACI optional.
- **Uncertainty:** intervals; target-hit probability.
- **Abstention:** likely frequent until enough independent evidence accumulates.
- **Statistical limitations:** very few independent observations per decade; high risk of overfitting; model complexity must be constrained.
- **Compute:** CPU, moderate.

## 4. 60D (60 trading days)

- **Target:** direction and magnitude over 60 trading days.
- **Data frequency:** daily OHLCV + features.
- **Minimum practical history:** structural `minimum_evidence` for h=60 is dominated by `145*60 = 8700` sessions, which exceeds the ~6,550 daily sessions available from 2000–2026. Therefore 60D is expected to remain abstained/not promoted under existing gates.
- **Features:** long-horizon trend, regime, fundamentals; minimal complexity.
- **Suitable models:** naive baseline only until evidence accumulates; simple models if promoted.
- **Validation:** purge 60; non-overlapping evaluation; very few independent observations.
- **Calibration:** dedicated calibration block; likely infeasible until evidence accumulates.
- **Uncertainty:** intervals if promoted; otherwise abstain with reason.
- **Abstention:** expected default state under current gates. Do not weaken the gate.
- **Statistical limitations:** extremely few independent observations; long-horizon drift; regime changes; overfitting risk is severe.
- **Compute:** CPU, low (mostly abstained).

## 5. Partial publication

When only some horizons pass their gates, publish those and explicitly mark the others as "insufficient evidence" with the specific reason (e.g. "insufficient independent evidence for 60D"). Never silently omit a horizon.

## 6. Intraday (disabled)

1m/5m/15m/30m forecasting is disabled. Intraday history starts Jan 2022 (limited depth), rate limits and storage scale sharply, and validation evidence is insufficient. Re-enable only with authorized data, a pre-registered protocol, and measured evidence.

---

*End of Prediction Engine Architecture.*