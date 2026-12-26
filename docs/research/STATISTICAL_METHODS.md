# Statistical Methods

**Purpose:** practical statistical guidance for evaluation, inference, dependence handling, drift, and decision rules. Every method states assumptions, failure modes, and validation.

**Labels:** `DERIVED` (computed here), `STANDARD` (textbook), `VERIFIED` (checked against a source/page where stated), `ASSUMPTION`, `UNVERIFIED`.

**Core principle:** statistical significance is not predictive edge. A model can be statistically different from a baseline and still be economically useless; conversely, a small sample may hide real edge. Report effect sizes, uncertainty, and dependence-aware inference together.

---

## 1. Statistical significance of directional accuracy

- **Setup:** $n$ predictions, $k$ correct; observed accuracy $\hat p=k/n$. Under a null of $p_0$ (e.g. 0.5 for a symmetric direction bet), the binomial standard error is $\sqrt{p_0(1-p_0)/n}$.
- **Test:** exact binomial test or normal approximation with continuity correction for large $n$.
- **Worked example:** $n=1000$, $k=540$, $\hat p=0.54$, $p_0=0.5$. $SE=\sqrt{0.25/1000}=0.015811$. $z=(0.54-0.5)/0.015811=2.530$. Two-sided $p\approx0.0114$.
- **Assumptions/edge cases:** independent observations (often violated with overlapping horizons/repeated quotes); $p_0$ must be the true null, not a straw man; multiple comparisons across horizons/models require correction; a significant difference from a weak baseline is not evidence of economic value.
- **Unit tests:** binomial exact vs normal approximation; $k=0$ or $k=n$ boundaries; dependence test (block bootstrap) showing the naive p-value is too small.
- **Financial interpretation:** statistical significance against a naive baseline is a minimum bar, not a trading recommendation.

---

## 2. Confidence intervals for accuracy and differences

- **Single proportion (Wald):** $\hat p\pm z\sqrt{\hat p(1-\hat p)/n}$; **Wilson** is better near 0/1 or small $n$; **Clopper–Pearson** is conservative/exact.
- **Difference of proportions:** use a paired/block-aware interval when predictions overlap or are dependent; the independent formula understates uncertainty.
- **Worked example:** $\hat p=0.54,n=1000$, 95% Wald: $1.96\times0.015811=0.03099$ → $[0.5090,0.5710]$. Wilson would be slightly different; compute both and prefer Wilson for small $n$.
- **Edge cases:** Wald can exceed [0,1]; paired predictions require a paired method (McNemar or block bootstrap); overlapping horizons require dependence-aware intervals.
- **Unit tests:** Wilson vs Wald on small $p$; paired vs unpaired intervals on synthetic dependent data; coverage simulation.
- **Financial interpretation:** report intervals; do not compare point estimates only.

---

## 3. Block bootstrap for dependent observations

- **Purpose:** estimate sampling distributions/standard errors/CIs when observations are dependent (time series, overlapping horizons, cross-sectional dependence).
- **Moving block bootstrap:** resample contiguous blocks of length $b$ with replacement; choices: circular vs non-circular; number of blocks; $b$ should reflect dependence (often $\ge h$ for overlapping horizons, and larger for strong autocorrelation).
- **Stationary bootstrap:** random block lengths; useful when the dependence scale is uncertain.
- **Worked example (illustrative):** $n=252$, $b=21$ → ~12 blocks; resample to length $n$; recompute accuracy; repeat $B=2000$; take 2.5/97.5 percentiles.
- **Assumptions/edge cases:** approximate stationarity; block length sensitivity; nonstationarity; the bootstrap does not fix look-ahead or model misspecification; tail estimates are noisy.
- **Unit tests:** block construction/lengths; bootstrap sample size; coverage of a CI in a simulated AR(1) vs i.i.d. case; a test that $b$ is reported and sensitivity is checked.
- **Financial interpretation:** use for CIs and test statistics under dependence; not a causal tool.

---

## 4. Multiple-testing bias

- **Problem:** many horizons × stocks × models × feature sets → many tests; some "significant" by chance.
- **Corrections:** Bonferroni (FWER, arbitrary dependence), Holm (FWER, step-down, uniformly more powerful), Benjamini–Hochberg (FDR under independence/PRDS), Benjamini–Yekutieli (FDR under arbitrary dependence).
- **Pre-registration:** fix the family, the metric, the test, and the decision rule before seeing holdout results. Otherwise correction is post-hoc.
- **Worked example:** see `MATHEMATICAL_CORRECTIONS.md` C15: $m=4,\alpha=0.05$, p $[0.01,0.04,0.03,0.20]$ → BH rejects only the first; Holm rejects the first then stops.
- **Edge cases:** dependence; overlapping observations (p-values invalid without adjustment); garden-of-forking-paths; reporting only significant results.
- **Unit tests:** BH/Holm/Bonferroni implementations; a dependent simulation showing BH FDR inflation; a test that the family is recorded.
- **Financial interpretation:** significance after correction is a higher bar; still not a trading signal.

---

