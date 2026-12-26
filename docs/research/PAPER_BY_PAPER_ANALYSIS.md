# Paper-by-Paper Analysis

**Companion to:** `RESEARCH_PAPER_INVENTORY.md`
**Purpose:** for each paper, what problem it solves, how it contributes to MarketPrism AI, its foundations, implementation requirements, Indian-market suitability, limitations, and whether to adopt / modify / defer / reject.
**Labels:** `VERIFIED` (checked in this session or prior session against the source), `REPORTED` (source states a result; not re-derived), `DERIVED` (computed here), `ASSUMPTION`, `UNVERIFIED`.
**Rule:** no paper result is upgraded to "verified" merely because it was read once. Reported numbers stay `REPORTED` unless independently recomputed.

---

## 0. At-a-glance adoption table

| ID | Work | Primary contribution to MarketPrism | Decision |
|---|---|---|---|
| P01 | PLSTM-TAL | Reference for EEMD + autoencoder + attention sequence model; cautionary on reported accuracy | **REJECT as core**; learn only |
| P02 | Sequential Predictive CI | Sequential/online coverage concept; motivates drift-aware updating | **DEFER** (theory verified, implementation deferred) |
| P03 | Tampere thesis | Breadth of conformal + financial econometrics; synthesis source | **USE as reference**, not as evidence |
| P04 | Conformal TS Forecasting (NeurIPS 2021) | Canonical rolling-origin split conformal | **ADOPT (baseline)** |
| P05 | Conformal PID | Adaptive coverage control for nonstationarity | **ADOPT (optional controller)**; P1 |
| P06 | Flow-based conformal | Multi-dimensional predictive distributions | **DEFER** (experimental) |
| P07 | SES–DA-BiLSTM-BO | Hybrid signal decomposition + deep sequence model reference | **REJECT as core**; challenger only if benchmarks justify |
| P08 | EnCQR | Ensemble conformal quantile regression | **EXPERIMENTAL** challenger |
| P09 | Adaptive Conformal Inference | Online coverage under shift | **ADOPT (baseline)**; P1 |
| P10 | CQR | Adaptive-width intervals via quantile regression | **ADOPT (baseline)**; P1 |
| P11 | Selective Classification | Abstention framing and risk–coverage | **ADOPT (conceptual)** |
| P12 | Beyond Exchangeability | Coverage-gap bounds without exchangeability; weighted/nonexchangeable CP | **ADOPT (theory + gate)**; P1 |
| P13 | FinBERT | Financial text classification | **DEFER** (cost/benefit) |
| P14 | Calibration of Neural Nets | ECE/MCE, scaling methods, caveats | **ADOPT (evaluation method)**; P1 |
| P15 | Wavelet + CPSO + LightGBM | Feature decomposition + tuned GBDT reference | **EXPERIMENTAL challenger** only |
| P16 | SentiVol-GA | Sentiment–volatility fusion concept | **DEFER**; baselines missing |
| P17/P18 | Darapaneni et al. | Indian-market sentiment + DL reference | **REJECT as core**; cautionary |
| P19 | Singh (IJITEE) | Broad model comparison reference | **REJECT as core**; cautionary |

---

## P01 — PLSTM-TAL (Heliyon 2024)

**Problem:** predict direction/price behaviour of Nifty stocks from noisy, non-stationary financial sequences.

**Method (as reported):** Empirical Mode Decomposition (EEMD) to decompose the series; a contractive autoencoder to learn compact representations; a peephole LSTM; a temporal attention layer. Reported Nifty directional accuracy 0.8511 and PR-AUC 0.9281.

**What it contributes to MarketPrism:** a concrete illustration of decomposition + representation learning + attention for time series; a reminder that "high accuracy" in a single paper is not evidence of generalization.

**Mathematical foundation (conceptual):** EEMD decomposes into intrinsic mode functions; the autoencoder learns a lower-dimensional manifold; LSTM models temporal dependencies; attention weights timesteps. The attention mechanism is a weighted sum over hidden states, not a causal guarantee.

**Requirements:** multivariate or univariate price/volume history; carefully controlled timestamps (no lookahead); a naive baseline; multiple splits; transaction/realistic constraints if used for trading (not used here).

**Applicability to India:** plausible in principle, but the paper's reported gains must be validated on Indian data with point-in-time corporate-action-adjusted prices. No Indian-specific evidence is established by this paper alone.

**Leakage/overfitting risks:** sequence models on price levels can exploit near-term persistence; random splits leak future information; normalization on full data leaks; reporting accuracy without a naive baseline inflates perceived skill.

