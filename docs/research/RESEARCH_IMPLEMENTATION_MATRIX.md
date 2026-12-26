# Research Implementation Matrix (Traceability)

**Purpose:** connect research paper → technique → formula → algorithm → dataset → implementation spec → numerical test → acceptance criteria. Verify completeness: every paper accounted for, every essential equation documented, every algorithm specified, every technique tested, every pipeline stage with acceptance criteria, every limitation disclosed, every deferred technique justified.

---

## 1. Paper → technique → decision

| Paper | Key technique | Classification | Document |
|---|---|---|---|
| P01 PLSTM-TAL | EEMD + CAE + peephole LSTM + attention | REJECTED (core); challenger only | PAPER_BY_PAPER_ANALYSIS |
| P02 Sequential CI | Sequential/online coverage | DEFER | PAPER_BY_PAPER_ANALYSIS |
| P03 Tampere thesis | Conformal + econometrics synthesis | Reference only | RESEARCH_PAPER_INVENTORY |
| P04 Conformal TS (2021) | Rolling-origin split conformal | ADOPT (baseline) | CONFORMAL_PREDICTION_RESEARCH |
| P05 Conformal PID | PID coverage control | ADOPT (optional) | CONFORMAL_PREDICTION_RESEARCH |
| P06 Flow-based conformal | Multi-dim predictive distributions | DEFER | CONFORMAL_PREDICTION_RESEARCH |
| P07 SES–DA-BiLSTM-BO | Decomposition + deep seq + BO | REJECT (core); challenger | PAPER_BY_PAPER_ANALYSIS |
| P08 EnCQR | Ensemble conformal quantile | EXPERIMENTAL | CONFORMAL_PREDICTION_RESEARCH |
| P09 ACI | Online coverage under shift | ADOPT | CONFORMAL_PREDICTION_RESEARCH |
| P10 CQR | Adaptive intervals | ADOPT | CONFORMAL_PREDICTION_RESEARCH |
| P11 Selective classification | Abstention framing | ADOPT (concept) | PREDICTION_RELIABILITY_AND_ABSTENTION |
| P12 Beyond exchangeability | Coverage-gap bounds | ADOPT (theory+gate) | CONFORMAL_PREDICTION_RESEARCH |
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
| Split conformal quantile | MATHEMATICAL_FORMULAS §11.1 | Rank formula | Coverage ≥ target on calibration |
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
| Conformal (split/CQR) | CONFORMAL_PREDICTION_RESEARCH | Coverage simulation | Coverage ≥ target |
| Selective prediction | PREDICTION_RELIABILITY_AND_ABSTENTION | Coverage/risk tests | Published/withheld both reported |
| Drift detection | ML_ALGORITHM_SPECIFICATIONS §17 | Synthetic shift tests | Triggers per pre-registered rules |

## 4. Pipeline stage → acceptance (summary)

All 22 stages have acceptance criteria in `AUTOMATED_22_STAGE_ML_PIPELINE.md`. Key gates: Stage 5 (corrupted batch rejected), Stage 6 (leak tests), Stage 9 (no test tuning), Stage 15 (holdout untouched), Stage 18 (eligibility rules), Stage 19 (ledger complete), Stage 22 (rollback restores state).

## 5. Completeness audit

- **Papers:** 18 unique works inventoried (`RESEARCH_PAPER_INVENTORY.md`); P10/P11 byte-identical duplicate noted.
- **Essential equations:** documented in `MATHEMATICAL_FORMULAS.md` with corrections in `MATHEMATICAL_CORRECTIONS.md`.
- **Essential algorithms:** specified in `ML_ALGORITHM_SPECIFICATIONS.md`.
- **Essential techniques:** numerical tests in `NUMERICAL_TEST_SPECIFICATIONS.md`.
- **Pipeline stages:** all 22 with acceptance criteria.
- **Limitations:** disclosed per document and in `FINAL_SCIENTIFIC_EVALUATION.md`.
- **Deferred techniques:** justified in `FINAL_SCIENTIFIC_EVALUATION.md`.
- **No omitted findings:** this matrix plus the inventory covers all 18 papers and all prior research threads.
- **No unsupported accuracy/novelty claims:** all claims labeled; reported results stay `REPORTED`.

---

*End of Research Implementation Matrix.*