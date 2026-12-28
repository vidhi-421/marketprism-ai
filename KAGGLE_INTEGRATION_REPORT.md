# MarketPrism AI — Kaggle Cloud Integration Report

## Paired eight-stock follow-up

Reused the completed private `vidhucode/marketprism-regime-transfer` results. No duplicate job or new dataset download. The [model evaluation](MODEL_EVALUATION.md) records panel and report hashes, split checks, matched metrics, volatility regimes, class support and failure reasons. These results supersede earlier unmeasured-status notes for the private close-only studies.

The new comparison contains eight 1D pairs, seven 5D pairs and seven 20D pairs. No 60D pair qualified. The 5D accuracy increase from 58.08% to 59.05% coincided with worse Brier and calibration error. Balanced accuracy was 52.30%. Means here give each eligible series equal weight, unlike the original dashboard aggregation. None of the 44 paired artifacts was released. Retain them only in the private research workspace. The adjusted OHLCV and commercial paths remain blocked.

## Private close-only experiment after cb21fa6

**RESEARCH_ONLY.** Private CPU job `vidhucode/marketprism-close-research` used the fingerprinted v3 panel and 815-session calendar below under the user's private research authorization. Both flags were true. Production, commercial use and redistribution remain excluded. No raw data or model files were downloaded. Older REAL_TRAINING_BLOCKED entries refer to prior runs and the full adjusted OHLCV path.

- The fixed study covers TCS, INFY, HDFCBANK, ICICIBANK and SBIN. This convenience sample cannot represent the exchange. Missing sessions, segment changes, invalid prices and moves over 30% split the data. HDFCBANK split into 535 and 280 sessions. No gap filling or joining. Listing, suspension and source revision histories are unavailable.
- Six features use 50 raw closes ending at t−1. The label is nominal close at t+h divided by close at t minus one. This assumes previous-session data was knowable, without asserting observed publication times. Corporate actions are counted after fitting. Smaller mechanical moves may remain in raw returns. Adjusted volume, adjusted prices, future labels, event features and issuer disclosures are excluded. These are neither total returns nor a verified real-time replay.
- Sixteen series/horizon fits completed across logistic regression, Random Forest, XGBoost and LightGBM with probability calibration, split conformal intervals, two naive baselines and a validation-weighted ensemble with diagnostic empirical bands. Probability fitting and residual calibration use separate purged partitions. The holdout remains outside primary model choice. Three expanding refit checks use matured earlier labels. ARIMA and GARCH have separate sparse return and realized-volatility MAE diagnostics.
- The shorter HDFCBANK segment missed every fit minimum. Its longer segment missed 60D. TCS, ICICIBANK and SBIN lacked 60D class support. Only INFY supported a 60D experiment. No model passed release criteria. Historical vintages remain unverified. No future-serving artifact or performance estimate is approved.
- The dashboard summarizes validation-selected holdouts by sample size, pooling mean squared errors before taking the root. Precision, recall, F1, balanced accuracy and calibration errors are weighted study averages. Overlapping labels are dependent. The 0.60 confidence screen differs from the release decision, which withheld every candidate. Drawdown concerns the underlying asset, never a trading strategy.

For a separately authorized reproduction, use backend and kaggle on PYTHONPATH. Generate the private script with `package_close.bundle()` only with both approvals. Attach only the pinned dataset, disable networking and accelerators. Keep model artifacts in private storage. Verify metrics.json against its trusted run digest and execute `python kaggle/close_report.py METRICS_FILE SHA256 NEW_CHECKPOINT`. Set KAGGLE_RESEARCH_STATE to the resulting absolute path **only on a private research backend**. Use the authenticated research panel or ask “benchmark 5D”. The checkpoint cannot activate inference. Do not commit outputs.

## Independent session screen after bdb6093

**REAL_TRAINING_BLOCKED.** The private, internet-disabled CPU run `vidhucode/marketprism-calendar-screen` v2 matched the prior aggregate file fingerprint for timontunes/nse-india-adjusted-equity-panel v3. See [screen and input pin](kaggle/session_screen.py). The declared CC BY-NC 4.0 and research-only permission do not establish upstream rights, independent input authenticity or permission to deploy.

