# Mathematical Corrections and Errata Log

**Purpose:** record what was wrong, what the correct form is, the source, a numerical check, edge cases, and a unit test. This file preserves original errors so they are not silently re-introduced.

**Status key:** `VERIFIED` = checked against source/page in this session or a prior session; `DERIVED` = computed here; `UNVERIFIED` = not resolved.

**Rule:** a corrected formula is operative. Where an earlier document used the wrong form, treat this file as authoritative.

---

## C01 — GBM arithmetic drift vs log-return drift

**Original error:** presenting the GBM exponent coefficient as the expected return/log-return drift without separating $\mu$ and $\nu$.

**Correct equation:**
$$dS_t=\mu S_t dt+\sigma S_t dW_t,\qquad S_t=S_0\exp\!\big[(\mu-\tfrac{\sigma^2}{2})t+\sigma W_t\big].$$
Arithmetic drift $\mu$ gives $E[S_T]=S_0e^{\mu T}$. Log drift $\nu=\mu-\sigma^2/2$ gives $E[\ln(S_T/S_0)]=\nu T$ and median $S_0e^{\nu T}$.

- **Source:** standard GBM; confirmed in prior research.
- **Numerical check:** $S_0=100,\mu=0.10,\sigma=0.20,T=1$ → $E[S_T]=110.5170918$, median $=108.3287068$. Using $\nu$ as the arithmetic drift would give $108.3287$ — a 2.19% understatement.
- **Edge cases:** $\sigma=0$ → $\nu=\mu$; large $\sigma$ widens the gap; mean and median diverge.
- **Unit test:** `assert isclose(100*exp(0.10), 110.5170918)`; `assert isclose(100*exp(0.08), 108.3287068)`; `assert isclose(mu-nu, 0.5*sigma**2)`.
- **Financial interpretation:** expected price uses $\mu$; log-return forecasting uses $\nu$. Never substitute one for the other.

---

## C02 — Expected return versus directional probability

**Original error risk:** conflating "expected return" (a mean) with "probability of direction" (a classification probability). A positive expected return does not imply $P(r>0)>0.5$ when the distribution is skewed or fat-tailed, and a high directional probability does not imply a large positive mean.

**Correct treatment:** report both, separately, with their definitions:
$$E[r]=\int r f(r)dr,\qquad P(r>0)=\int_{0}^{\infty}f(r)dr.$$
They are different functionals of the same distribution.

- **Source:** standard probability; DERIVED.
- **Numerical check:** a two-point distribution: $r=+0.20$ with $p=0.55$, $r=-0.10$ with $p=0.45$. $E[r]=0.55(0.20)+0.45(-0.10)=0.11-0.045=0.065$ (6.5%). $P(r>0)=0.55$. Here mean is positive and probability is 55%, but they are not the same number and neither alone determines the other in general.
- **Edge cases:** a small positive mean can coexist with $P(r>0)<0.5$ under negative skew; a high probability can coexist with a negative mean if the loss magnitude is large.
- **Unit test:** compute both from a synthetic distribution; assert they are distinct and match hand calculations; assert the mean is not inferred from the probability.
- **Financial interpretation:** show "expected move" and "probability of up move" as separate outputs; never collapse them.

---

## C03 — Expected Shortfall for continuous and discrete distributions; negative VaR

**Original error:** treating ES as simply "average of losses beyond VaR" without specifying the tail-probability convention and without handling discrete/empirical estimators and negative VaR.

**Correct statements:**
- Continuous: $\mathrm{ES}_\alpha=E[L\mid L\ge \mathrm{VaR}_\alpha]=\frac{1}{1-\alpha}\int_\alpha^1 q_u\,du$ with $\alpha$ the **confidence** (tail probability $=1-\alpha$).
- Discrete/empirical: use an explicit estimator (tail-average or the exact interpolated empirical formula); state which.
- VaR can be **negative** for high confidence on a mostly profitable sample; ES can also be negative. The identity $\mathrm{ES}\ge\mathrm{VaR}$ holds for the loss variable as defined, but both may be negative.