**Reproducibility:** architecture details are reported, but hyperparameter seeds, split rules and baseline comparisons need checking. `REPORTED`.

**Decision: REJECT as a core model.** Reasons: (a) no independent replication; (b) complexity without a demonstrated advantage over simple baselines; (c) risk of overfitting on short histories; (d) the platform's scientific position favors simple, auditable models with formal uncertainty. Keep as a **challenger** only if a pre-registered benchmark shows a real, dependence-aware improvement.

---

## P02 — Sequential Predictive Conformal Inference (Xu & Xie, ICML 2023)

**Problem:** maintain valid coverage over time for time-series forecasts when the distribution may shift, using a sequential (online) update rather than a single split.

**Method (as reported):** sequential predictive conformal inference; the coverage guarantee is framed over a sequence of predictions, with adaptation to shift.

**Contribution:** motivates a **drift-aware** coverage mechanism and supports the platform's drift monitoring; also warns that a fixed split can lose validity under persistent shift.

**Foundation:** conformal prediction with sequential updates; the key theoretical object is a bound on average/online coverage, not unconditional per-time coverage. Exact statement must be re-read before implementing.

**Requirements:** a sequence of scored predictions; a calibrated score; an update rule; a specified averaging window for the coverage claim.

**Indian suitability:** applicable to daily equity series if the score and update are implemented faithfully; intraday claims are not supported by this paper alone.

**Leakage/overfitting:** the update must use only past outcomes; adaptive quantiles can be gamed by aggressive tuning; averaging windows change the guarantee.

**Decision: DEFER** as an implementation. Use the concept for drift-aware monitoring; do not adopt a specific sequential rule without a pre-registered evaluation. Status: theory `VERIFIED` at the level of the paper's contribution; exact theorem statements `REPORTED` pending re-read.

---

## P03 — Tampere MSc thesis (86 pages)

**Problem:** conformal prediction for regression of financial time series, situating it in financial econometrics.

**What it contributes:** a broad synthesis covering CAPM/Fama–French, HAC, GARCH, split/Mondrian conformal, and an empirical study on four stocks (NVDA/JPM/GOOGL/KO, 2018–2024). Useful as a map of the field and for equation conventions.

**Foundation:** standard financial econometrics plus conformal prediction. The thesis is a **secondary** source: it summarizes and applies prior work; its empirical claims are not independent evidence for MarketPrism.

**Requirements:** the datasets used are not Indian market data in a way that transfers directly; the methods are transferable.

**Decision: USE as reference; do not cite its empirical results as MarketPrism evidence.** Its value is conceptual coverage and a source for equation numbering.

---

## P04 — Conformal Time-Series Forecasting (Stankeviciute, Alaa, van der Schaar; NeurIPS 2021)

**Problem:** produce prediction intervals for time-series forecasts with finite-sample coverage, using split conformal with rolling origins.

**Method (as reported):** Algorithm 1; Bonferroni joint coverage for multiple horizons; real datasets in Table 5.

**Contribution — HIGH:** this is the canonical baseline for the platform's split-conformal implementation on rolling-origin forecasts. It directly supports the 1D/5D/20D/60D horizon architecture and the multi-horizon joint-coverage consideration.

**Foundation:** split conformal; exchangeability of calibration and test scores; Bonferroni for joint coverage across horizons.

**Requirements:** a proper training set and a disjoint calibration set; a nonconformity score; a rolling origin; a defined coverage level per horizon and a joint coverage decision rule.

**Indian suitability:** methodologically transferable; empirical performance depends on data quality and market behavior.

**Leakage/overfitting:** the calibration set must be disjoint from training and from the evaluation origins; overlapping horizons require care; joint coverage via Bonferroni is conservative.

**Reproducibility:** algorithm is clear; exact hyperparameters and datasets are `REPORTED`.

**Decision: ADOPT as baseline.** P1 for implementation; P0 as the reference guarantee.

---

## P05 — Conformal PID Control (Angelopoulos, Candès, Tibshirani; NeurIPS 2023)

**Problem:** adapt a coverage-controlling mechanism over time under distribution shift, using a proportional–integral–derivative-style controller on the coverage error.

**Method (as reported):** Propositions 1 and 2; separation of proportional/integral/derivative control; saturation functions; denominators ηT confirmed.

**Contribution:** a principled way to update a quantile/coverage level when the realized coverage drifts, useful for daily retraining and monitoring.

**Foundation:** conformal prediction plus control theory. The PID term is a **controller**, not a finite-sample guarantee; the underlying conformal validity depends on exchangeability or an appropriate assumption.

