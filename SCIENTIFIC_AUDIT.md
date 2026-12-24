# MarketPrism AI — Scientific Research Audit Matrix

Updated: 2026-12-25 · Baseline: `82e8adb9d18e03e6db72b97f64166fb8daac4543`

| Research Technique | Classification | Location / Scientific Rationale |
|---|---|---|
| **Split Conformal Prediction** | **IMPLEMENTED (experimental)** | [conformal.py](backend/app/services/conformal.py) (`split_conformal_fit` / `predict`). Finite-sample quantile `ceil((n+1)(1-α))/n`; disclaimer notes exchangeability caveat on financial series. |
| **Conformalized Quantile Regression (CQR)** | **IMPLEMENTED (experimental)** | `conformal.py` (`cqr_fit` / `predict`), Romano, Patterson & Candès (2019) adaptive intervals paired with `research_models.quantile_regression_bands`. |
| **Adaptive Conformal Prediction (ACI)** | **IMPLEMENTED (experimental)** | `conformal.py` (`adaptive_conformal_sequence`), Gibbs & Candès (2021) online `α_t` adaptation under distribution shift (strictly causal). |
| **Sequential Predictive Conformal Inference** | **IMPLEMENTED (experimental)** | `conformal.py` (`weighted_conformal_quantile`), causal exponentially time-decayed residual weighting handling regime shifts. |
| **Risk-coverage curves & AURC** | **IMPLEMENTED** | `conformal.py` (`risk_coverage_curve`), evaluates accuracy/Brier/risk vs coverage across confidence thresholds with Wilson CIs. |
| **Selective prediction (abstention)** | **IMPLEMENTED** | Enforced in `quant.py`, `releases.py`, `ensemble.py`, and `conformal.py` (never weakened). |
| **SVM & SGD forecasting baselines** | **IMPLEMENTED (experimental)** | [cross_sectional.py](backend/app/services/cross_sectional.py) (`svm_and_sgd_baselines`), calibrated `LinearSVC` + `SGDClassifier(log_loss)`. |
| **FinBERT financial sentiment** | **DEFERRED** | Requires ~440 MB+ PyTorch/HuggingFace runtime, GPU for batch throughput, and Indian/Hinglish filing domain validation. Lightweight deterministic `lexicon_baseline` is provided instead until real filing benchmarks justify FinBERT. |
| **LSTM with temporal attention** | **DEFERRED** | Deep sequential networks overfit severely on small single-stock daily EOD samples (`< 3,000` rows) and violate CPU-first reproducibility. Revisit only if pooled authorized multi-year datasets beat Logistic/SVM/XGBoost/LightGBM on purged holdout. |
| **Wavelet feature extraction** | **IMPLEMENTED (experimental)** | `cross_sectional.py` (`haar_wavelet_features`), dependency-free causal 2-level orthogonal Haar DWT energy decomposition (energy-conserving, zero look-ahead). |
| **Fundamental + technical feature fusion** | **IMPLEMENTED** | [fundamentals_intel.py](backend/app/services/fundamentals_intel.py) (`fuse_point_in_time_features`), enforces strict `known_at <= as_of`. |
| **Macroeconomic + sentiment feature fusion** | **IMPLEMENTED** | `fundamentals_intel.py` (`fuse_point_in_time_features` + `analyze_news_batch`), blocks future publications (`published_at > as_of`). |
| **Sector-specific fundamental analysis** | **IMPLEMENTED** | `fundamentals_intel.py` (`sector_evaluation`), tailored metric checklists for Banking/NBFC, IT/Services, Manufacturing/Auto, and General. |
| **Financial event-study methodology** | **IMPLEMENTED** | `fundamentals_intel.py` (`event_study_car`), mean-adjusted AR/CAR with strict pre-event estimation window and `|t| >= 2` statistical flag (no causal claim without evidence). |

## Cross-Sectional Learning Assessment (`20D` & `60D` Horizons)

- **Why single-stock `60D` abstains**: Under `quant.py`'s strict 20% holdout and ≥ 30 non-overlapping origin rule, single-stock `60D` needs **8,810 daily sessions (~35 trading years)**, and `20D` needs **2,970 sessions (~11.8 years)**.
- **Safe pooled cross-sectional rule**: Pooling *N* stocks increases training diversity, **NOT** the count of independent calendar origins (`effective_independent_dates` counts unique dates spaced by `horizon` — 500 correlated stocks on the same day count as **1** date!).
- **Implemented safeguards** (`cross_sectional.py`):
  - `date_grouped_purged_splits`: keeps every stock on the same calendar date in one split and purges `horizon` trading dates at every boundary.
  - `survivorship_audit`: flags active-only universes explicitly so missing delisted stocks never inflate backtest metrics.
  - Single-stock `quant.py` gates remain completely untouched.

