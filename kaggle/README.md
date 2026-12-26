# MarketPrism AI — Kaggle Cloud Integration

Private, free-quota cloud execution helpers for MarketPrism AI.

## Guardrails

- **Private kernels only:** `is_private: true` is enforced in code and metadata.
- **No local raw dataset downloads:** Datasets attach in Kaggle Cloud only; `backend/app/workers/kaggle_cloud.py` refuses raw data extensions (`.csv`, `.zip`, `.parquet`, `.xlsx`).
- **No real-market training without approval:** `train_pipeline.py` stays in synthetic dry-run mode unless both `ALLOW_REAL_MARKET_TRAINING=true` and `REAL_DATASET_LICENSE_APPROVED=true` are explicitly set.
- **Credentials stay in environment:** Never place `KAGGLE_API_TOKEN` or `kaggle.json` inside this directory or commit it to Git.
- **Scientific gates unchanged:** Minimum sessions (`1D=374`, `5D=780`, `20D=2970`, `60D=8810`), baseline dominance on validation & holdout, 80% coverage, >= 30 non-overlapping holdout origins, drift `<= 3.0`, confidence `>= 60%`.

## Operator procedure

1. Complete the [manual checklist](../DATASET_ACQUISITION_CHECKLIST.md). Use the backend ML dependencies and an authenticated Kaggle SDK supporting filtered kernel output. Keep the spec and checkpoint directory outside Git.
2. Create a private JSON object with `slug` (one of the two [eligible datasets](../DATASET_EVALUATION_MATRIX.md)), `file` (one root CSV or Parquet up to 512 MiB), `version` (positive integer), `sha256` (lowercase file digest), `security` (uppercase ISIN when present, otherwise symbol), `license` (APPROVED_PRIVATE_RESEARCH after review), `sessions` (independent ISO session date array), and optional `width` (maximum full split interval in fractional return units, default 0.20). The file hash binds the operator's version claim to bytes. Changed content fails closed.
3. Set both approvals above to literal lowercase true only for that invocation. From backend run `python -m app.workers.kaggle_job PRIVATE_SPEC_JSON OWNER PRIVATE_OUTPUT_DIR`. Without approval this returns REAL_TRAINING_BLOCKED. The worker packages reviewed modules, attaches one dataset and resumes polling the server reference on repeat invocation. Use a new directory after a terminal failure. No internet, accelerator, credential or local market file is included in the script.
4. Inspect state.json after completion. Only allowlisted JSON is retrieved, with a combined 5 MB limit and SHA-256 manifest verification. Optionally set KAGGLE_RESEARCH_STATE to its absolute path for authenticated reads. Never publish the file. The separate synthetic dry run remains DEMO and cannot be imported as a benchmark.

Input needs date, symbol or ISIN, OHLCV, adjusted and available_at. Dates use ISO or DD-MM-YYYY. Aware timestamps convert to India time, naive dates represent local sessions. The decision cutoff is the end of the session date. Require same-day availability and point-in-time adjustment evidence. Missing proof, missing sessions across the file, gaps over five days or unexplained moves over 30% prevent fitting. Invalid rows or duplicates block validation. Use an aligned panel with independently verified listing windows. Never fill omitted days.

## Causal features

All rows require 50 complete sessions ending at the origin. Undefined features block evaluation. Optional sector_index must be positive and complete if supplied. Prefix-invariance tests in test_quant.py and test_kaggle_research.py cover the matrix including sector-relative strength.

| Feature | Calculation within the trailing window |
|---|---|
| Returns and momentum | Close divided by close 1, 5 or 20 sessions earlier minus one |
| RSI and ATR | Wilder 14 smoothing of positive and absolute negative changes for 100 × gain / (gain + loss), and true range for 100 × ATR / close |
| SMA, EMA and Bollinger | Mean, exponentially smoothed close with weight 2/21, and mean ± two population standard deviations over 20 sessions. Divide levels by close and subtract one |
| MACD gap | EMA12 minus EMA26 less its EMA9 signal, divided by close |
| Volatility and drift | Sample standard deviation and mean of 20 one-session log returns |
| Volume and VWAP proxy | Volume over preceding 20-session mean and volume-weighted typical price over 20 sessions divided by close minus one |
| Drawdown | Minimum close over running peak minus one over 50 sessions |
| Sector-relative strength | 20-session instrument return minus corresponding sector index return |
| Zones and patterns | Close over 20-session low minus one, 20-session high over close minus one, count of current deterministic patterns |

For each horizon purge overlapping labels between fit, probability calibration, residual calibration, validation and holdout. Select by validation Brier and retain expanding-window results. Compare frequency and previous-return direction against logistic regression, random forest and installed boosting libraries. Inspect split, exponentially weighted, delayed ACI and non-crossing quantile CQR intervals. Holdout asset drawdown describes observed prices only. The abstention rate counts withheld horizons out of four, including insufficient history. A selected model with holdout ECE above 0.10, coverage below 0.80 or excessive split width cannot emit an interval. No model is promoted.

## Acceptance before presenting benchmark results

The current run is REAL_TRAINING_BLOCKED. Neither approval was active. No new dataset bytes or private kernel results were inspected. Keep both flags unset until the exact file passes the [approval checklist](../DATASET_ACQUISITION_CHECKLIST.md).

After a permitted run, compare the report digest, selected security, version, calendar coverage and approval record. Inspect validation and holdout separately for 1D, 5D, 20D and 60D. Record missing or withheld horizons explicitly. The dashboard reads the checkpoint on private sign-in or refresh. A missing file, failed digest or unexpected model version produces REAL_DATA_PENDING. A blocked or partial validation report has no model performance to publish.

## Offline regression checks

From backend run `python -m pytest -q tests/test_kaggle_cloud.py tests/test_kaggle_research.py`. These tests simulate private submission, bounded polling and verified retrieval. They also change a fixture file after pinning its digest and require the isolated runner to fail before replacing the last report. No real dataset is mounted. This validates the code path only. With either approval absent the real job remains REAL_TRAINING_BLOCKED.

## Calendar and report acceptance

Supply sessions as strictly increasing, unique YYYY-MM-DD dates. The job rejects noncanonical, duplicate, out-of-order or future dates before submission. Prepare the calendar independently from the observations. An internally consistent file alone cannot establish exchange completeness.

The private report includes calendar_sha256, calendar_sessions and interval_width_limit. The calendar digest covers ASCII dates separated by LF with a final LF. The downloader checks these values alongside the selected security, source, dataset, version, license tag and input hash. A mismatch prevents checkpoint publication. Preserve the prior approved checkpoint separately and review the private job before retrying. Older reports without these fields cannot satisfy the new download checks.

## Feature availability check

For optional `sector_index` include `sector_available_at` on every row.
Without it the audit is PARTIAL and the private job withholds training.
Use full timezone-aware publication timestamps and an independently reviewed
`available_at` feature cutoff. Later sector or action disclosures on the same
session are rejected when both times are supplied. Naive times use IST.
Date-only inputs establish session order only. Verify within-day availability
independently before signing off. See [dataset approval](../DATASET_ACQUISITION_CHECKLIST.md).
