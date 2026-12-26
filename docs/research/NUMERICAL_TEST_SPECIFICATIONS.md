# Numerical Test Specifications

**Purpose:** specify exact numerical tests for every formula, algorithm, and pipeline stage. No fabricated results; tests define expected behavior.

---

## 1. Formula tests

### C01 — GBM drift
- Inputs: $\mu=0.10$, $\sigma=0.20$.
- Expected: $\nu = 0.10 - 0.20^2/2 = 0.08$.
- Assert $\nu < \mu$; assert $\mu$ never used as drift in exponent.

### C02 — Returns
- Log return: $\ln(P_t/P_{t-1})$.
- Simple return: $(P_t-P_{t-1})/P_{t-1}$.
- Assert conversion round-trips within tolerance.

### C03 — VaR/ES
- For normal distribution, ES ≥ VaR at same confidence.
- Assert sign convention documented (loss positive).

### C04 — First-passage
- Probability must be in [0,1].
- Monte Carlo cross-check within 3 std errors.

### C05 — Effective sample size
- $n_{\text{eff}} = n/(1+2\sum \rho_k)$; assert reported, not raw $n$.

### C06 — Conformal quantile
- $k = \lceil(n+1)(1-\alpha)\rceil$; rank-based quantile.
- Verify rank arithmetic and abstain on unbounded intervals.

### C07 — Signed CQR score
- Score = max(q_lo - y, y - q_hi); quantile of scores.

### C08 — ACI update
- $\alpha_t = \alpha_{t-1} + \gamma(\alpha_{\text{target}} - \text{err}_t)$, clipped to (0,1).

### C09 — Weighted conformal gap
- Bound = $\sum w_i \cdot \text{gap}_i$; assert labeled worst-case.

### C10 — ECE
- Binned calibration error; assert binning reported.

## 2. Algorithm tests

- Naive baseline: constant prediction equals training mean.
- Logistic: separates linearly separable data; fails gracefully on noise.
- Random forest: OOB error reported; no test tuning.
- XGBoost: early stopping triggers; no leakage.
- ARIMA: residuals white noise (Ljung-Box).
- GARCH: volatility clustering captured; no false edge claim.
- Quantile regression: no crossing after monotonicity fix.
- Conformal: estimate untouched holdout coverage with uncertainty.
- Selective: published/withheld both reported; risk-coverage curve.
- Drift: synthetic shift triggers per pre-registered rules.

## 3. Pipeline stage acceptance

Each of 22 stages has acceptance criteria in `AUTOMATED_22_STAGE_ML_PIPELINE.md`. See the matrix for executed checks. Key: Stage 5 corrupted batch rejected; Stage 6 leakage tests pass; Stage 9 no test tuning; Stage 15 holdout untouched; Stage 18 eligibility rules; Stage 19 ledger complete; Stage 22 rollback restores state.

## 4. Coverage simulation

- Split conformal: check finite rank and the infinite boundary.
- CQR: report coverage and width by volatility regime.
- ACI: long-run coverage under shift within tolerance.

## 5. No fabricated results

All tests specify expected behavior, not observed numbers. Observed results recorded separately as `REPORTED`/`PROVISIONAL`.

---

*End of Numerical Test Specifications.*