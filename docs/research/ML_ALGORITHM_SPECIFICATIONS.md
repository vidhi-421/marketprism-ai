# ML Algorithm Specifications

**Purpose:** implementation-ready specifications for every candidate model. Each entry: objective, training, features, outputs, hyperparameters, validation, production limits, pseudocode, numerical tests.

**Labels:** `P0` mandatory baseline, `P1` production candidate, `P2` experimental challenger, `P3` deferred/unnecessary, `REJECTED`.

**Core rule:** no model is adopted because a paper reports high accuracy. Every model must beat the naive baseline on identical windows with dependence-aware uncertainty.

---

## 0. Common contract

- **Inputs:** point-in-time features with `available_at <= decision_time` (see `MATHEMATICAL_FORMULAS.md` §22).
- **Targets:** direction (up/down), magnitude (return), quantiles, and interval endpoints — never price levels as the primary target.
- **Splitting:** purged walk-forward 50/15/15/20 with purge $h$ between blocks and expanding-window folds (`quant.py:partitions`).
- **Calibration:** dedicated calibration block disjoint from training and evaluation.
- **Metrics:** accuracy, balanced accuracy, precision/recall/F1, MAE/RMSE, Brier, log loss, ECE, interval coverage/width, AURC, selective risk, AURC, regime/sector/horizon breakdowns.
- **Promotion:** per `releases.eligible` — non-abstained, drift ≤ 3, HISTORICAL_ONLY, strictly better Brier on validation and holdout, accuracy non-inferior on identical windows.

---

## 1. Naive and historical baselines (P0)

**Objective:** establish the floor. If a model cannot beat these, it has no edge.

- **Historical mean (return):** predict the mean return of the training window.
- **Last value / random walk:** predict 0% change (direction coin flip at 50%).
- **Seasonal naive:** repeat the last same-horizon return.
- **Logistic on basic features:** a linear classifier on a small feature set, as a sanity floor.
- **Training:** none beyond computing the mean; no hyperparameters.
- **Outputs:** point prediction (return or probability) and a naive interval (e.g. empirical quantiles).
- **Validation:** rolling-origin walk-forward; dependence-aware CI on the difference.
- **Production limits:** always computed and reported; the benchmark against which every model is judged.
- **Pseudocode:** `pred = train_returns.mean()` for all test points.
- **Numerical tests:** a constant series → 0%; a known mean → exact; a test that the baseline is always present in the report.

---

## 2. Logistic regression (P0/P1)

**Objective:** $P(y=1\mid x)=\sigma(w^\top x+b)$, minimize log loss with optional L1/L2.

- **Training:** gradient descent / lbfgs; standardize features on training only; class weights if imbalanced.
- **Features:** z-scored returns, momentum, volatility, simple ratios; all point-in-time.
- **Outputs:** probability of up move; expected return via a separate regression or derived.
- **Hyperparameters:** C (regularization), penalty (l1/l2/elasticnet), solver, class_weight, max_iter.
- **Validation:** walk-forward; Brier/ECE; coefficient stability across folds; feature importance (absolute coefficients) with caution.
- **Production limits:** linear boundary; no interaction modeling; can be miscalibrated (apply temperature scaling on a calibration block).
- **Pseudocode:** standard `LogisticRegression` with `StandardScaler` fit on training only; predict on test.
- **Numerical tests:** a linearly separable synthetic set → high accuracy; a pure-noise set → ~50% with wide CI; a test that standardization uses training stats only.
- **Financial interpretation:** an interpretable baseline with calibrated probabilities after scaling.

---

## 3. Linear / regularized regression (P0/P1)

**Objective:** minimize $\|y-Xw\|^2+\lambda\|w\|_p^2$ (ridge/lasso/elastic net) for return magnitude.

