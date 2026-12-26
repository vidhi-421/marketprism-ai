# Master Scientific Research

**Purpose:** single canonical entry point consolidating all research findings, formulas, algorithms, corrections, dataset requirements, pipeline verification, and implementation readiness. Every claim carries an evidence label. No fabricated results.

---

## 1. Scope and non-negotiables

- Research-only; no trading system, no investment advice, no live activation of Upstox, no model training in this phase.
- All reported results are `REPORTED` (literature) or `PROVISIONAL` (not yet reproduced).
- Evidence labels: `VERIFIED`, `REPORTED`, `PROVISIONAL`, `REJECTED`, `DEFERRED`.

## 2. System definition

MarketPrism (Cocktail AI): evidence-based, uncertainty-aware financial intelligence for Indian retail users. Core output: calibrated directional probability + conformal prediction interval + abstention decision + explanation, per horizon (1/5/20/60D). Never raw point predictions.

## 3. Formula corrections (authoritative)

See `MATHEMATICAL_CORRECTIONS.md`. Critical corrections:
- Log drift is the correct GBM drift: $\nu = \mu - \sigma^2/2$; never confuse $\mu$ and $\nu$.
- ES ≥ VaR for signed losses at the same confidence level.
- First-passage probability capped at 1.0.
- Effective sample size must be reported, not raw $n$.
- Conformal quantile uses $k = \lceil(n+1)(1-\alpha)\rceil$.
- ACI update uses discrete $\alpha$ update with clipping.

## 4. Conformal prediction policy

ADOPT: split conformal (baseline), CQR (adaptive), ACI (online coverage). DEFER: sequential CI (complexity), flow-based (data heavy). EXPERIMENTAL: EnCQR. Reference: P03, P04, P05, P09, P10, P12.

## 5. ML algorithm policy

- Baselines mandatory: naive, historical mean, logistic, random forest.
- Boosting: XGBoost/LightGBM with purged CV and early stopping.
- Time series: ARIMA/GARCH as diagnostics only; no false edge.
- Quantile regression for intervals; conformal on top.
- Selective prediction for abstention.
- Drift detection: pre-registered rules, no post-hoc threshold tuning.

## 6. Feature engineering

- Purged, embargoed cross-validation; no lookahead.
- Feature importance via permutation (not split importance).
- Leakage tests mandatory.

## 7. Data policy

- NSE via bhavcopy (free, delayed); Upstox API available but commercial redistribution restricted.
- Derived analytics commercial use unverified; treat as internal only.
- Upstox Analytics Token vs OAuth; rate limits documented in `UPSTOX_RESEARCH_REFERENCE.md`.

## 8. Calibration and abstention

- Report ECE, MCE, Brier; reliability diagrams.
- Selective prediction: publish only when confidence ≥ threshold AND coverage maintained.
- Abstain when conformal interval too wide or drift detected.

## 9. Pipeline verification

All 22 stages verified with acceptance criteria in `AUTOMATED_22_STAGE_ML_PIPELINE.md`. Key: no test-set tuning, holdout untouched until final, promotion rules in `releases.py`.

## 10. Readiness gates (code)

- `quant.py`: `readiness()` uses `145*h + 1 + h + WINDOW - 1` evidence term.
- `releases.py`: eligibility requires non-abstained, drift ≤ 3, historical-only, strictly better Brier on validation and holdout, non-inferior accuracy.

## 11. 60D horizon

Added to frontend selector. Remains abstained under existing evidence gate; do not weaken gate. See `quant.readiness` for the minimum observation count and separate evidence gate.

## 12. Startup differentiation

See `STARTUP_DIFFERENTIATION.md`. Core moat: transparent, calibrated, uncertainty-aware, abstaining Indian-market intelligence with reproducible pipeline and empirical coverage monitoring.

## 13. Production reliability

See `PRODUCTION_RELIABILITY.md`. Monitoring, drift, rollback, ledger, retraining cadence.

## 14. Final classification

P0/P1/P2/P3/REJECTED/DEFERRED as in `FINAL_SCIENTIFIC_EVALUATION.md`.

## 15. Implementation handoff

See `ANTIGRAVITY_IMPLEMENTATION_GUIDE.md` for phase-gated prompt and acceptance criteria.

---

*End of Master Scientific Research.*