- **Source:** standard risk definitions; DERIVED/VERIFIED as standard.
- **Numerical check:** losses $[0.02,0.05,0.10,0.20,0.50]$, 95% confidence, tail probability 0.05. Simple worst-loss tail with $k=\lceil5\times0.05\rceil=1$ gives ES $=0.50$. Empirical VaR is 0.50. Linear interpolation would give 0.44. ES ≥ VaR holds. A 99% case on a profitable sample can give negative VaR; construct and verify.
- **Edge cases:** small $N$; ties at the threshold; the "conditional on exceeding VaR" wording is ambiguous when the mass at VaR is large; interpolation method changes results.
- **Unit tests:** ES ≥ VaR; translation invariance (adding $c$ to returns shifts VaR/ES by $-c$); positive homogeneity; two-point analytic ES; negative-VaR case.
- **Financial interpretation:** ES is preferred for coherent aggregation; VaR alone ignores tail severity.

---

## C04 — First-passage probability: closed-form shortcuts were wrong

**Original error:** earlier research used simplified closed-form shortcuts for first-passage/target-arrival probabilities that were not correct for the drifted GBM case.

**Correct equation** (drifted, barrier $a=\ln(S_T/S_0)>0$, log-drift $\nu$, volatility $\sigma$):
$$P(\tau_a\le T)=\Phi\!\left(\frac{\nu T-a}{\sigma\sqrt T}\right)+e^{2\nu a/\sigma^2}\Phi\!\left(\frac{-a-\nu T}{\sigma\sqrt T}\right).$$
Driftless limit: $P(\tau_a\le T)=2\Phi\!\left(-\frac{a}{\sigma\sqrt T}\right)$.

- **Source:** standard first-passage/inverse-Gaussian result; corrected in prior research.
- **Numerical check:** $a=0.1823216,\nu=0.08,\sigma=0.20,T=1$ → ≈0.5011 (drifted). Driftless with same $a,\sigma,T$ → ≈0.3624. These differ materially; the shortcut could not produce both.
- **Edge cases:** $\nu=0$ (use limit/stable form); $a\le0$ (already at/above target → probability 1); $T\to\infty$ with $\nu>0$ → 1; negative $\nu$ → <1 asymptotically; discrete monitoring differs.
- **Unit tests:** range $[0,1]$; $T\to\infty$ limit; $\sigma\to0$ limit; Monte Carlo cross-check; driftless limit consistency.
- **Conditional arrival time:** given a hit by $T$, the conditional mean is **not** $a/\nu$; it requires the truncated inverse Gaussian. Do not report $a/\nu$ as the conditional mean. DERIVED caution.
- **Financial interpretation:** target-hit probability under GBM/continuous monitoring; not a price forecast.

---

## C05 — Original signed CQR versus zero-clipped variants; finite-sample quantiles

**Original error:** conflating the signed conformity score with a zero-clipped variant, and being imprecise about the finite-sample order-statistic rank.