**Requirements:** a stream of coverage errors; a step size; a target level; saturation/clipping rules; careful separation of the three control terms to avoid instability.

**Indian suitability:** applicable to daily series; the controller's parameters must be validated, not assumed.

**Leakage/overfitting:** using future coverage to update the current interval is legitimate only in an online/sequential sense; backtesting must simulate the update causally.

**Decision: ADOPT (optional).** P1: implement as a challenger/optional controller; P0 baseline remains split conformal with a fixed, validated level. Do not replace the finite-sample baseline with PID.

---

## P06 — Flow-based Conformal Prediction for Multi-dimensional Time Series (ICLR 2026)

**Problem:** conformal prediction for multi-dimensional time series, using flow-based models to represent complex predictive distributions.

**Contribution:** conceptual; relevant if the platform ever needs joint multi-horizon or multivariate intervals rather than per-horizon scalar intervals.

**Foundation:** normalizing/flow-based density modeling plus conformal calibration; the guarantee depends on the score's exchangeability and the calibration design.

**Requirements:** substantial data; multivariate alignment; a well-defined score; computational resources well beyond a CPU laptop baseline.

**Decision: DEFER (experimental).** Not suitable for the first production candidate. Status: method `VERIFIED` at a high level; empirical details `REPORTED`.

---

## P07 — SES–DA-BiLSTM-BO (IEEE Access 2024)

**Problem:** forecast high-frequency financial data using seasonal-empirical-mode decomposition, dual-attention BiLSTM, and Bayesian optimization.

**Contribution:** a reference for signal decomposition + sequence modeling + hyperparameter search; also a cautionary case where complexity can obscure baseline comparisons.

**Foundation:** decomposition (SES/EMD-like), BiLSTM sequence learning, dual attention, Bayesian optimization for hyperparameters.

**Requirements:** high-frequency data with correct execution timestamps; a naive baseline; multiple train/test windows; careful treatment of microstructure noise.

**Indian suitability:** not established; the paper's setting is not Indian-market-specific in a way that transfers.

**Leakage/overfitting:** high-frequency data makes timestamp leakage especially dangerous; Bayesian optimization on the test set is a classic leak; no naive baseline weakens claims.

**Decision: REJECT as core; EXPERIMENTAL challenger only.** P3.

---

## P08 — EnCQR

**Problem:** ensemble/adaptive conformal quantile regression to improve interval efficiency.

**Contribution:** an optional challenger for interval width, not a replacement for CQR/split conformal.

**Foundation:** ensemble of quantile models with conformal calibration; efficiency claims depend on the base learners and calibration design.

**Decision: EXPERIMENTAL.** P2/P3. Table II results were reported-not-reverified.

---

## P09 — Adaptive Conformal Inference (Gibbs & Candès)

**Problem:** maintain long-run coverage under distribution shift by adaptively updating the miscoverage level.

**Method (as reported):** ACI update rule; Proposition 4.1 finite-time bound; delayed feedback considerations.

**Contribution:** supports the platform's drift monitoring and adaptive calibration design. The finite-time bound is the key object; earlier notation ambiguity was resolved in `MATHEMATICAL_CORRECTIONS.md`.

**Foundation:** online update of the significance level; a bound on cumulative coverage error under assumptions; not a guarantee of coverage at every time point.

**Requirements:** a sequence of outcomes; an update rule; a target level; careful handling of delayed/overlapping outcomes.

**Indian suitability:** applicable to daily series; performance depends on shift characteristics.

**Decision: ADOPT (baseline for adaptive monitoring).** P1.

---

## P10 — Conformalized Quantile Regression (Romano, Patterson, Candès)

**Problem:** construct adaptive-width prediction intervals with finite-sample coverage by combining quantile regression with conformal calibration.

**Method (verified):** pinball loss (eq. 6); split conformal (eq. 8); signed conformity score (eq. 9); CQR interval (eq. 10); quantile level (eq. 11); Theorem 1 with bound `1−α+1/(n_I2+1)`; Theorem 2 separate-tail bounds; Algorithm 1; quantile-crossing discussion; Table 1; synthetic experiment eq. (18).

**Contribution — HIGH:** the primary interval method for the platform. It produces heteroscedastic-adaptive intervals and has a clean finite-sample guarantee under exchangeability.

**Foundation:** quantile regression via pinball loss; conformal calibration; signed scores that account for both under- and over-coverage.

**Requirements:** two quantile models (or a multi-quantile model); a disjoint calibration set; a score; a chosen α; handling of quantile crossing and ties.