## 5. Overlapping-horizon bias

- **Problem:** $h$-day overlapping returns share observations; effective sample size is much smaller than $n$.
- **Handling:** non-overlapping sampling where possible; or $n_{\text{eff}}\approx n/h$ as a heuristic; or block bootstrap/HAC with lag reflecting $h$; or a joint likelihood/GLS approach.
- **Worked example:** $n=252$, $h=5$ → heuristic $n_{\text{eff}}\approx50$; a naive t-test on 252 overlapping observations overstates evidence.
- **Edge cases:** small $n$ vs $h$; autocorrelation; cross-sectional dependence; the heuristic is approximate.
- **Unit tests:** heuristic computation; a block-bootstrap comparison; a test that the effective sample size is reported.
- **Financial interpretation:** do not count overlapping windows as independent evidence.

---

## 6. Survivorship and delisting bias

- **Problem:** backtests using only currently listed names exclude delisted/acquired/bankrupt firms, inflating returns.
- **Handling:** point-in-time universes including delisted securities; corporate-action-adjusted prices; explicit inclusion criteria; sensitivity analysis with/without delistings.
- **Data caveat:** Upstox's BOD master omits delisted names (per documentation); delisted history needs a separate authorized source.
- **Unit tests:** construct a universe with a delisted stock and verify the pipeline does not silently drop it; verify point-in-time membership.
- **Financial interpretation:** survivorship bias can create fake alpha; it is a data problem, not a model problem.

---

## 7. Backtest overfitting (PBO/CSCV)

- **Problem:** selecting the best of many configurations on the same data inflates in-sample performance.
- **CSC V (combinatorial symmetric cross-validation):** combine multiple splits; compute the distribution of in-sample vs out-of-sample performance; the probability of backtest overfitting (PBO) estimates the chance the selected configuration is unlucky out-of-sample.
- **Requirements:** multiple configurations; multiple splits; a performance metric; the CSCV algorithm; careful handling of overlapping data.
- **Edge cases:** CSCV assumptions; compute cost; metric choice; does not eliminate overfitting, only quantifies it.
- **Unit tests:** implement CSCV on a synthetic dataset with known overfitting; verify PBO ≈ high when the best in-sample is noise; verify the split matrix.
- **Financial interpretation:** report PBO/CSCV when many configurations were tried; it is a diagnostic, not a guarantee.

---

## 8. Baseline comparison (mandatory)

- **Naive baselines:** historical mean, last value, random walk, seasonal naive, and a simple statistical model (e.g. AR(1) or logistic on basic features).
- **Rule:** every reported model must beat the relevant naive baseline on the same windows, with dependence-aware uncertainty. If it does not, report no edge.
- **Worked example:** a model with 54% accuracy vs a naive 52% baseline on $n=1000$ dependent observations: the naive difference may not be significant after effective-sample-size correction.
- **Edge cases:** baseline choice matters (a weak baseline flatters the model); horizon-specific baselines; transaction costs (not used here, but relevant if any trading claim).
- **Unit tests:** a test that the baseline is always computed; a synthetic case where the model fails to beat the naive baseline and the pipeline flags it.
- **Financial interpretation:** no baseline, no claim.

---

## 9. Calibration reliability

- **Metrics:** ECE (binning-dependent), MCE, reliability diagrams, NLL/Brier (proper scoring), and calibration slope/intercept where applicable.
- **Proper scoring:** Brier and NLL reward both calibration and resolution; ECE alone can be gamed by binning.
- **Worked example:** see `MATHEMATICAL_FORMULAS.md` §19.1: ECE $=0.05$ for the two-bin example.
- **Edge cases:** binning; small bins; distribution shift; calibration without discrimination; temperature scaling no guaranteed ECE improvement.
- **Unit tests:** ECE arithmetic; proper scoring on synthetic calibrated/miscalibrated sets; a test that binning is reported; a test that temperature scaling does not assert guaranteed ECE improvement.
- **Financial interpretation:** calibration is about probability honesty; it does not imply predictive power.

---

## 10. Selective prediction and abstention

- **Definitions:** coverage $=P(\text{accept})$; selective risk $=P(\text{error}\mid\text{accept})$; risk–coverage curve; AURC summarizes the curve.
- **Abstention rule:** choose a threshold from a calibration/validation set with a target risk or coverage; do not tune on the test set.
- **Selective-publication bias:** report accepted and withheld separately; a published-only accuracy is not the system's accuracy.
- **Worked example:** see `MATHEMATICAL_CORRECTIONS.md` C18: 100 predictions, 20 abstained, 4 errors among 80 → coverage 0.80, published risk 0.05, full accuracy 0.96.
- **Edge cases:** all abstained (undefined risk); small samples; non-monotone risk; selection bias; risk–coverage curves can be unstable.
- **Unit tests:** coverage/risk arithmetic; an all-abstained edge case; a test that withheld forecasts are logged; a risk–coverage curve computation.
- **Financial interpretation:** abstention is honest; selective display must be disclosed.

---

## 11. Model degradation and drift

