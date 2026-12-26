# Automated 22-Stage ML Pipeline

**Purpose:** stage-by-stage specification for the post-Upstox automated pipeline. Each stage: purpose, inputs, outputs, requirements, dependencies, failure scenarios, recovery, acceptance criteria, tests, limitations. Do not weaken existing scientific gates.

---

## Stage 1 — Historical data ingestion

- **Purpose:** acquire authorized daily (and optionally intraday) OHLCV per instrument.
- **Inputs:** instrument list (ISINs), date windows, Upstox Analytics Token, rate limiter.
- **Outputs:** raw candles with provenance metadata.
- **Requirements:** idempotent upsert; checkpoint/resume; rate limit 1 req/s (2,000/30 min); 429 handling with global pause.
- **Dependencies:** credentials, network.
- **Failures:** 429, 5xx, timeout, partial window, duplicate.
- **Recovery:** retry with backoff; resume from checkpoint; quarantine bad batches.
- **Acceptance:** pilot 15 stocks complete with zero duplicates and resumable checkpoint.
- **Tests:** pagination/range splitting, retry/backoff, checkpoint/resume, idempotency, no-duplicate rerun.
- **Limitations:** daily from 2000; intraday from 2022; expired instruments Plus-only; delisted gap.

## Stage 2 — Security master mapping

- **Purpose:** resolve ISIN → NSE_EQ/BSE_EQ instrument_key; track changes.
- **Inputs:** ISIN list, master files/search.
- **Outputs:** mapping table with refresh timestamp and status (active/suspended/disappeared).
- **Requirements:** use instrument_key as durable identity; never exchange_token as permanent key; log new/suspended/disappeared.
- **Failures:** unmapped ISIN, stale master, token reuse.
- **Recovery:** retry; manual review queue for unmapped.
- **Acceptance:** dry-run resolves supplied ISINs; unmapped reported explicitly.
- **Tests:** ISIN mapping; master refresh detection; duplicate token detection.
- **Limitations:** master omits delisted names next day; refresh ~6 AM.

## Stage 3 — Corporate-action adjustment

- **Purpose:** adjust prices/returns for splits/bonuses/dividends/rights.
- **Inputs:** corporate actions by ISIN (announcement/ex/record dates), raw candles.
- **Outputs:** adjustment factors and adjusted series; raw preserved.
- **Requirements:** explicit auditable adjustment; prefer factor table + point-in-time features over rewriting bars.
- **Failures:** missing actions, date ambiguity, restatements.
- **Recovery:** alert; manual review; recompute factors.
- **Acceptance:** no unexplained price jumps > threshold without a recorded action.
- **Tests:** synthetic split/dividend adjustment; date alignment; point-in-time factor availability.
- **Limitations:** Upstox corporate-action history depth `[UNVERIFIED]`.

## Stage 4 — Trading-calendar alignment

- **Purpose:** align bars to a single trading calendar; handle holidays, half-days, time zones.
- **Inputs:** raw candles, calendar.
- **Outputs:** calendar-aligned series with session counts.
- **Requirements:** IST consistency; no future dates; session count tracking.
- **Failures:** timezone mismatch, duplicate dates, missing sessions.
- **Recovery:** quarantine; alert.
- **Acceptance:** session counts match expected trading days within tolerance.
- **Tests:** holiday handling; timezone conversion; duplicate-date detection.

## Stage 5 — Data quality validation

- **Purpose:** ensure OHLC consistency, non-negative volume, monotonic timestamps, no duplicates, no null closes (per policy).
- **Inputs:** aligned candles.
- **Outputs:** validated batch or quarantine record.
- **Requirements:** reject bad batches without committing; log reasons.
- **Failures:** OHLC inconsistency, duplicate timestamp, negative volume, null close.
- **Recovery:** quarantine + alert; retry source.
- **Acceptance:** a deliberately corrupted batch is rejected without commit.
- **Tests:** OHLC inconsistency, duplicate timestamp, negative volume, null close.
- **Limitations:** validation is necessary, not sufficient (does not detect subtle leakage).

## Stage 6 — Point-in-time feature engineering

- **Purpose:** build features using only `available_at <= decision_time`.
- **Inputs:** validated candles, fundamentals, actions, macro/news (where available).
- **Outputs:** feature matrix with availability timestamps.
- **Requirements:** no future data; no full-sample normalization; no target leakage; store `available_at`.
- **Failures:** lookahead, restatement misuse, timezone errors.
- **Recovery:** quarantine; leak test failure blocks promotion.
- **Acceptance:** leak tests pass (shifting future data removes predictive gains).
- **Tests:** deliberate future-data leak detection; timezone handling; normalization-on-training-only.
- **Limitations:** availability timestamps must be accurate; restatements handled via vintage.