- **Training:** closed form or coordinate descent; scale features on training.
- **Outputs:** expected return estimate; can be converted to a probability via a link, but keep separate.
- **Hyperparameters:** alpha, l1_ratio, selection.
- **Validation:** walk-forward; MAE/RMSE; coefficient stability; shrinkage path.
- **Production limits:** linear; sensitive to collinear features; ridge is stable, lasso is sparse but unstable.
- **Numerical tests:** known linear DGP → recovers coefficients; pure noise → coefficients near 0; standardization test.
- **Financial interpretation:** magnitude forecasting is harder than direction; report both.

---

## 4. Random forest (P0/P1)

**Objective:** average of bootstrap-aggregated decision trees; captures nonlinearities and interactions without scaling.

- **Training:** bagging with random feature subsets; out-of-bag estimates for diagnostics only, not for final evaluation.
- **Features:** same point-in-time set; RF handles unscaled features.
- **Outputs:** probability (fraction of trees) or regression mean; quantiles via quantile forest variant for CQR.
- **Hyperparameters:** n_estimators, max_depth, min_samples_leaf, max_features, bootstrap.
- **Validation:** walk-forward; feature importance (permutation, not impurity) on validation; OOB is a diagnostic only.
- **Production limits:** can overfit on small samples; impurity importance is biased toward high-cardinality features; not inherently calibrated (apply scaling).
- **Pseudocode:** `RandomForestClassifier`/`Regressor` with permutation importance on validation.
- **Numerical tests:** a nonlinear DGP → RF beats linear; a pure-noise DGP → ~50% with wide CI; permutation importance sanity.
- **Financial interpretation:** robust baseline; good for heteroscedastic features.

---

## 5. XGBoost (P1)

**Objective:** gradient boosting of trees minimizing a loss (logloss for classification, squared error or quantile loss for regression).

- **Training:** sequential tree fitting on residuals; early stopping on a validation fold; learning rate shrinkage.
- **Features:** point-in-time; handles missing values natively (but treat missingness as a feature with care).
- **Outputs:** probability or return; quantiles via objective.
- **Hyperparameters:** n_estimators, max_depth, learning_rate, subsample, colsample_bytree, reg_alpha/lambda, min_child_weight, early_stopping_rounds.
- **Validation:** walk-forward; early stopping must use only past data; permutation importance.
- **Production limits:** prone to overfitting on small samples; early stopping can leak if misused; hyperparameter search must be purged/cross-validated, not on the test set.
- **Numerical tests:** a known DGP → beats RF on interactions; early-stopping behavior on synthetic noise; a test that early stopping uses validation, not test.
- **Financial interpretation:** strong challenger; treat as P1, not default, until benchmarked.

---

## 6. LightGBM (P1)

**Objective:** same as XGBoost but with leaf-wise growth and histogram-based splits; often faster on large tabular data.

- **Training:** similar; early stopping; categorical handling.
- **Hyperparameters:** num_leaves, max_depth, learning_rate, n_estimators, min_data_in_leaf, feature_fraction, bagging_fraction, lambda_l1/l2.
- **Validation:** same as XGBoost.
- **Production limits:** leaf-wise growth can overfit; needs min_data_in_leaf tuning; faster, so more iterations possible — guard against over-tuning.
- **Numerical tests:** speed/accuracy comparison on synthetic tabular data; a test that num_leaves is constrained.
- **Financial interpretation:** preferred over XGBoost when dataset is large and tabular; both are P1 challengers.

---

## 7. ARIMA (P1 for volatility/return baseline)

**Objective:** model linear autocorrelation after differencing; primarily a baseline for returns and a diagnostic for autocorrelation.

- **Training:** estimate (p,d,q) via information criteria on training only; refit each window.
- **Outputs:** point forecast of returns (often near zero); residuals for diagnostics.
- **Hyperparameters:** p,d,q, seasonal terms.
- **Validation:** walk-forward; forecast error vs naive; residual whiteness (Ljung–Box on training residuals, not test).
- **Production limits:** linear; often no edge on daily returns; model selection on the same data can overfit (use AIC/BIC, then validate).
- **Numerical tests:** recover known AR(1) coefficients; verify differencing; verify a random series yields no stable structure.
- **Financial interpretation:** a reference, not a source of alpha; useful for autocorrelation diagnostics.

---