**Indian suitability:** methodologically transferable; empirical interval quality must be measured on Indian data.

**Leakage/overfitting:** quantile models must be trained without the calibration set; full-sample tuning of nominal quantiles is allowed only if it does not use calibration outcomes in a way that breaks the guarantee (the paper notes tuning nominal quantiles does not invalidate coverage but can shorten intervals); ties invalidate the sharper bound.

**Reproducibility:** algorithm and equations are clear; exact experimental settings `REPORTED`.

**Decision: ADOPT (baseline).** P1 for CQR; P0 as the reference interval method.

---

## P11 — Selective Classification (Geifman & El-Yaniv, 2017)

**Problem:** decide when to classify and when to abstain, formalizing the rejection option.

**Contribution:** conceptual foundation for abstention and for framing coverage/risk. Modern risk–coverage curves and AURC build on this idea.

**Foundation:** a selective classifier with a rejection rule; risk on the retained subset; coverage as the retained fraction.

**Requirements:** a confidence/score; a threshold; a held-out set to calibrate the threshold; a specified risk target.

**Indian suitability:** conceptual; applies to any forecast with a reliability gate.

**Decision: ADOPT (conceptual).** P1 for the abstention design; note that the paper's formulation is not identical to modern risk–coverage evaluation, and both are documented separately.

---

## P12 — Conformal Prediction Beyond Exchangeability (Barber, Candès, Ramdas, Tibshirani; 63 pages)

**Problem:** provide coverage guarantees when exchangeability fails, using weights/tags and bounding the coverage gap by total variation distances.

**Method (verified across pp. 25–45):** nonexchangeable split/full conformal with weights and tags; Theorem 2 coverage-gap bound as a weighted sum of TV distances between residual vectors after swapping points; deterministic inequality `Σ_{i∈S(r)} w_i ≤ α`; weighted jackknife+ (Theorem 5) with the same style of bound; nonexchangeable cross-conformal; Huber contamination model with `d_mix`; discussion of additive vs multiplicative gaps; extension to general nonconformity scores (eqs. 28–30); leave-two-out residual matrix for jackknife+.

**Contribution — HIGH:** this is the intellectual basis for the platform's **"no unconditional distribution-free guarantee for non-exchangeable data"** position. It tells us exactly what can be claimed: a coverage gap bounded by a weighted TV sum, plus a randomization requirement for the index K in full conformal.

**Foundation:** conformal prediction with weighted empirical distributions; total variation distance; deterministic combinatorial inequalities; randomized index selection.

**Requirements:** a score; weights; a randomization mechanism; a TV-bound estimate or an argument; careful handling of ties and the K draw.

**Indian suitability:** directly relevant: daily equity returns are dependent and non-exchangeable, so the plain exchangeability guarantee is not literally true; the gap bound frames how much could be at stake.

**Leakage/overfitting:** the bound is worst-case and can be very loose; using it to claim practical validity is unwarranted. Weights must be fixed without using test outcomes.

**Decision: ADOPT (theory + reliability gate).** P1 for the gate design; P2 for weighted conformal implementation.

---

## P13 — FinBERT (Araci; arXiv:1908.10063v1)

**Problem:** financial sentiment classification using a BERT model fine-tuned on financial text.

**Method (as reported):** fine-tuned BERT; FiQA-2018 task; R² 0.55 for the regression-style task; layer/attention study; Tables 3–6.

**Contribution:** a reference for financial NLP; also a cost/benefit case study: a large pretrained model may not be worth its compute for a research-only product.

**Requirements:** labeled financial text; a training/inference budget; domain-appropriate evaluation; careful handling of duplicates and timestamps.

**Indian suitability:** FinBERT is English-centric; Hindi/Hinglish sentiment would require different models or translation, with additional error. Not established by this paper.

**Decision: DEFER.** P3. Use lightweight lexicon/supervised baselines first; revisit only if a measured need exists.

---

## P14 — On Calibration of Modern Neural Networks (Guo, Pleiss, Sun, Weinberger; ICML 2017)

**Problem:** measure and improve calibration of neural network outputs.

**Method (verified):** ECE/MCE definitions; reliability diagrams; temperature/vector/matrix scaling; isotonic regression; beta calibration; Table 1; Claim 1 and supplementary Table S2/S3.

**Contribution — HIGH for evaluation:** the platform must report calibration, not just accuracy. ECE/MCE and reliability diagrams are standard diagnostic tools.

**Foundation:** binning-based calibration error; proper scoring (NLL); post-hoc scaling fitted on a calibration set.

