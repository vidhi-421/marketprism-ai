# Research Implementation Matrix (Traceability)

## Research validation from e1db6f6

| Check | Result | Evidence and limits |
|---|---|---|
| Panel integrity | PARTIAL | [Cloud diagnostics](../../KAGGLE_INTEGRATION_REPORT.md) detected possible gaps and missing point-in-time evidence. No targets from supplied feature files enter OHLCV records. |
| Date grouping | PASS | Cross-sectional splits support an explicit extra session embargo after the horizon purge. Tests keep all rows on a date together. |
| Bounded search | PASS | Three logistic C values (0.1, 1, 10) scored by Brier loss on the last fifth of the training slice, with a horizon purge plus one session. Scaling fits the inner prefix only. Synthetic tests perturb data after the slice. This diagnostic never changes model promotion. |
| External validation | BLOCKED | No licensed point-in-time benchmark or verified minute sample. Synthetic folds, calibration and conformal tests establish software behavior only. |

## Validation update from 3719ed5

| Component | Evidence | Limit |
|---|---|---|
| Purged daily benchmark | `backend/tests/test_kaggle_research.py` exercises 1D, 5D, 20D and 60D on 1,600 generated rows and checks label separation across three folds per horizon | Synthetic only |
| Calibration and uncertainty | Holdout comparisons include Brier, ECE/MCE, error and width checks, split and weighted conformal intervals and delayed adaptive coverage | No empirical coverage claim on real markets |
| Abstention | Independent history gates withhold 20D and 60D on this fixture. The authenticated dashboard with an empty release history withheld every horizon | No real model promoted |
| News | `backend/tests/test_newsapi.py` checks time ordering, freshness, deduplication, throttling, cache and redacted failure handling | Explanatory only, no predictive benefit measured |

See [Kaggle verification](../../KAGGLE_INTEGRATION_REPORT.md) for source and
authorization limits. Earlier milestone counts below are historical.

**Purpose:** connect research paper → technique → formula → algorithm → dataset → implementation spec → numerical test → acceptance criteria. Verify completeness: every paper accounted for, every essential equation documented, every algorithm specified, every technique tested, every pipeline stage with acceptance criteria, every limitation disclosed, every deferred technique justified.

---

## 1. Paper → technique → decision

| Paper | Key technique | Classification | Document |
|---|---|---|---|
| P01 PLSTM-TAL | EEMD + CAE + peephole LSTM + attention | REJECTED (core); challenger only | PAPER_BY_PAPER_ANALYSIS |
| P02 Sequential CI | Sequential/online coverage | DEFER | PAPER_BY_PAPER_ANALYSIS |
| P03 Tampere thesis | Conformal + econometrics synthesis | Reference only | RESEARCH_PAPER_INVENTORY |
| P04 Conformal TS (2021) | Rolling-origin split conformal | ADOPT (baseline) | CONFORMAL_PREDICTION_RESEARCH |
| P05 Conformal PID | PID coverage control | DEFER (PID) | CONFORMAL_PREDICTION_RESEARCH |
| P06 Flow-based conformal | Multi-dim predictive distributions | DEFER | CONFORMAL_PREDICTION_RESEARCH |
| P07 SES–DA-BiLSTM-BO | Decomposition + deep seq + BO | REJECT (core); challenger | PAPER_BY_PAPER_ANALYSIS |
| P08 EnCQR | Ensemble conformal quantile | EXPERIMENTAL | CONFORMAL_PREDICTION_RESEARCH |
| P09 ACI | Online coverage under shift | ADOPT | CONFORMAL_PREDICTION_RESEARCH |
| P10 CQR | Adaptive intervals | ADOPT | CONFORMAL_PREDICTION_RESEARCH |
| P11 Selective classification | Abstention framing | ADOPT (concept) | PREDICTION_RELIABILITY_AND_ABSTENTION |
| P12 Beyond exchangeability | Coverage-gap bounds | REFERENCE (no measured TV bound) | CONFORMAL_PREDICTION_RESEARCH |
| P13 FinBERT | Financial NLP | DEFER | FUNDAMENTAL_AND_SENTIMENT_RESEARCH |
| P14 Calibration (Guo et al.) | ECE/MCE, scaling | ADOPT (evaluation) | STATISTICAL_METHODS |
| P15 Wavelet+CPSO+LGBM | Decomposition + GBDT | EXPERIMENTAL challenger | ML_ALGORITHM_SPECIFICATIONS |
| P16 SentiVol-GA | Sentiment-volatility fusion | DEFER | FUNDAMENTAL_AND_SENTIMENT_RESEARCH |
| P17/P18 Darapaneni | Indian sentiment+DL | REJECT (core) | PAPER_BY_PAPER_ANALYSIS |
| P19 Singh (IJITEE) | Broad model comparison | REJECT (core) | PAPER_BY_PAPER_ANALYSIS |