## 8. GARCH(1,1) (P1 for volatility)

**Objective:** model conditional variance: $\sigma_t^2=\omega+\alpha\varepsilon_{t-1}^2+\beta\sigma_{t-1}^2$.

- **Training:** maximum likelihood on training window; enforce $\omega>0,\alpha,\beta\ge0,\alpha+\beta<1$.
- **Outputs:** conditional volatility forecast; VaR/ES via a return distribution (normal or t) scaled by volatility.
- **Hyperparameters:** (p,q) order, distribution (normal/t), constraints.
- **Validation:** walk-forward; volatility forecast error (RMSE of squared returns vs forecast); coverage of VaR/ES; QLIKE.
- **Production limits:** models volatility, not direction; assumes stationarity; can be unstable in crises; the return distribution assumption matters for tails.
- **Numerical tests:** simulate GARCH and recover parameters; check stationarity; check unconditional variance $\omega/(1-\alpha-\beta)$; check VaR coverage.
- **Financial interpretation:** volatility forecasting and risk scaling; not a directional model.

---

## 9. Quantile regression (P1)

**Objective:** minimize pinball loss $\rho_\tau(y-\hat q_\tau(x))$ to estimate conditional quantiles.

- **Training:** linear or tree/forest/NN quantile models; pinball loss; possibly simultaneous multi-quantile with crossing penalty.
- **Outputs:** lower/upper quantiles for intervals; median for point.
- **Hyperparameters:** $\tau$, model-specific; crossing penalty.
- **Validation:** pinball loss on calibration; interval coverage; quantile monotonicity; crossing rate.
- **Production limits:** quantile crossing; under/over-coverage without conformal calibration; needs conformalization for finite-sample validity.
- **Numerical tests:** pinball arithmetic; a constant model recovers an empirical quantile; crossing detection.
- **Financial interpretation:** the building block for CQR intervals; not a probability forecast.

---

## 10. SVM and SGD (P2/P3)

**SVM:** maximum-margin classifier/regressor; kernelized; sensitive to scaling; $O(n^2)$–$O(n^3)$ training — impractical for large samples. **Decision: P3** (deferred) unless a specific small-sample use case appears.

**SGD:** stochastic gradient descent on linear models; fast, incremental; useful for very large/streaming data. **Decision: P2** (experimental) for streaming updates, P3 otherwise.

- **Numerical tests:** SVM on a small nonlinear DGP; SGD convergence on a linear DGP; scaling test.
- **Financial interpretation:** SVM rarely wins on tabular financial data; SGD is an engineering convenience, not a model class.

---

## 11. Ensemble learning (P1/P2)

**Objective:** combine models to reduce variance and, sometimes, bias.

- **Methods:** simple averaging, weighted averaging (weights from validation, not test), stacking with a meta-learner trained on out-of-fold predictions (leakage-safe), and conformal ensembles.
- **Leakage-safe stacking:** meta-features are out-of-fold predictions from a purged walk-forward; the meta-model is trained on those; final test predictions use the refit base models.
- **Hyperparameters:** weights, meta-model, regularization.
- **Validation:** walk-forward; compare ensemble vs best base; check for overfitting to validation.
- **Production limits:** stacking can overfit validation; weights must be fixed before test; complexity without gain is rejected.
- **Numerical tests:** a synthetic case where averaging reduces variance; a stacking leakage test (in-fold predictions must not be used).
- **Financial interpretation:** ensembles are P1 if they beat the best base with dependence-aware evidence; otherwise P2.

---

## 12. Monte Carlo simulation (P1 for risk/targets)

**Objective:** estimate expectations and tail probabilities under a specified dynamics (e.g. GBM) for expected price, target-hit probability, and conditional arrival time.

- **Method:** simulate paths; compute terminal statistics and first-passage indicators.
- **Requirements:** a specified dynamics and parameters; enough paths for tail precision; reproducible seeds; discrete vs continuous monitoring stated.
- **Validation:** compare to analytic formulas (GBM mean/median, first-passage probability) within Monte Carlo error.
- **Production limits:** model risk (GBM is wrong in detail); tail estimates need many paths; discrete monitoring differs from continuous.
- **Numerical tests:** terminal mean/median match analytic; first-passage probability matches the inverse-Gaussian formula; seed reproducibility.
- **Financial interpretation:** a simulation of a model, not a forecast of the market.