**Requirements:** a held-out calibration set; a sufficient sample size; a binning scheme; a proper scoring rule alongside ECE.

**Indian suitability:** evaluation methodology is market-agnostic; calibration must be measured on the target data.

**Critical caveat:** temperature scaling has **no guaranteed out-of-sample ECE improvement**; it can help NLL and sometimes ECE but can hurt on small calibration sets. Do not claim ECE improvement as a theorem.

**Decision: ADOPT (evaluation method).** P1. P1 for calibration reporting; P2 for learned scaling.

---

## P15 — Wavelet + CPSO + LightGBM (IEEE Access 14, 2026)

**Problem:** forecast stock prices using wavelet decomposition, a crow-swarm/particle hybrid optimizer, and LightGBM.

**Contribution:** a reference for decomposition + gradient-boosted trees + optimization; a challenger candidate, not a baseline.

**Reported:** Case F Nifty-50 RMSE 82.46, MAPE 0.229%, R² 0.888; SHAP; Diebold–Mariano; complexity.

**Requirements:** a defined decomposition level; an optimization budget; a strict split; a naive baseline; a dependence-aware test.

**Indian suitability:** Nifty-related reported results are closer to India than many papers, but the specific protocol must be checked.

**Leakage/overfitting:** hyperparameter optimization on the test set is a leak; decomposition must be causal (no future info in filtering); MAPE <0.23% on a short window is not a general claim.

**Decision: EXPERIMENTAL challenger.** P2/P3. Use only if a pre-registered benchmark beats the P0 baseline with dependence-aware tests.

---

## P16 — SentiVol-GA (Singh, Tunga, Kar)

**Problem:** fuse sentiment and volatility information with genetic-algorithm optimization for forecasting.

**Contribution:** a concept for sentiment–volatility fusion; useful to define the fusion question.

**Foundation:** sentiment features; volatility features; a genetic algorithm for weight/parameter optimization.

**Requirements:** aligned sentiment timestamps; a volatility measure; a strict split; baseline fusion comparisons (equal weights, simple regression).

**Critical caveat:** the paper admits static fixed-weight/optimization-only fusion baselines were excluded, so comparative claims are weakened.

**Decision: DEFER.** P3. Revisit only with proper baselines and timestamp alignment.

---

## P17/P18 — Darapaneni et al. (Indian markets; sentiment + deep learning)

**Problem:** predict stock prices using sentiment analysis and deep learning for Indian markets.

**Reported:** LSTM RMSE 38.19 best, BiLSTM 184.29 worse, Table 4 RMSE values; sentiment RF weak except HDFC Bank.

**Contribution:** an Indian-market reference, but with serious methodological caveats.

**Requirements:** point-in-time sentiment; causal features; a naive baseline; multiple splits.

**Leakage/overfitting:** random 80/20 splits; constant predictions after some days; no naive baseline. These limit any claim of skill.

**Decision: REJECT as core; use only as a cautionary example.** P3.

---

## P19 — Singh (IJITEE 2022)

**Problem:** a broad comparison of machine-learning models for stock market prediction.

**Contribution:** a map of model families; not a reliable basis for performance claims.

**Requirements:** a consistent protocol and baselines.

**Leakage/overfitting:** random splits; constant AdaBoost/RF predictions after 231/1244 days; no naive baseline.

**Decision: REJECT as core; cautionary.** P3.

---

## 6. Cross-paper synthesis

1. **Reported accuracy is not evidence.** Several papers report strong numbers without naive baselines, with random splits, or with constant-model failures. The platform's baseline requirement is therefore central, not optional.
2. **Conformal prediction is the strongest methodological thread.** CQR (P10), split conformal for time series (P04), ACI (P09), nonexchangeable bounds (P12), PID control (P05), EnCQR (P08), sequential inference (P02), flow-based (P06) all share a calibration concept. The platform should adopt the simple, guaranteed members and defer the complex ones.
3. **Exchangeability is an assumption, not a fact.** P12 is the most important corrective: the platform must state that its guarantee is conditional and that the coverage gap is bounded by a weighted TV term.
4. **Deep learning is not the default.** P01, P07, P17/P18 and P19 show complexity without reliable advantage. The platform's minimal architecture favors LR/RF/LightGBM with formal uncertainty.
5. **Sentiment NLP is deferred.** P13 and P16 are cost/benefit and baseline problems, not proof of edge.
6. **Calibration is an evaluation discipline.** P14 supplies the metrics; P10/P09/P12 supply the procedures.

---

*End of Paper-by-Paper Analysis.*