## Stage 7 — Target construction

- **Purpose:** construct direction, magnitude, quantile, and interval targets per horizon.
- **Inputs:** aligned prices.
- **Outputs:** target columns for 1D/5D/20D/60D.
- **Requirements:** horizon-consistent; no label leakage; purge $h$ between train/test.
- **Failures:** off-by-one alignment; overlapping label leakage.
- **Recovery:** fix alignment; re-run.
- **Acceptance:** target alignment verified by hand on sample dates.
- **Tests:** horizon alignment; purge verification; off-by-one detection.

## Stage 8 — Dataset preparation

- **Purpose:** assemble train/calibration/test matrices with purged splits.
- **Inputs:** features, targets.
- **Outputs:** purged walk-forward folds (50/15/15/20) + expanding-window folds.
- **Requirements:** purge $h$ between blocks; expanding windows; no overlap between training and evaluation.
- **Failures:** leakage between blocks; insufficient data.
- **Recovery:** reduce complexity; abort if insufficient evidence.
- **Acceptance:** split indices verified; no overlap.
- **Tests:** split overlap detection; purge verification; expanding-window correctness.

## Stage 9 — Purged walk-forward validation

- **Purpose:** evaluate models under realistic temporal conditions.
- **Inputs:** folds.
- **Outputs:** per-fold metrics.
- **Requirements:** dependence-aware uncertainty; no test-set tuning.
- **Failures:** overfitting to validation; tuning on test.
- **Recovery:** re-run with correct protocol.
- **Acceptance:** all reported metrics from held-out folds only.
- **Tests:** a test that test-set tuning is flagged; fold independence.

## Stage 10 — Hyperparameter optimization

- **Purpose:** tune hyperparameters without leaking test information.
- **Inputs:** training folds.
- **Outputs:** tuned hyperparameters.
- **Requirements:** optimization on training/validation folds only; purged CV; record search space and seeds.
- **Failures:** test-set tuning; overfitting to validation.
- **Recovery:** re-run with correct protocol; reduce search space.
- **Acceptance:** hyperparameters chosen before holdout evaluation.
- **Tests:** a synthetic test that test-set tuning is detected; reproducibility with seeds.

## Stage 11 — Model training

- **Purpose:** fit base models.
- **Inputs:** tuned hyperparameters, training data.
- **Outputs:** fitted model artifacts with version/hash.
- **Requirements:** deterministic given seeds; artifact hashing; no training on evaluation data.
- **Failures:** non-determinism; missing data; convergence failure.
- **Recovery:** retry; log; abort if repeated.
- **Acceptance:** artifact hash recorded; reproducible re-run matches.
- **Tests:** reproducibility; hash verification; a test that evaluation data is not used.

## Stage 12 — Ensemble construction

- **Purpose:** combine models (averaging/stacking) with leakage-safe meta-features.
- **Inputs:** out-of-fold predictions from purged walk-forward.
- **Outputs:** ensemble predictions.
- **Requirements:** meta-features from out-of-fold only; weights fixed before test; compare to best base.
- **Failures:** in-fold leakage; overfitting to validation.
- **Recovery:** re-run with correct protocol.
- **Acceptance:** ensemble beats best base with dependence-aware evidence or is rejected.
- **Tests:** in-fold leakage detection; weight-fixing verification.

## Stage 13 — Probability calibration

- **Purpose:** calibrate probabilities (temperature scaling etc.) on a calibration block.
- **Inputs:** calibrated-block predictions and outcomes.
- **Outputs:** calibrated probabilities; calibration metrics.
- **Requirements:** calibration disjoint from training/evaluation; report ECE/NLL/Brier; no guaranteed ECE improvement claim.
- **Failures:** small calibration set; shift; overfitting.
- **Recovery:** abstain if calibration unreliable; enlarge calibration block.
- **Acceptance:** calibration metrics reported; no guaranteed improvement claim.
- **Tests:** ECE arithmetic; temperature scaling leakage test; small-set behavior.

## Stage 14 — Conformal prediction

- **Purpose:** construct prediction intervals (split conformal/CQR).
- **Inputs:** calibration block scores.
- **Outputs:** intervals with coverage.
- **Requirements:** disjoint calibration; correct score; inflated quantile; state assumptions (exchangeability/gap).
- **Failures:** quantile crossing; ties; insufficient calibration size.
- **Recovery:** abstain if coverage unreliable; use baseline interval.
- **Acceptance:** validate rank on calibration and measure coverage on untouched chronological outcomes against predeclared gates.
- **Tests:** rank formula; coverage simulation; crossing detection.