**Correct statements:**
- Signed score: $E_i=\max(\hat q_{\alpha/2}(X_i)-Y_i,\;Y_i-\hat q_{1-\alpha/2}(X_i))$.
- Interval: $[\hat q_{\alpha/2}(X_{n+1})-Q_{1-\alpha}(E;I_2),\ \hat q_{1-\alpha/2}(X_{n+1})+Q_{1-\alpha}(E;I_2)]$, with $Q$ the $\lceil(1-\alpha)(n_2+1)\rceil$-th order statistic (with the paper's convention).
- Theorem 1 bound: coverage $\ge1-\alpha$, and if scores are a.s. distinct, coverage $\le1-\alpha+1/(n_2+1)$.
- Zero-clipping $E_i^+=\max(0,E_i)$ is a **variant**; it can improve efficiency but generally does not inherit the exact finite-sample guarantee unless the calibration/quantiles are adjusted. Treat as experimental and validate coverage empirically.

- **Source:** Romano, Patterson, Candès, CQR, pp. 5–6 (eqs. 9–11, Theorem 1, Algorithm 1); `VERIFIED`.
- **Numerical check:** $\hat q_{lo}=98,\hat q_{hi}=102,Y=105$ → $E=\max(-7,3)=3$. With $n_2=9,\alpha=0.1$, rank $=\lceil0.9\times10\rceil=9$ (the 9th of 9).
- **Edge cases:** quantile crossing (lo > hi); ties (weaken the sharper bound); $n_2$ small; zero-clipping changes the score distribution and can lose the guarantee.
- **Unit tests:** signed-score formula; rank formula; coverage simulation under exchangeability; a test that zero-clipping changes coverage and is flagged as a variant.
- **Financial interpretation:** signed scores account for both tails; clipping is not automatically safe.

---

## C06 — Split-conformal finite-sample quantiles and the inflated-quantile lemma

**Original error:** being imprecise about the rank/order statistic and the inflated quantile $(1+1/n)\alpha$.

**Correct statements:** for split conformal with absolute residuals, $Q_{1-\alpha}$ is the $\lceil(1-\alpha)(n_2+1)\rceil$-th smallest score (convention-dependent at the boundary). Lemma 2 (inflated quantiles): for exchangeable $Z_1,\dots,Z_{n+1}$,
$$P(Z_{n+1}\le \hat Q_n((1+1/n)\alpha))\ge\alpha,$$
with the upper bound $\alpha+1/n$ when distinct. This is the mechanism behind the CQR bound.

- **Source:** CQR Appendix A, Lemmas 1–2, pp. 18–19; `VERIFIED`.
- **Numerical check:** $n=9,\alpha=0.1$: $(1+1/9)\times0.1=0.1111$; the empirical quantile at that level is used in the proof. Rank formula for the interval: $\lceil0.9\times10\rceil=9$.
- **Edge cases:** ties; small $n$; discrete distributions; the distinction between the lower and right quantile functions.
- **Unit tests:** verify the rank; verify Lemma 2's inequality by simulation; verify that using $n$ instead of $n+1$ changes the bound.
- **Financial interpretation:** the finite-sample correction matters at small calibration sizes; with large $n$ it is negligible but should still be implemented.

---

## C07 — ACI Proposition 4.1: exact finite-time bound and notation

**Original issue:** an extraction ambiguity between an additive "+η/T" form and a "/(η·T)" form, and uncertainty about learning-rate factors and quantile conventions.

**Correct approach:** quote the proposition exactly from Gibbs & Candès, "Adaptive Conformal Inference Under Distribution Shift," NeurIPS 2021, Proposition 4.1, and implement the update exactly as stated:
$$\alpha_{t+1}=\alpha_t+\gamma(\alpha-\text{err}_t)$$
with the paper's bound on cumulative coverage error. Record the page/equation number. `VERIFIED` that the update form is as stated; the exact bound expression must be transcribed from the source (not paraphrased) in the implementation guide.

- **Assumptions:** a sequence of predictions; miss indicator; step size; the paper's conditions.
- **Numerical check:** arithmetic of the update (e.g. $\alpha=0.1,\gamma=0.01,\alpha_1=0.1,\text{err}=1$ → $\alpha_2=0.091$).
- **Edge cases:** $\gamma$ size; clipping to $[0,1]$ (and what clipping does to the guarantee); delayed/overlapping outcomes; infinite sets.
- **Unit tests:** update arithmetic; no silent clipping in a guarantee-critical path; delayed-outcome handling; a test that the bound's assumptions are logged.
- **Financial interpretation:** ACI is adaptive coverage control, not per-period guarantee.

**Status:** the update rule is `VERIFIED`; the exact bound transcription is `UNVERIFIED` until the source page is quoted verbatim in the implementation guide.

---

## C08 — Conformal PID Propositions 1 and 2: denominators, assumptions, separation

**Original error:** ambiguity about denominators ($\eta T$ vs $\eta$), saturation functions, and whether the PID replaces conformal calibration.

**Correct statements:** the PID controller updates a coverage-related state using proportional/integral/derivative terms with saturation; Propositions 1 and 2 provide bounds under the paper's assumptions; denominators $\eta T$ were confirmed in prior reading. The PID is a **control** mechanism layered on conformal prediction; it does not by itself create a finite-sample guarantee.

- **Source:** Angelopoulos, Candès, Tibshirani, NeurIPS 2023, Propositions 1–2; `VERIFIED` at the level of prior reading, with exact expressions to be quoted in code.
- **Numerical check:** illustrative controller behavior; verify that the integral term accumulates error and the derivative term responds to change; verify saturation keeps the state valid.
- **Edge cases:** large gains/instability; saturation interaction; distinguishing PID from quantile tracking; assumptions for the bounds.
- **Unit tests:** controller reduces cumulative error in a synthetic drift; parameter sensitivity; a test that the conformal calibration step is still present.
- **Financial interpretation:** optional adaptive controller; baseline remains split conformal.

---

## C09 — Weighted conformal: coverage-gap bound, residual-space TV, randomization

**Original error:** treating weighted/nonexchangeable conformal as unconditionally valid, and omitting the randomization requirement and the assumptions.

**Correct statements:** Barber et al. show a coverage-gap bound of the form
$$\text{gap}\le \sum_i \tilde w_i\, d_{\mathrm{TV}}(R(Z),R(Z_i))$$
under the paper's conditions, with a deterministic inequality $\sum_{i\in S(r)}w_i\le\alpha$ for the "strange" set. Full conformal requires a randomized index $K$; the bound is worst-case and can be loose. The contamination variant gives a multiplicative gap $\alpha'=(1-\epsilon)\alpha+\alpha\epsilon$ under independence and a symmetric algorithm, with $d_{\mathrm{mix}}\ge d_{TV}$ and possible divergence between the two distances.

- **Source:** Barber, Candès, Ramdas, Tibshirani, "Conformal Prediction Beyond Exchangeability," pp. 29–31, 38–45 (Theorems 2, 5; eqs. 20–30; contamination discussion); `VERIFIED`.
- **Numerical check:** with $\alpha=0.1$ and weighted TV sum $0.02$, the floor is $0.88$ (worst case, not observed coverage). Verify the deterministic inequality on random weights. Verify the multiplicative gap formula on a small contamination example.
- **Edge cases:** ties; randomization; weights depending on the test point; $d_{\mathrm{mix}}$ vs $d_{TV}$ divergence; bound >1 clamping is a separate decision.
- **Unit tests:** weighted quantile; deterministic inequality; randomization draw; contamination multiplicative gap; a test that the bound is not reported as observed coverage.
- **Financial interpretation:** the gap quantifies non-exchangeability risk; it is a diagnostic, not a calibrated width.

---

## C10 — EnCQR coverage assumptions

**Original issue:** EnCQR results were treated as verified when the results section was not fully re-read.

**Correct status:** EnCQR is an ensemble/adaptive conformal quantile variant; its coverage guarantee depends on the base conformal members and the ensemble/calibration design. Table II results are `REPORTED`, not independently re-derived.

- **Action:** do not cite EnCQR empirical results as established; re-read the paper's results/theorems before adoption. `UNVERIFIED` for specifics.
- **Unit test (if implemented):** verify the ensemble calibration procedure and empirical coverage under exchangeability; verify that the guarantee is not claimed without assumptions.

---

## C11 — Original SPCI versus approximations

**Original issue:** SPCI (sequential predictive conformal inference) can undercover under drift until $\alpha$ is adjusted; approximations may not preserve the guarantee.

**Correct status:** SPCI is a sequential/online conformal method; its guarantee is sequential/averaged under assumptions, not unconditional per-period coverage. Any implementation must follow the original update and state the averaging window. `REPORTED`/partially verified; exact theorem to be re-read.

- **Action:** do not substitute an ad-hoc approximation for the original update without re-deriving the guarantee; if an approximation is used, label it and validate coverage.
- **Unit tests:** coverage over a long sequence under a synthetic drift; check for undercoverage and adjust/flag; verify the averaging window matches the claim.

---

## C12 — Effective sample size under positive and negative autocorrelation

**Original error:** using a single effective-sample-size formula without distinguishing positive/negative autocorrelation and without flagging the AR(1) approximation.

**Correct treatment:** for stationary AR(1) with autocorrelation $\rho$,
$$\text{DEFF}\approx\frac{1+\rho}{1-\rho},\qquad n_{\text{eff}}\approx n\frac{1-\rho}{1+\rho}.$$
Negative $\rho$ reduces DEFF (the approximation can go below 1); strong or non-constant autocorrelation violates the approximation. For overlapping $h$-period returns, $n_{\text{eff}}\approx n/h$ is a planning heuristic, not an exact result.

- **Source:** standard time-series/effective-sample-size result; DERIVED/standard.
- **Numerical check:** $n=1000,\rho=0.3$ → DEFF 1.857, $n_{\text{eff}}\approx538.5$; $\rho=0$ → 1; $\rho=-0.5$ → DEFF $0.5/1.5=0.333$ (approximation).
- **Edge cases:** non-AR(1) dependence; heteroscedasticity; overlapping returns; small $n$.
- **Unit tests:** formula checks; AR(1) simulation of the mean variance; $\rho=0$ and negative-$\rho$ cases; a test that overlapping-return effective size is not the raw count.
- **Financial interpretation:** evidence strength scales with $n_{\text{eff}}$, not raw observations.

---

## C13 — Moving-block bootstrap assumptions

**Original error:** implying the moving-block bootstrap is universally valid.

**Correct treatment:** the moving-block bootstrap is a dependent-data resampling method with assumptions (approximate stationarity, block length reflecting dependence, a consistent statistic). Block length too small understates dependence; too large leaves too few blocks. It is not a fix for nonstationarity or model misspecification.

- **Source:** standard bootstrap theory; DERIVED/standard.
- **Numerical check:** block construction/length; bootstrap sample size; a simple dependent simulation where the block bootstrap interval covers more often than the i.i.d. bootstrap.
- **Edge cases:** nonstationarity; circular vs non-circular; small $n/b$; statistic sensitivity.
- **Unit tests:** block lengths; sample size; coverage simulation; a test that the block length is reported.
- **Financial interpretation:** use for uncertainty under dependence; not a substitute for causal identification.

---

## C14 — Newey–West/HAC: dependence assumptions and lag choice

**Original error:** implying HAC corrects all dependence or that any lag length is fine.

**Correct treatment:** HAC corrects standard errors for autocorrelation/heteroscedasticity under stationarity/ergodicity and a truncation lag $L$ with Bartlett weights; it does not fix misspecification or look-ahead bias. Lag choice affects bias/variance; with overlapping horizons, $L$ should reflect the overlap.

- **Source:** standard HAC; DERIVED/standard.
- **Numerical check:** Bartlett weights $w_\ell=1-\ell/(L+1)$; the worked example $\hat\Gamma_0=1,\hat\Gamma_1=0.2,L=1$ → $\hat\Omega=1.2$.
- **Edge cases:** small samples; $L$ sensitivity; symmetry; HAC not guaranteed ≥ HC0 in every configuration.
- **Unit tests:** weights; example; symmetry; lag-sensitivity; a test that HAC is not used to mask look-ahead leakage.
- **Financial interpretation:** valid inference under conditional dependence; not a license for spurious regression.

---

## C15 — Multiple hypothesis testing: Holm, BH, and dependence assumptions

**Original error:** treating BH as valid under arbitrary dependence.

**Correct statements:** Bonferroni controls FWER under arbitrary dependence. Holm is a step-down FWER procedure, uniformly more powerful than Bonferroni, also without independence. BH controls FDR under independence or positive dependence (PRDS); under arbitrary dependence it needs a correction (e.g. Benjamini–Yekutieli) or a dependence-aware procedure.

- **Source:** standard multiple-testing theory; DERIVED/standard.
- **Numerical check:** $m=4,\alpha=0.05$, p $[0.01,0.04,0.03,0.20]$: BH rejects only the first (thresholds $0.0125,0.025,0.0375,0.05$); Holm rejects the first then stops. Verify.
- **Edge cases:** dependence; p-value validity under overlapping observations; pre-registration; the difference between FWER and FDR.
- **Unit tests:** BH/Holm/Bonferroni steps; a simulation with dependence checking the BH assumption; a test that the correction method is recorded.
- **Financial interpretation:** many tests → false discoveries; correct before claiming edge.

---

## C16 — Temperature scaling and the absence of guaranteed out-of-sample ECE improvement

**Original error:** implying temperature scaling reliably improves ECE.

**Correct statement:** temperature scaling fits $T$ by minimizing NLL on a calibration set; it can improve NLL and sometimes ECE, but there is **no guarantee** of out-of-sample ECE improvement, and it can hurt, especially with small calibration sets or distribution shift. It changes confidence, not information.

- **Source:** Guo et al., ICML 2017; `VERIFIED` at the level of prior reading; the no-guarantee point is standard.
- **Numerical check:** softmax before/after temperature on a small logit vector; verify NLL can improve while ECE changes in either direction on a synthetic set.
- **Edge cases:** small calibration set; shift; $T\to\infty$ (uniform); $T\to0$ (one-hot); fitting on test leaks.
- **Unit tests:** softmax; temperature ordering; NLL computation; a leakage test that fitting on test is flagged; a test that ECE improvement is not asserted as guaranteed.
- **Financial interpretation:** use temperature only with validation and reporting; report NLL and ECE together.

---

## C17 — Effective sample size for overlapping returns (heuristic discipline)

**Original error:** presenting $n/h$ as an exact correction.

**Correct statement:** for overlapping $h$-period returns, observations are dependent; $n_{\text{eff}}\approx n/h$ is a planning heuristic. The exact factor depends on the overlap structure and autocorrelation. Use the actual structure or a block/bootstrap approach for inference.

- **Source:** standard overlap/aggregation result; DERIVED/approximate.
- **Numerical check:** $n=252,h=5$ → ≈50.4 as a heuristic.
- **Edge cases:** small $n$ vs $h$; autocorrelation; non-Gaussian returns.
- **Unit tests:** heuristic computation; a test that the heuristic is labeled approximate; a block-bootstrap comparison.
- **Financial interpretation:** do not overstate evidence from overlapping observations.

---

## C18 — Selective prediction: published-only accuracy is biased

**Original error risk:** reporting accuracy only on forecasts that passed a reliability gate.

**Correct statement:** selective publication changes the evaluated population. Report coverage, abstention rate, risk on accepted, and the full ledger; compute published-only and full-population metrics separately, with disclosure. A single blended "accuracy" without disclosure is misleading.

- **Source:** selective classification (Geifman & El-Yaniv) and standard selection-bias reasoning; DERIVED.
- **Numerical check:** 100 predictions, 20 abstained, 80 accepted with 4 errors → published accuracy 0.95, coverage 0.80, published risk 0.05; full accuracy 0.96. Both must be reported.
- **Edge cases:** all abstained (undefined risk); small samples; non-monotone risk with threshold.
- **Unit tests:** coverage/risk arithmetic; a test that published-only accuracy differs from full accuracy and both appear; an all-abstained edge case.
- **Financial interpretation:** abstention is honest reporting; hiding withheld forecasts is not.

---

## C19 — Point-in-time information availability (event vs availability timestamps)

**Original error risk:** using event timestamps instead of information-availability timestamps.

**Correct rule:** a feature at decision time $t$ may use only data with `available_at <= t`. Event/announcement dates are not availability dates. Restatements, after-hours releases, and index-rebalance announcements have their own availability rules.

- **Source:** standard point-in-time/data-leakage discipline; DERIVED.
- **Numerical check:** earnings on $E$, released $E+1$ 16:00; a decision at $E$ close must not use it. Construct a leak test where shifting future data changes the feature and verify detection.
- **Edge cases:** time zones (IST/UTC); after-hours; restatements; corporate actions; index rebalancing announced vs effective.
- **Unit tests:** a deliberate future-data leak must be caught; a correctly point-in-time feature must show no future-dependent signal; timezone handling.
- **Financial interpretation:** point-in-time correctness is a prerequisite for backtest credibility.

---

## C20 — Previously flagged first-passage shortcut and conditional arrival time

**Original error:** using a simplified closed form for first-passage and reporting $a/\nu$ as the conditional mean arrival time.

**Correct:** use the inverse-Gaussian-based first-passage formula (C04). The unconditional mean first-passage time is $a/\nu$ (for $\nu\neq0$), but the **conditional** mean given arrival by $T$ is not $a/\nu$; it requires truncation. Label unconditional vs conditional explicitly.

- **Numerical check:** $a/\nu=0.1823216/0.08=2.279$ (unconditional mean) vs a conditional mean that depends on $T$ and is generally smaller/larger depending on conditioning; compute by numerical integration/simulation.
- **Edge cases:** $\nu=0$ (mean undefined/infinite for driftless passage); $\nu<0$ (finite mean only under conditions); $T$ small.
- **Unit tests:** unconditional mean via simulation; conditional mean via truncated integration; a test that the code does not return $a/\nu$ for the conditional case.
- **Financial interpretation:** distinguish "expected time to target" from "expected time given it arrives by date D".

---

## C21 — Coverage-gap bound arithmetic and interpretation

**Original error risk:** presenting a worst-case bound as expected coverage or forgetting the summation/randomization.

**Correct treatment:** the bound is a floor on coverage under assumptions: coverage $\ge 1-\alpha-\sum_i\tilde w_i d_{TV}(\cdot)$. It is not an observed coverage and can be very loose. Full conformal requires the randomized index $K$; the deterministic inequality applies to the strange set. Report assumptions and the bound, not a promise.

- **Numerical check:** $\alpha=0.1$, weighted TV sum $0.02$ → floor $0.88$; verify the weighted quantile and the strange-set inequality.
- **Edge cases:** bound >1; negative sums; weights not summing to 1; dependence on the test point; ties.
- **Unit tests:** bound computation; inequality; randomization; a test that the bound is labeled worst-case.
- **Financial interpretation:** use for risk communication, not as a calibrated interval width.

---

## C22 — Items still unverified (do not treat as settled)

1. Exact wording/expression of ACI Proposition 4.1 and PID Propositions 1–2: **transcribe verbatim** in the implementation guide; the update forms are verified, the bound expressions need exact transcription.
2. EnCQR Theorem II specifics: **unverified** (results not fully re-read).
3. SPCI exact theorem and averaging: **partially verified**; re-read before implementation.
4. Flow-based conformal empirical details: **reported**; theory to be re-read.
5. Upstox operational specifics not fetched directly (WebSocket host/path, Plus pricing, delisted coverage): **unverified** in the Upstox reference.
6. Any prior-art claim about named external systems: **unverified** without web access.

---

*End of Mathematical Corrections and Errata Log.*