# Prediction Reliability and Abstention

**Purpose:** define the reliability gate, selective publication, and abstention design, including the selective-publication bias warning.

---

## 1. Reliability gate (11 conditions)

A forecast is published only if **all** conditions hold:

1. **Minimum evidence:** `minimum_evidence` (incl. `145*h`) satisfied for the horizon.
2. **Data quality:** no missing/corrupt bars in the window; corporate-action coverage present.
3. **Forecast freshness:** data as-of within the freshness window; no stale source.
4. **Model skill vs naive:** beats the naive baseline on validation with dependence-aware uncertainty.
5. **Probability calibration:** ECE within threshold on calibration; Brier better than baseline.
6. **Interval width:** not degenerate; width within a sane bound.
7. **Historical interval coverage:** empirical coverage on calibration ≥ target (with tolerance).
8. **Selective risk:** risk on accepted ≤ target risk.
9. **Market regime instability:** regime is not in a high-instability state (or abstain).
10. **Distribution drift:** drift statistic within threshold (≤ 3 per platform rule).
11. **Target-arrival reliability:** for target-hit outputs, the GBM-based probability is within a sane range and labeled conditional.

If any fails, abstain with the specific reason.

## 2. Selective prediction and abstention

- **Coverage** $=P(\text{accept})$; **selective risk** $=P(\text{error}\mid\text{accept})$.
- **Threshold** chosen on validation/calibration, never on test.
- **Risk–coverage curve** and **AURC** summarize the trade-off.
- **Abstention** is a feature: report coverage, abstention rate, risk on accepted, and the full ledger.

## 3. Selective-publication bias (critical)

Publishing only forecasts that pass the gate inflates apparent accuracy. Therefore:

- Log every forecast and outcome, published or withheld.
- Report **published-only** and **full-population** metrics separately.
- Never compute a single blended "accuracy" without disclosure.
- Report abstention rate and reasons.

## 4. Gate ablation

Evaluate the gate by removing one condition at a time and measuring the change in published risk, coverage, and abstention. This quantifies which conditions matter and guards against gate gaming.

## 5. Numerical tests

- Coverage/risk arithmetic; all-abstained edge case (undefined risk handling).
- A test that published-only accuracy differs from full accuracy and both are reported.
- A test that a deliberately failing condition triggers abstention with the correct reason.
- A risk–coverage curve computation on synthetic data.

---

*End of Prediction Reliability and Abstention.*