## Stage 15 — Independent holdout evaluation

- **Purpose:** final evaluation on untouched holdout.
- **Inputs:** holdout data.
- **Outputs:** holdout metrics.
- **Requirements:** holdout untouched until this stage; no tuning; report all metrics.
- **Failures:** holdout contamination; insufficient size.
- **Recovery:** re-run with a fresh holdout (costly); abort if contaminated.
- **Acceptance:** holdout metrics reported with CIs.
- **Tests:** holdout contamination detection; reproducibility.

## Stage 16 — Statistical evaluation

- **Purpose:** significance, effect sizes, dependence-aware inference, multiple-testing correction.
- **Inputs:** metrics, predictions, outcomes.
- **Outputs:** corrected p-values, CIs, effective sample sizes.
- **Requirements:** pre-registered family; correction method; block bootstrap/HAC; report raw and corrected.
- **Failures:** invalid p-values from dependence; post-hoc family.
- **Recovery:** re-run with correct protocol.
- **Acceptance:** corrected results reported; family recorded.
- **Tests:** BH/Holm/Bonferroni; dependence simulation; effective sample size.

## Stage 17 — Model comparison

- **Purpose:** champion/challenger comparison on identical windows.
- **Inputs:** metrics for incumbent and challengers.
- **Outputs:** comparison table and decision.
- **Requirements:** identical candidate windows; pre-registered metrics; dependence-aware uncertainty.
- **Failures:** different windows; weak incumbent; multiple challengers without correction.
- **Recovery:** re-run with aligned windows.
- **Acceptance:** comparison on identical windows with corrected inference.
- **Tests:** identical-window verification; abstained candidate rejection.

## Stage 18 — Promotion or rejection

- **Purpose:** promote or reject per `releases.eligible`.
- **Inputs:** report, incumbent.
- **Outputs:** promote/reject decision with reasons; artifact hash; append-only record.
- **Requirements:** non-abstained; drift ≤ 3; HISTORICAL_ONLY; strictly better Brier on validation and holdout; accuracy non-inferior; artifact SHA-256 verified.
- **Failures:** hash mismatch; abstained; drifted; non-historical; equal/worse Brier.
- **Recovery:** reject; log reason; rollback if needed.
- **Acceptance:** only eligible candidates promote; rejected candidates logged.
- **Tests:** eligibility unit tests; hash mismatch; abstained rejection; equal-Brier rejection.

## Stage 19 — Forecast accountability

- **Purpose:** log every forecast and outcome; report published vs withheld.
- **Inputs:** forecasts, outcomes.
- **Outputs:** accountability ledger; published/withheld metrics.
- **Requirements:** log all, including abstained; report coverage/abstention/risk; no selective-publication bias.
- **Failures:** missing logs; selective reporting.
- **Recovery:** backfill logs; alert.
- **Acceptance:** ledger complete; published and full metrics both reported.
- **Tests:** ledger completeness; published-vs-full accuracy test.

## Stage 20 — Drift detection

- **Purpose:** detect data/concept/label/pipeline drift.
- **Inputs:** performance, input distributions, calibration, missingness.
- **Outputs:** drift signals and triggers.
- **Requirements:** delayed-label handling; multiple-testing awareness; distinguish pipeline bugs from market moves.
- **Failures:** false positives; delayed labels; pipeline bugs misclassified.
- **Recovery:** alert; manual review; adjust thresholds with evidence.
- **Acceptance:** drift triggers retraining/rollback per pre-registered rules.
- **Tests:** synthetic shift detection rate; pipeline-bug distinction; delayed-label handling.

## Stage 21 — Automatic retraining

- **Purpose:** retrain on schedule or trigger.
- **Inputs:** triggers, data.
- **Outputs:** new candidate model.
- **Requirements:** pre-registered trigger; same pipeline; no promotion without gates.
- **Failures:** insufficient data; overfitting.
- **Recovery:** abort; keep incumbent; log.
- **Acceptance:** retraining produces a candidate that goes through stages 8–18.
- **Tests:** trigger logic; end-to-end candidate production.

## Stage 22 — Model rollback

- **Purpose:** restore prior model on failure/degradation.
- **Inputs:** release stack, rollback trigger.
- **Outputs:** restored model; append-only record.
- **Requirements:** append-only; hash verification; no stale probabilities after rollback.
- **Failures:** partial rollback; missing prior artifact.
- **Recovery:** manual restore; alert.
- **Acceptance:** rollback restores prior state; ledger updated.
- **Tests:** rollback restores state; hash verification; no stale probabilities.

---

*End of Automated 22-Stage ML Pipeline.*