- **Types:** data drift (input distribution), concept drift (relationship changes), label drift, and pipeline drift (code/schema).
- **Detection:** monitor performance when outcomes arrive; monitor input distributions (PSI/KS/etc.) with caution; monitor calibration and interval coverage; monitor feature missingness.
- **Response:** retrain/rollback per pre-registered rules; do not react to every small fluctuation (noise); use statistical thresholds with multiple-testing awareness.
- **Assumptions/edge cases:** labels arrive with delay (especially multi-horizon); monitoring on delayed labels can lag; drift detection can be gamed; a sudden change may be a data pipeline bug, not a market change.
- **Unit tests:** simulate a distribution shift and verify the detector fires at a controlled rate; verify that a pipeline bug is distinguishable from a market move in logs; verify delayed-label handling.
- **Financial interpretation:** drift monitoring is a maintenance control, not a trading signal.

---

## 12. Minimum independent evidence requirements

- **Principle:** evidence must be independent across time and, where relevant, across names; overlapping observations are not independent.
- **Practical requirements:** a minimum calibration size; a minimum holdout; a minimum number of independent episodes; a pre-registered decision rule; a dependence-aware test.
- **The platform's existing gate:** `quant.py` computes a structural minimum and a larger `minimum_evidence` involving `145*h + 1 + h + WINDOW - 1` (code-verified at `backend/app/services/quant.py:123`). This is a structural/readiness rule, not a statistical proof; class balance and evidence gates still apply. `VERIFIED` in the local clone at `f5d26379`; re-verify against the live tree.
- **Worked example (structural):** for $h=60$, the `145*h` term dominates (~8,700 sessions), which exceeds the ~6,550 daily sessions available from 2000–2026; hence 60D is expected to remain abstained/not promoted under the existing gates. `DERIVED`/planning estimate.
- **Edge cases:** the formula is a readiness heuristic, not a significance test; corporate actions/holidays change session counts; survivorship changes the universe; do not weaken the formula to pass.
- **Unit tests:** verify the formula implementation; a test that 60D is abstained when evidence is insufficient; a test that the formula is not modified by a config change without review.
- **Financial interpretation:** minimum evidence is a gate, not a guarantee.

---

## 13. Champion/challenger evaluation

- **Design:** identical candidate windows; same features/calibration where possible; pre-registered metrics; a holdout untouched until the final decision; statistical comparison with dependence-aware uncertainty; multiple-testing awareness across challengers.
- **Promotion rule (platform):** `releases.eligible` requires non-abstained, drift ≤ 3, `HISTORICAL_ONLY`, and (when an incumbent differs) strictly better Brier on both validation and holdout plus non-inferior accuracy (`backend/app/services/releases.py:8-27`, code-verified). `VERIFIED` in the local clone.
- **Edge cases:** incumbent selection bias; multiple challengers; different universes; rolling windows; regime differences; the incumbent may be weak (then "beating it" is easy).
- **Unit tests:** a test that equal Brier does not promote; a test that worse holdout Brier does not promote; a test that abstained/drifted/non-historical reports are rejected; a test that identical windows are used.
- **Financial interpretation:** promotion is a decision under uncertainty; document the rule in advance.

---

## 14. Safe automatic promotion/rejection

- **Principles:** append-only audit; artifact hash verification; explicit reject reasons; rollback capability; no promotion on insufficient evidence; no silent overrides.
- **Platform implementation:** `releases.release` verifies artifact SHA-256 and maintains a promote/rollback stack (`backend/app/services/releases.py`). `VERIFIED` in the local clone.
- **Edge cases:** partial writes; concurrent promotion; hash mismatch; stale incumbent; rollback after a bad promotion; data quality issues.
- **Unit tests:** hash mismatch rejects; duplicate promotion is idempotent/recorded; rollback restores the prior state; an abstained candidate cannot promote; a concurrent-safe test if applicable.
- **Financial interpretation:** automation must be conservative; a rejected model is a valid outcome.

---

## 15. Effective sample size and dependence-aware inference (summary)

- Use $n_{\text{eff}}$ (AR(1) or overlap heuristic) to gauge precision; use block bootstrap/HAC for inference; never treat overlapping windows as independent.
- Report raw $n$, $n_{\text{eff}}$ (or block count), and the method.
- **Worked example:** $n=1000,\rho=0.3$ → $n_{\text{eff}}\approx538$; a 95% CI based on $n$ is too narrow by roughly $\sqrt{1.857}\approx1.36$ in standard-error terms.

---

## 16. Practical test specification checklist

For every statistical claim, record:
1. Null/alternative and metric.
2. Sample size, $n_{\text{eff}}$/block structure, and dependence assumption.
3. Test/correction method and family definition.
4. Confidence level and interval method.
5. Effect size and practical significance.
6. Multiple-testing handling.
7. Holdout/leakage controls.
8. Reproducibility (seed, code version, data version).
9. A unit test with a known numerical answer.
10. A failure/edge case (all abstained, zero variance, perfect prediction, dependence).

---

*End of Statistical Methods.*