## 2. Formula → test → acceptance

| Formula | Document | Numerical test | Acceptance |
|---|---|---|---|
| Simple/log returns | MATHEMATICAL_FORMULAS §1 | Unit tests listed | Correct conversion; no mixing |
| GBM drift | MATHEMATICAL_FORMULAS §3 | C01 tests | $\mu$ vs $\nu$ never confused |
| VaR/ES | MATHEMATICAL_FORMULAS §5 | C03 tests | ES ≥ VaR; convention stated |
| First-passage | MATHEMATICAL_FORMULAS §6 | C04 tests | Probability in [0,1]; Monte Carlo cross-check |
| Effective sample size | MATHEMATICAL_FORMULAS §15 | C12 tests | $n_{\text{eff}}$ reported, not raw $n$ |
| Split conformal quantile | MATHEMATICAL_FORMULAS §11.1 | Rank formula | Check rank and infinite boundary |
| Signed CQR score | MATHEMATICAL_FORMULAS §11.2 | Score formula | Coverage simulation passes |
| ACI update | MATHEMATICAL_FORMULAS §12 | Update arithmetic | Cumulative error tracked |
| Weighted conformal gap | MATHEMATICAL_FORMULAS §14 | Inequality + randomization | Bound labeled worst-case |
| Calibration ECE | MATHEMATICAL_FORMULAS §19 | ECE arithmetic | Binning reported |

## 3. Algorithm → spec → test → acceptance

| Algorithm | Spec doc | Test | Acceptance |
|---|---|---|---|
| Naive baselines | ML_ALGORITHM_SPECIFICATIONS §1 | Constant/known-mean tests | Always reported as floor |
| Logistic regression | §2 | Separable/noise tests | Beats naive or flagged |
| Random forest | §4 | Nonlinear/noise tests | Beats naive or flagged |
| XGBoost/LightGBM | §5/§6 | Early-stopping, tuning tests | Beats naive with purged tuning |
| ARIMA/GARCH | §7/§8 | Recovery/whiteness tests | Diagnostic; no false edge |
| Quantile regression | §9 | Pinball/crossing tests | Intervals calibrated |
| Conformal (split/CQR) | CONFORMAL_PREDICTION_RESEARCH | Coverage simulation | Measure held-out coverage and uncertainty |
| Selective prediction | PREDICTION_RELIABILITY_AND_ABSTENTION | Coverage/risk tests | Published/withheld both reported |
| Drift detection | ML_ALGORITHM_SPECIFICATIONS §17 | Synthetic shift tests | Triggers per pre-registered rules |

## 4. Pipeline stage → acceptance (summary)

All 22 stages have acceptance criteria in `AUTOMATED_22_STAGE_ML_PIPELINE.md`. Key gates: Stage 5 (corrupted batch rejected), Stage 6 (leak tests), Stage 9 (no test tuning), Stage 15 (holdout untouched), Stage 18 (eligibility rules), Stage 19 (ledger complete), Stage 22 (rollback restores state).

## 5. Implementation review against 10a131f and this integration

Sections 1 through 4 record research recommendations and proposed tests.
Inventory IDs P17 and P18 correspond to the duplicate files p10.pdf and p11.pdf.
The following results use local fixtures. No paper performance was reproduced.