From July 2023 through 13 October 2026 the panel union matched 815 independently enumerated NSE cash dates with zero missing or extra dates. The calendar uses the [2023](https://nsearchives.nseindia.com/content/circulars/CMTR54757.pdf), [2024](https://nsearchives.nseindia.com/content/circulars/CMTR59722.pdf), [2025](https://nsearchives.nseindia.com/content/circulars/CMTR65587.pdf) and [2026](https://nsearchives.nseindia.com/content/circulars/CMTR71775.pdf) circulars with special sessions and subsequent notices listed in the script. Calendar SHA-256 is `aaa90dcb9468faa848b181e3a879ea24e782062e437f6a64f27026fc5333d1b4`.

Zero invalid rows in the window under the screen's OHLC, positivity and raw-close reconstruction checks. There were **21,464 internal symbol-segment gaps** and 8,302 fractional adjusted quantities. No rounding, filling or inferred suspensions. Of 1,572 complete segments, 169 had unit factors and no recorded action in the window. Their symbol digest is `3adbe2a68a133bf38e87fa156af9b202b4dac6da75179e8aafad7387f9ef5014`. Filtering on uninterrupted future membership would cause selection bias. **Zero series admitted.**

| Horizon | Fit minimum | Evidence minimum | Additional sessions needed for evidence in this window |
|---|---:|---:|---:|
| 1D | 374 | 374 | 0 |
| 5D | 394 | 780 | 0 |
| 20D | 469 | 2,970 | 2,155 |
| 60D | 774 | 8,810 | 7,995 |

Assess each horizon independently. Obtain a rights-cleared upstream manifest, ISIN listing/delisting and suspension history, raw traded quantities, announcement and receipt times, and as-known adjustment history before training. [NSE research access](https://www.nseindia.com/static/research/research-initiatives) is an alternative to investigate, subject to eligibility. No model fitted or promoted. All real metrics **NOT MEASURED**.

The benchmark now reports holdout Brier and directional accuracy above and below training-median volatility, plus moving-block accuracy intervals by candidate. Its fixed 0.60 confidence screen includes accepted count, acceptance, abstention and conditional accuracy alongside all-observation metrics. This diagnostic does not modify the release gate.

## Training preflight from 7126294

**REAL_TRAINING_BLOCKED by data evidence.** The launching shell had stale environment values. A backend process inheriting the protected Windows user values for ALLOW_REAL_MARKET_TRAINING and REAL_DATASET_LICENSE_APPROVED returned approved() = true. No flags were persisted or overridden with hardcoded values. The limited private research permission does not authorize production use.

Kaggle metadata again identified timontunes/nse-india-adjusted-equity-panel v3, updated 2026-10-13, CC BY-NC 4.0. Recomputing the manifest fingerprint from the prior private audit's file digests matched the recorded 07a0c269…546f659. This is a consistency check on the prior audit, not independent attestation of the mount or upstream origin. No raw files were retrieved.

The observed union still leaves 117,818 possible gaps. Of 5,040,407 rows, zero duplicate keys, invalid OHLCV or factor mismatches were recorded, but 63,442 adjusted volumes were fractional. Corporate action duplicates were zero. Announcement and receipt times, as-known adjustments, historical segment membership and independent calendar completeness remain unverified. Future returns and excess-return labels are excluded, which alone cannot correct retrospective adjustment leakage. The panel cannot be submitted as a verified normalized OHLCV input.

The 1D, 5D, 20D and 60D training and holdout runs stopped before submission. All real metrics are **NOT MEASURED**. No candidate was promoted or connected. Existing forecast consumers are unchanged. Earlier approval findings below are historical.

## Chat integration review from addbd5b

**REAL_TRAINING_BLOCKED**. Both ALLOW_REAL_MARKET_TRAINING and REAL_DATASET_LICENSE_APPROVED were still disabled. Reused the private inspection below without fetching raw records or submitting another job. No new mounted version was verified. Retain all provenance, version, hash, calendar, survivorship, timing and corporate action conditions below.

The synthetic four-horizon regression checks the purged split order, holdout comparisons, calibration, interval diagnostics and abstention. Chat uses the promoted snapshot reader only. It cannot train or promote a model. For 1D, 5D, 20D and 60D, real accuracy, precision, recall, F1, MAE, RMSE, Brier, ECE, MCE, interval coverage and width, abstention rate and drawdown remain **NOT MEASURED**.

## Private cloud inspection from e1db6f6

**PARTIAL**. Private offline CPU notebook `vidhucode/marketprism-private-panel-audit` ran inspection only. [NSE India adjusted equity panel](https://www.kaggle.com/datasets/timontunes/nse-india-adjusted-equity-panel) was listed as version 3, CC BY-NC 4.0. Listing metadata does not prove upstream permissions or pin a mounted version. No commercial use was approved. Only aggregate diagnostics and hashes were retrieved.

- 31 files hashed. SHA-256 of sorted UTF-8 lines `<lowercase file sha256>  <basename>\n` (two spaces, LF) was `07a0c2697774138904e0a50f0f9cb06b79d84d55510fa673d98df55bb546f659`. Compare against an independently approved manifest before reuse. The inspection establishes a fingerprint only.
- 11 price partitions shared one schema. 5,040,407 rows, 3,986 symbols, 2,671 observed dates from 2016-01-01 through 2026-10-13. Zero invalid keys, duplicate symbol/dates, invalid adjusted OHLCV rows or close/factor mismatches. Nulls in price partitions were confined to DELIV_PER, DELIV_QTY_ADJ and RET_1D. Do not round the 63,442 fractional QTY_ADJ values into asserted raw share counts.
- 117,818 possible missing symbol sessions in 1,029 of 5,444 symbol/segment groups, measured against the observed union inside each group's span. Check official sessions, listing changes and suspensions before attributing gaps. 1,072 symbols end early. Delisting coverage and survivorship remain unverified.
- 24,884 corporate actions, zero duplicate rows or invalid EX_DATE values. Ex-date is insufficient to reconstruct announcement and receipt timing. No audited availability field in the price partitions. Require as-known adjustment factors, historical identifiers, an independently matched exchange calendar and timestamped disclosures. Never join across segments. Exclude precomputed feature tables and future labels including FWD_RET and FWD_EXC at both 5 and 10 sessions.
- **REAL_TRAINING_BLOCKED**. Neither ALLOW_REAL_MARKET_TRAINING nor REAL_DATASET_LICENSE_APPROVED was explicitly true. A reviewed normalized input with verified integer volume and point-in-time evidence is still required. The panel is not a drop-in training input. No model was promoted. All real metrics for 1D, 5D, 20D and 60D are **NOT MEASURED**.

Earlier checkpoints below are historical.

## Internal validation from 3719ed5

**REAL_TRAINING_BLOCKED** — Both protected approvals were absent. The private
job stopped at its authorization gate. Anonymous metadata checks matched the
two public listing versions and license labels below. No real dataset, source
file checksum, point-in-time lineage or official exchange calendar was approved
or verified. No real-data download, cloud run or promotion occurred.

The local regression `test_purged_comparison_all_horizons_on_synthetic_history`
uses 1,600 deterministic synthetic observations. The test enables the flags
only inside the synthetic fixture. All four horizons fit, with three
chronologically purged refits each. Two naive baselines, logistic regression,
random forest, XGBoost, LightGBM and the diagnostic ensemble were available.
The test checks Brier and calibration bounds, MAE versus RMSE, interval
coverage and width, underlying series drawdown and horizon abstention. It
requires withholding 20D and 60D for insufficient independent evidence.
This simulation establishes software behavior only.

For each of 1D, 5D, 20D and 60D, real accuracy, precision, recall, F1, MAE,
RMSE, Brier, ECE, MCE, interval coverage and width, abstention and drawdown
remain **NOT MEASURED**. The horizon abstention fraction is distinct from a
time-series abstention rate. Drawdown refers to the asset path.

## Real-data gate review from main 8309123

**REAL_TRAINING_BLOCKED** — Neither `ALLOW_REAL_MARKET_TRAINING=true`
nor `REAL_DATASET_LICENSE_APPROVED=true` was present in the Windows process,
user or machine environment. The job entry point returned the blocked state.
Only anonymous metadata was requested. No market file was downloaded and no
cloud kernel, real fit or promotion ran.

| Evidence | Status |
|---|---|
| Listing identity, public visibility, reported license and current version | PASS for both entries listed below, checked again with the existing preflight |
| Original publisher provenance and permission for intended use | PARTIAL. Source descriptions alone cannot grant rights |
| Actual input SHA-256 and exchange calendar | BLOCKED pending an independently approved file digest and session list |
| OHLCV, duplicate and gap checks, adjustments, disclosures and point-in-time fields | PASS on synthetic fixtures only. Real observations remain unchecked |
| 1D, 5D, 20D, 60D benchmarks | NOT MEASURED across all model families |

Same-day corporate disclosure and sector publication dates without a time
cannot establish availability at an intraday feature cutoff. Date-only
effective dates remain session-level facts. The holdout compares the naive
frequency and persistence baselines, logistic regression, random forest,
available boosted-tree packages and a validation-weighted diagnostic ensemble.
Record missing model packages explicitly on an authorized run. Keep the
ensemble's empirical interval separate from calibrated conformal results.

NewsAPI is isolated from training, inference and model selection. No incremental
predictive benefit was tested. A future experiment would require point-in-time
archives with receipt times, matched purged splits and an independent holdout
comparison with and without news.

## Public metadata review from main 16d38ee

**PARTIAL** — An anonymous metadata-only request to each listing and the new
pre-submission validation both succeeded. No file, sample or kernel output was fetched.

| Listing | Current version observed | Publisher license label | Provenance evidence |
|---|---:|---|---|
| [Equity panel](https://www.kaggle.com/datasets/timontunes/nse-india-adjusted-equity-panel) | 3 | CC BY-NC 4.0 | Description mentions bhavcopy, adjustments, splits and dividends and references other Kaggle sources. Upstream lineage remains unverified. |
| [Index series](https://www.kaggle.com/datasets/sudalairajkumar/nifty-indices-dataset) | 7 | CC BY-SA 4.0 | Description references NSE. Index observations cannot establish individual equity performance. |

The publisher label alone does not establish authorization for the intended
use. Verify upstream rights, including noncommercial or share-alike conditions,
and retain a dated approval record separately. Do not infer the actual
file digest, price adjustments, completeness or publication times from metadata.

After both approvals, a new submission checks the public listing identity,
visibility, license and version before upload. A mismatch, redirect or
unavailable listing stops submission. The isolated kernel still checks the
exact file digest and validates the supplied session calendar. Fixture tests
exercise drift and missing approvals. No real benchmark or promotion ran.

## Previous gated benchmark review from main 25f7d47

**REAL_TRAINING_BLOCKED.** Neither `ALLOW_REAL_MARKET_TRAINING=true` nor `REAL_DATASET_LICENSE_APPROVED=true` was present. No license, pinned version, calendar or real file digest was verified during this run. This review used local
synthetic fixtures only, with no cloud job, dataset download or promotion.
The fixture checks include missing sector publication dates and same-day disclosure after the feature cutoff. The dated cloud evidence below is historical and was not reverified here.

| Horizon | Minimum sessions for fitting | Minimum sessions for evidence | Real metrics | Promotion |
|---|---:|---:|---|---|
| 1D | 374 | 374 | NOT MEASURED | INSUFFICIENT_EVIDENCE |
| 5D | 394 | 780 | NOT MEASURED | INSUFFICIENT_EVIDENCE |
| 20D | 469 | 2,970 | NOT MEASURED | INSUFFICIENT_EVIDENCE |
| 60D | 774 | 8,810 | NOT MEASURED | INSUFFICIENT_EVIDENCE |

These are structural minimums per series from `quant.readiness(0)`. Class
balance, complete sessions and point-in-time evidence remain mandatory.
Accuracy, precision, recall, F1, MAE, RMSE, Brier, ECE, MCE, coverage,
width, drawdown, risk-coverage and abstention are all unmeasured on real data.

The private job uses `daily-purged-v3`. It compares logistic regression,
random forest and installed XGBoost/LightGBM families with frequency and
persistence. The validation-weighted soft vote is an additional holdout
comparator. Its empirical residual band has no conformal guarantee. Only
the validation-selected individual family is refit in three purged folds.
The confidence screen measures withheld origins at 0.60. The job abstention
rate counts withheld horizons. Drawdown describes the underlying asset.

Before a private CPU run, independently check license scope, original source,
version-to-digest mapping, official calendar and adjusted price lineage.
Pin the file SHA-256, ordered sessions and instrument. Verify availability
at the daily cutoff and action disclosure/effective dates with source evidence.
Date-level checks cannot prove intraday availability. Digest verification
cannot establish rights or independently verify vendor metadata. Keep both
approval flags off until review. A private result never promotes a model.

## Historical integration record

**Original base** 43cb2f49

**Detailed Dataset Scoring:** [DATASET_EVALUATION_MATRIX.md](./DATASET_EVALUATION_MATRIX.md)
**Cloud Assets:** `kaggle/`, `backend/app/workers/kaggle_cloud.py`, `backend/tests/test_kaggle_cloud.py`

> [!IMPORTANT]
> **Compliance Confirmation:**
> - **Zero local raw market datasets downloaded** (`C:\marketprism-data\` verified empty: `0` files).
> - **Zero paid services used** (free Kaggle CPU quota only; `enable_gpu: false`, `enable_internet: false`).
> - **Zero real market-data training executed** (synthetic random-walk smoke test only; real dataset gate requires explicit approval).
> - **Zero credentials exposed or committed** (`KAGGLE_API_TOKEN` loaded strictly in memory from Windows User environment scope).
> - **No Upstox activation, no deployment, no live WhatsApp, no trading/brokerage.**
> - **Remote branches checked (`git ls-remote --heads origin`):** Only `refs/heads/main` exists; no separate Claude research documentation branch was present to modify or disturb.

---

## 1. Verification Status Matrix

| Requirement | Status | Evidence |
| --- | --- | --- |
| 1. Verify Kaggle authentication without exposing token | **PASS** | `KaggleApi.authenticate()` succeeded using `KAGGLE_API_TOKEN` (Windows User env scope). Username resolved to `vidhucode`; token redacted everywhere (`token_redacted: true`). CLI confirmed at `kaggle 2.2.6` via `py -m kaggle`. |
| 2. Inspect & evaluate 8 requested datasets | **PASS** | Metadata, license tags, descriptions, sizes, update dates, and paginated file listings retrieved for all 8 slugs without downloading raw data. See [DATASET_EVALUATION_MATRIX.md](./DATASET_EVALUATION_MATRIX.md). |
| 3. Discover additional datasets (fundamentals, corporate actions, macro, sentiment, India VIX, FII/DII) | **PASS** | Discovered 12+ supplementary datasets across all 6 categories, including `timontunes/nse-india-adjusted-equity-panel` (CC BY-NC 4.0, point-in-time adjusted 2016–2026 panel). |
| 4. Evaluate licensing, provenance, coverage, bias, adjustments, leakage & horizon suitability | **PARTIAL** | Licensing, provenance, dates, survivorship bias, synthetic/leakage warnings, and `1D/5D/20D/60D` structural fit fully evaluated. Internal column null %, exact duplicate counts, and corporate-action accuracy remain `UNKNOWN` until cloud-only inspection is explicitly approved. |
| 5. Prepare private Kaggle notebooks/scripts (no local downloads) | **PASS** | Added `kaggle/smoke_test.py`, `kaggle/smoke-test-metadata.json`, `kaggle/train_pipeline.py`, `kaggle/kernel-metadata.template.json`, and `kaggle/README.md` with `is_private: true` and `enable_internet: false`. |
| 6. Automated submission, monitoring, checkpointing & artifact retrieval | **PASS** | Implemented `backend/app/workers/kaggle_cloud.py` with strict private-only guard, slug-resolution parser (fixed real Kaggle v2 title-to-slug mismatch), bounded polling, atomic checkpoints, raw-data extension blocklist, max-byte cap, and SHA-256 `manifest.json` verification. |
| 7. Integrate MarketPrism math/ML/reliability gates (& Claude research docs when available) | **PASS** | Reuses `quant.py` purged splits (`1D=374`, `5D=780`, `20D=2970`, `60D=8810`), Platt calibration, inverse val-Brier ensemble, exact split conformal (`ceil((n+1)*(1-alpha))`), signed CQR midpoint collapse, `n_eff`, MBB CI, AURC, Holm-Bonferroni, and unchanged abstention gates. See the [integrated research matrix](docs/research/RESEARCH_IMPLEMENTATION_MATRIX.md) for subsequent changes. |
| 8. Automated HPO, ensemble comparison, calibration, conformal, selective prediction & holdout pipeline | **PASS** | Ready in `kaggle/train_pipeline.py` (bounded CPU-only HPO scored strictly on validation Brier, holdout untouched). Tested in synthetic dry-run mode. |
| 9. Minimal synthetic-data Kaggle cloud smoke test | **PASS** | Executed private kernel `vidhucode/marketprism-synthetic-smoke-test` (`kernelId: 154863655`, version 1) on Kaggle free CPU quota; completed in `11.262s`; tiny JSON artifacts retrieved & SHA-256 verified. |
| 10. Free CPU/GPU automated training template | **PASS** | `kaggle/kernel-metadata.template.json` defaults to free CPU (`enable_gpu: false`), offline (`enable_internet: false`), private (`is_private: true`). Real-data mode gated by `ALLOW_REAL_MARKET_TRAINING=true` AND `REAL_DATASET_LICENSE_APPROVED=true`. |
| 11. 90% accuracy experimental research target framing | **PASS** | Framed strictly as an **experimental research target** (`RESEARCH_ACCURACY_TARGET = 0.90`), never guaranteed, never fabricated, and never pursued by weakening reliability gates. |
| 12. Real market-data training on Kaggle | **BLOCKED** | Intentionally blocked pending explicit user approval + legal/commercial licensing confirmation. |

---

## 2. Live Kaggle Cloud Smoke Test Evidence

- **Kernel Ref:** `vidhucode/marketprism-synthetic-smoke-test` (Private, `kernelId: 154863655`, `versionNumber: 1`)
- **Resources:** Free CPU quota, GPU disabled, TPU disabled, Internet disabled, zero datasets attached.
- **Polling Transitions:** `running -> running -> running -> complete` (4 polls)
- **Cloud Runtime:** Python `3.13.18` on `Linux-6.18.67+-x86_64-with-glibc2.39`, elapsed `11.262s`
- **Pre-Installed Libraries Verified:** `xgboost: true`, `lightgbm: true`, `scikit-learn` (zero runtime pip installs required).
- **Models Evaluated (9):** `ensemble`, `forest`, `frequency`, `lightgbm`, `linear_svm`, `logistic`, `persistence`, `sgd_log`, `xgboost`
- **Split Sizes (Synthetic `n=460`, `1D`):** `train=162`, `prob_cal=40`, `cal=60`, `validation=61`, `test=82` (`82` independent origins)
- **Scientific Safeguards Verified in Cloud:**
  - `mode`: `"SYNTHETIC_SMOKE_TEST"`
  - `real_market_data_used`: `false`
  - `promoted`: `false`
  - `small_cal_inf_guard_passed`: `true` (exact conformal returns `inf` when `ceil((n+1)*(1-alpha)) > n`)
  - `abstained`: `true` (`baseline_not_beaten`, `low_confidence`, `synthetic_fixture_only`)
  - `aurc_holdout`: `0.386179` (synthetic random walk — expected near chance; NOT market accuracy)
  - `drift_z`: `1.103155`
- **Artifacts Retrieved (allowlisted small files only):** `manifest.json`, `smoke_report.json` (`8,208` bytes), `marketprism-synthetic-smoke-test.log`
- **Manifest Verification:** `verified: true` (SHA-256 prefix `1d1038aa...c3ec8673e` matched exact byte size and digest)

---

## 3. Real-World Bugs Caught & Fixed During Smoke Test

1. **Kaggle v2 Title-to-Slug Resolution:** Pushing `id: vidhucode/marketprism-synthetic-smoke` with title `"MarketPrism Synthetic Smoke Test"` caused Kaggle to resolve the server slug to `vidhucode/marketprism-synthetic-smoke-test`. Fixed `push_kernel()` to parse the server-returned `ref` and aligned metadata `id`/`title` in both `smoke-test-metadata.json` and `kernel-metadata.template.json`.
2. **Kaggle Automatic `.log` Artifact:** `kernels_output()` emits `<slug>.log` alongside user outputs. Added `.log` to `ALLOWED_ARTIFACT_EXTENSIONS` while keeping raw dataset extensions (`.csv`, `.zip`, `.parquet`, `.xlsx`, `.tsv`, `.gz`, `.tar`, `.feather`) strictly blocked.

---

## 4. Key Dataset Intelligence Highlights

Full scoring lives in [DATASET_EVALUATION_MATRIX.md](./DATASET_EVALUATION_MATRIX.md). Key takeaways:

- **Commercial Use:** **No** inspected Kaggle dataset is cleared for commercial redistribution or commercial MarketPrism production models.
- **Explicitly Rejected / High-Risk:**
  - `pratyushpuri/financial-news-market-events-dataset-2025` — explicitly **synthetic**.
  - `debashis74017/algo-trading-data-nifty-100-data-with-indicators` — 4.13 GB unverified Google Drive scrape; *"RESEARCH PURPOSE ONLY"*; pre-computed indicators risk leakage; intraday stays disabled.
  - `laveshjadon/news-nlp-features-dataset` — global pre-fit SVD leaks future distribution across chronological splits.
  - `kalyan197/...` and `sukhmandeepsinghbrar/...` — Yahoo Finance provenance + static snapshot fundamentals cause look-ahead bias if joined historically.
- **Top Non-Commercial Cloud Sandbox Candidate (if later approved):** `timontunes/nse-india-adjusted-equity-panel` (`CC BY-NC 4.0`, 2016–2026, split/bonus/dividend-adjusted, delisted stocks retained, point-in-time filing timestamps — still requires upstream provenance & cloud schema audit before use, and **strictly non-commercial**).
- **Single-Stock Horizon Reality:** Even a 10-year daily panel (~2,500–2,600 sessions) supports structural minima for `1D` (`374`) and `5D` (`780`), **not** `20D` (`2,970`) or `60D` (`8,810`).

---

## 5. Exact Manual Approvals Required Before Real Market-Data Training

1. Confirm whether **private, non-commercial sandbox benchmarking** on `timontunes/nse-india-adjusted-equity-panel` (and optionally `sudalairajkumar/nifty-indices-dataset`) is approved inside Kaggle Cloud only.
2. Specify the exact cloud dataset slugs to attach and confirm license compliance for the intended use (academic/private research vs commercial startup).
3. Explicitly authorize setting `ALLOW_REAL_MARKET_TRAINING=true` and `REAL_DATASET_LICENSE_APPROVED=true` after cloud-only schema/missingness/leakage inspection.
4. For **commercial production**, continue deferring real-data acquisition to an authorized licensed provider (e.g., Upstox integration stage + commercial vendor licensing).

> No target accuracy is assumed. Qualification uses predeclared gates and independent evaluation.

## Current benchmark stage

The loader is implemented in [kaggle_job](backend/app/workers/kaggle_job.py). The earlier smoke results describe synthetic infrastructure only. New training is REAL_TRAINING_BLOCKED by default. Private close-only results above do not authorize commercial training or inference.

The private worker records the operator-pinned version, verified input digest, validation status, security coverage and receipt time. Its local checkpoint records the resolved kernel reference, report digest, manifest and download time. The authenticated API exposes only research fields. The operator must protect the checkpoint directory from writes. Hashes detect corruption and do not authenticate a malicious writer. See the [operator guide](kaggle/README.md) and [approval checklist](DATASET_ACQUISITION_CHECKLIST.md).
