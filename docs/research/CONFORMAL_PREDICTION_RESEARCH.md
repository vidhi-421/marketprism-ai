# Conformal Prediction Research

**Purpose:** compare conformal methods for the platform: score, calibration, guarantee, assumptions, limitations, financial suitability.

**Core position:** conformal prediction provides finite-sample, distribution-free coverage under exchangeability. For non-exchangeable (financial) data, the guarantee becomes a (possibly loose) bound. Do not claim unconditional distribution-free coverage for arbitrary non-exchangeable data.

---

## 1. Comparison table

| Method | Score | Calibration | Guarantee (under assumptions) | Assumptions | Limitations | Suitability |
|---|---|---|---|---|---|---|
| Split conformal (abs residual) | $|Y-\hat\mu(X)|$ | Inflated empirical quantile | $\ge 1-\alpha$ (marginal) | Exchangeability; disjoint calibration | Fixed width; marginal not conditional | P0 baseline |
| Split conformal (locally adaptive) | $|Y-\hat\mu|/(\hat\sigma+\rho)$ | As above | $\ge 1-\alpha$ | As above + scale estimate | Training/calibration residual mismatch can inflate | P2 |
| CQR | $\max(\hat q_{lo}-Y,\;Y-\hat q_{hi})$ | As above | $\ge 1-\alpha$; $\le 1-\alpha+1/(n+1)$ if distinct | Exchangeability; quantile models | Quantile crossing; ties | P1 primary |
| CQR separate tails | Two one-sided scores | Two quantiles | $\ge 1-\alpha_{lo}$ and $\ge 1-\alpha_{hi}$ | As above | Slightly longer intervals | P1 variant |
| Full conformal | Any | Refit over all points | $\ge 1-\alpha$ | Exchangeability; symmetric algorithm | Computationally expensive | P2/P3 |
| Weighted/nonexchangeable conformal | Any | Weighted quantile | Gap $\le \sum \tilde w_i d_{TV}$ | Weights fixed; randomization for full conformal | Loose bound; assumptions | P1 theory/P2 impl |
| ACI | Coverage-error update | Online level | Finite-time bound on cumulative error | Paper's conditions | Controller, not per-period guarantee | P1 |
| Conformal PID | PID on coverage error | Online level | Propositions 1–2 bounds | Paper's conditions; saturation | Controller; parameter sensitivity | P1 optional |
| EnCQR | Ensemble conformal | As CQR | Depends on members | Ensemble design | Results reported-not-reverified | P2/P3 |
| SPCI | Sequential predictive CI | Sequential update | Sequential/averaged under assumptions | Original update; averaging window | Undercoverage under drift until $\alpha$ adjusted | P2/P3 |
| Flow-based conformal | Flow-based score | Conformal on flow | Under flow assumptions | Substantial data/compute | Complex; deferred | P3 |

---

## 2. Split conformal (absolute residual) — details

- **Score:** $R_i=|Y_i-\hat\mu(X_i)|$.
- **Calibration:** $Q_{1-\alpha}$ = $\lceil(1-\alpha)(n_2+1)\rceil$-th smallest score.
- **Interval:** $[\hat\mu(X_{n+1})\pm Q]$.
- **Guarantee:** $\ge 1-\alpha$ under exchangeability; bound $1-\alpha+1/(n_2+1)$ if distinct.
- **Assumptions:** exchangeability; disjoint calibration; score computed without the test point; real-valued scores.
- **Limitations:** fixed width; marginal not conditional; exchangeability violated by time series (use gap bound).
- **Suitability:** P0 baseline for all horizons.
- **Numerical tests:** rank formula; coverage simulation; training-as-calibration invalidation (conceptual).

## 3. CQR — details

- **Score:** $E_i=\max(\hat q_{\alpha/2}(X_i)-Y_i,\;Y_i-\hat q_{1-\alpha/2}(X_i))$.
- **Calibration:** as split conformal on $E$.
- **Interval:** $[\hat q_{\alpha/2}(X_{n+1})-Q,\;\hat q_{1-\alpha/2}(X_{n+1})+Q]$.
- **Guarantee:** $\ge 1-\alpha$; $\le 1-\alpha+1/(n_2+1)$ if distinct.
- **Assumptions:** exchangeability; two quantile models (or multi-quantile); disjoint calibration.
- **Limitations:** quantile crossing; ties; zero-clipping is a variant with different guarantees.
- **Suitability:** P1 primary interval method.
- **Numerical tests:** signed score; coverage simulation; crossing detection; clipping-variant check.

## 4. Weighted/nonexchangeable conformal — details

- **Score:** any; weighted empirical distribution with weights $w_i$.
- **Calibration:** weighted quantile.
- **Guarantee:** coverage gap $\le \sum_i \tilde w_i d_{TV}(R(Z),R(Z_i))$ under the paper's conditions; deterministic inequality $\sum_{i\in S(r)}w_i\le\alpha$.
- **Assumptions:** weights fixed without test outcomes; randomization for full conformal index $K$; (for contamination) independence + symmetric algorithm.
- **Limitations:** bound can be loose; $d_{mix}\ge d_{TV}$ and they can diverge; not a calibrated width.
- **Suitability:** P1 theory + gate; P2 implementation.
- **Numerical tests:** weighted quantile; strange-set inequality; randomization; contamination multiplicative gap.

## 5. ACI — details

- **Update:** $\alpha_{t+1}=\alpha_t+\gamma(\alpha-\text{err}_t)$.
- **Guarantee:** finite-time bound on cumulative error (Proposition 4.1; exact expression to be transcribed verbatim).
- **Assumptions:** sequence of predictions; miss indicator; step size; paper's conditions.
- **Limitations:** controller, not per-period guarantee; delayed outcomes; clipping changes guarantee; infinite sets possible.
- **Suitability:** P1 for adaptive monitoring.
- **Numerical tests:** update arithmetic; cumulative-error reduction in synthetic drift; clipping test.

## 6. Conformal PID — details

- **Structure:** P/I/D control on coverage error with saturation.
- **Guarantee:** Propositions 1–2 bounds; denominators $\eta T$ confirmed.
- **Assumptions:** coverage-error stream; step size; saturation rules; underlying conformal assumption or explicit relaxation.
- **Limitations:** controller; parameter sensitivity; saturation interaction; not a replacement for conformal calibration.
- **Suitability:** P1 optional controller.
- **Numerical tests:** cumulative-error reduction; parameter sensitivity; conformal step still present.

## 7. Minimal production-candidate architecture

**Baseline (P0):** split conformal with absolute residual score, simple base model, fixed validated level. This is the reference guarantee.

**Production candidate (P1):** CQR with signed score + quantile regression (LightGBM or RF) + temperature scaling on calibration + ACI monitoring + selective prediction.

**Optional challengers (P2):** weighted conformal (if a non-exchangeability estimate is defensible), PID controller (if ACI is insufficient), EnCQR (after re-reading).

**Deferred (P3):** full conformal, flow-based, SPCI (until re-read and validated), locally adaptive conformal (until benchmarked).

**Rule:** do not adopt the most complex method by default. Adopt the simplest method that meets the coverage target with a defensible guarantee.

---

*End of Conformal Prediction Research.*