| Research area | Engineering evidence under backend/app/services | Verification and limits |
|---|---|---|
| Returns, technicals, fundamentals, uncertainty | analytics.py, technical.py, fundamentals_intel.py | PASS on fixtures. Empirical ES integrates fractional threshold mass. Signed loss and display floors are distinct. Target arrival uses sampled paths. Continuous first-passage validation remains open. |
| Baselines, logistic, forests, boosting, ensemble | quant.py, ensemble.py, research_models.py | PASS on synthetic evaluation paths. Separate fit, probability calibration, interval calibration, selection and holdout. Recheck both classes after each fold split. No production ranking. |
| ARIMA, GARCH and quantile challengers | research_models.py, kaggle_research.py | PARTIAL. Diagnostic models only. Parameter stability, residual checks and incremental value on approved data remain open. |
| P02, P04, P08 to P10, P12 | conformal.py | PASS for split rank, signed CQR, delayed ACI and weighted approximation with unit test mass. Infinite intervals withhold evidence. Lag regression is SPCI-inspired. Full SPCI, EnCQR and shift bounds remain experimental. |
| P11 and P14 | conformal.py, kaggle_research.py | PASS on fixtures. Reject invalid probabilities. Report nonempty bins, ECE, MCE and withheld counts. AURC sums risk times additional accepted mass at each tied threshold. aurc_raw remains the partial grid trapezoid. |
| Statistical uncertainty | kaggle_research.py | Selected holdout accuracy and interval hits use moving blocks of max(5,h) consecutive origins if two blocks fit. IID Wilson is a reference. Block length sensitivity and out-of-time performance are NOT TESTED on market data. |
| Stages 1 to 6 | quant.py, kaggle_research.py | PASS on local provenance, calendar, integrity, split and leakage fixtures. Licensed point-in-time data BLOCKED. |
| Stages 7 to 18 | quant.py, conformal.py, releases.py | PARTIAL. Purged folds, calibration, drift, baseline and abstention tests. Independent real benchmark and threshold sign-off BLOCKED. |
| Stages 19 to 22 | post_upstox_pipeline.py, releases.py and PostgreSQL tests | PARTIAL. Mock stage sequence, fail-closed handlers, per-horizon withholding and local persistence. Hosted scheduling, delivery and recovery NOT TESTED. |
| P01, P03, P05 to P07, P13, P15 to P19 | See paper decisions above | Literature references or challengers. No new neural, decomposition, sentiment, flow or PID model enabled. Require dated inputs, purged comparisons and incremental benefit before adoption. |

See `tests/test_research_integration.py`, `tests/test_scientific.py`,
`tests/test_quant.py` and `tests/test_pre_upstox_readiness.py` under backend.
For the verification totals see [READINESS](../../READINESS.md).
[Split conformal](https://arxiv.org/abs/2107.07511) relies on exchangeability.
[Time weighting](https://arxiv.org/abs/2202.13415) alone cannot establish
nominal coverage under arbitrary market drift.

## Daily v3 evidence review

| Component | Verified status |
|---|---|
| Baselines and calibration | PASS on fixtures. Both validation and holdout must improve accuracy and Brier over frequency and persistence. Require ECE at most 0.10, finite positive width and at least 80% empirical split coverage for nominal 90% intervals. MCE is diagnostic. |
| Stability and leakage | PASS on fixtures. Each of three chronological refits must improve Brier against both baselines and reach 80% coverage. Recheck purged fold boundaries, at least 30 horizon-spaced holdout origins and class support during fitting. Spacing does not prove independence. |
| Registry | PASS locally. Recheck split and fold evidence before promotion. Missing or contradictory evidence blocks approval. Keep older model versions separate. |
| Kaggle | PASS on fixtures. Validation-only soft vote, baseline differences, split, weighted, adaptive and CQR diagnostics, reliability bins and moving blocks. Real metrics BLOCKED. |
| Staging | NOT TESTED remotely. Local catalog fixtures exercise optional ledger key and permission drift. |

The [benchmark report](../../KAGGLE_INTEGRATION_REPORT.md) records observation thresholds and approval requirements.