---

## 13. Split conformal prediction (P0/P1)

See `CONFORMAL_PREDICTION_RESEARCH.md` §2 and `MATHEMATICAL_FORMULAS.md` §11.1.

- **Objective:** finite-sample marginal coverage under exchangeability.
- **Method:** proper training + calibration split; nonconformity score; inflated empirical quantile.
- **Production limits:** exchangeability assumption is violated by time series; guarantee becomes a (possibly loose) bound; marginal not conditional.
- **Numerical tests:** rank formula; coverage simulation; a test that training-as-calibration invalidates the guarantee (conceptual).

---

## 14. CQR (P1)

See `CONFORMAL_PREDICTION_RESEARCH.md` §3 and `MATHEMATICAL_FORMULAS.md` §11.2.

- **Objective:** adaptive-width intervals with finite-sample coverage.
- **Method:** quantile regression + conformal calibration with signed score.
- **Production limits:** quantile crossing; ties; the sharper bound requires distinct scores; zero-clipping is a variant.
- **Numerical tests:** signed score; coverage simulation; crossing detection; clipping-variant coverage check.

---

## 15. Adaptive calibration (P1/P2)

**Objective:** keep long-run coverage near target under shift (ACI) and optionally PID control.

- **Method:** update the miscoverage level using coverage errors; log all updates; report cumulative coverage.
- **Production limits:** controller, not guarantee; delayed outcomes; parameter sensitivity; infinite sets if unclipped.
- **Numerical tests:** update arithmetic; cumulative-error reduction in synthetic drift; a test that clipping is not silently applied.

---

## 16. Selective prediction / abstention (P1)

**Objective:** publish a forecast only when reliability gates pass; otherwise abstain with a reason.

- **Method:** threshold on a reliability score; risk–coverage optimization on validation; log all forecasts and outcomes.
- **Production limits:** selective-publication bias; report published and withheld separately.
- **Numerical tests:** coverage/risk arithmetic; all-abstained edge case; a published-vs-full accuracy test.

---

## 17. Drift detection (P1)

**Objective:** detect data/concept/label/pipeline drift and trigger retraining/rollback.

- **Method:** performance monitoring on matured outcomes; input distribution monitoring; calibration/coverage monitoring; missingness monitoring.
- **Production limits:** delayed labels; noise; pipeline bugs vs market moves; multiple-testing awareness.
- **Numerical tests:** synthetic shift detection rate; a test that a pipeline bug is distinguishable in logs; delayed-label handling.

---

## 18. Summary classification

| Model | Class | Reason |
|---|---|---|
| Naive/historical baselines | P0 | Mandatory floor |
| Logistic regression | P0/P1 | Interpretable baseline + candidate |
| Linear/regularized regression | P0/P1 | Magnitude baseline + candidate |
| Random forest | P0/P1 | Robust nonlinear baseline + candidate |
| XGBoost | P1 | Strong challenger; needs purged tuning |
| LightGBM | P1 | Strong challenger; large tabular |
| ARIMA | P1 (diagnostic) | Baseline/diagnostic |
| GARCH(1,1) | P1 (volatility) | Volatility/risk scaling |
| Quantile regression | P1 | Interval building block |
| SVM | P3 | Cost/scale; no clear edge |
| SGD | P2/P3 | Streaming convenience |
| Ensembles | P1 if benchmarked | Must beat best base |
| Monte Carlo | P1 (risk/targets) | Model-based expectations |
| Split conformal | P0/P1 | Baseline guarantee |
| CQR | P1 | Adaptive intervals |
| Adaptive calibration | P1/P2 | Controller, not guarantee |
| Selective prediction | P1 | Abstention design |
| Drift detection | P1 | Maintenance control |

---

*End of ML Algorithm Specifications.*
