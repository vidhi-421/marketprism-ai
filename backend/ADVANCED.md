# Advanced research audit

Baseline 8709f25 (before this milestone). COMPLETE means implemented in the repository. It does not imply live operation.

| Area | Baseline | Evidence and gap |
|---|---|---|
| API, dashboard, authentication | COMPLETE | FastAPI, private bearer access, static modules, data status and abstention |
| Historical ingestion | PARTIAL | coverage, nse, exchange adapters support NSE/BSE master, CSV/ZIP UDiFF, ISIN, tags, dated daily records, duplicate checks. Missing adjustment and session audit |
| Indicators | PARTIAL | technical and candlesticks implement fixed-window RSI, MACD, ATR, typical-price volume proxy, volume, trend, zones and patterns. Missing rolling statistics and sector comparison |
| Forecast and evaluation | PARTIAL | chronological 1/5/20-day signals, demo ledger, stale gating. No trained comparison, 60-day model or drift registry |
| Trained model registry and calibration | MISSING | requires offline training and independent holdout |
| Funds | PARTIAL | verified scheme snapshot, plan, option, costs, Riskometer and comparison. Missing time series and SIP |
| Planning and risk | PARTIAL | session-only profile, reserve, budget, Kelly, scenarios to 10%. Missing liabilities and larger shocks |
| Explanation safety | COMPLETE | optional constrained bilingual wording, consent, local fallback. No paid calls needed |
| Database and automation | PARTIAL | versioned migrations, restricted roles, RLS, ingestion and evaluation workers, six inactive workflows. Additional tables and worker needed |
| Verification | COMPLETE | regression tests, browser smoke, backend CI, PostgreSQL, migrations, Docker and secret checks |
| Real training, intraday, fund performance | BLOCKED | dedicated project read-only audit found zero listings and daily rows, no fund schema. No authorized source files in checkout. No point-in-time universe evidence |

## Architecture and data boundaries

The existing `marketprism_coverage.daily` archive remains the raw source. Its exchange/ISIN/date key survives deletion of a master listing. The new worker joins only dated observations, never filters through today's master, and writes an independent registry and outcomes ledger. This reduces current-list selection bias but cannot establish completeness of an operator's universe. Include former constituents, suspended and delisted names and audit missing series before any cross-sectional conclusion. No portfolio performance or execution assumptions are made.

Run commands from `backend` in the same Python 3.12 virtual environment. Use a private staging database first. Configure the existing protected DATABASE_URL and, for the dedicated hosted deployment, SUPABASE_URL. Install the existing base migrations, runtime roles, coverage and verified fund catalog per the [backend guide](README.md) and [deployment instructions](../DEPLOYMENT.md). Never repeat a one-time install. With the migration owner run the new schema once.

```sh
python -m app.workers.intelligence install
```

This adds marketprism_quant with RLS. API can read, worker can read and append. Neither has UPDATE, DELETE or TRUNCATE privileges. Worker also receives RLS-protected archive read access. Installation is transactional and fails on an existing schema. Test in an isolated database, back up first and keep the schema private. Hosted installation and production schedules are manual.

## Authorized historical inputs

Use only licensed or permitted operator files. Do not download around restrictions. The existing coverage commands accept CSV or a ZIP containing one CSV. Substitute actual paths and publication dates. Repeat per exchange with the corresponding files.

```sh
python -m app.workers.coverage master --exchange NSE --as-of YYYY-MM-DD master.csv
python -m app.workers.coverage tags --as-of YYYY-MM-DD classifications.csv
python -m app.workers.coverage eod --exchange NSE first.zip next.csv
python -m app.workers.coverage eod --exchange BSE bse.zip
```

The master and tags importers replace snapshots. Provide complete verified snapshots only. EOD appends and rejects revisions. Keep DEMO and test files out of the archive. For each new intelligence import, authorize it explicitly with QUANT_IMPORT_AUTHORIZED=true in that process and compare against a separately trusted SHA-256 of the entire file. A checksum alone cannot prove licensing, data authenticity or completeness.

```sh
python -m app.workers.intelligence import --file sessions.csv --sha256 HEX_DIGEST
python -m app.workers.intelligence quality --series NSE:ISIN
python -m app.workers.intelligence import --file nav.txt --sha256 HEX_DIGEST
```

- Session CSV or ZIP header is `DAY,EXCHANGE,ISIN,ACTION,PRICE_FACTOR,SHARE_FACTOR,KNOWN_ON,SECTOR_INDEX,SOURCE`. Supply the complete independently verified trading calendar for each series with ISO dates. Match one daily bar per session. Use `none` and factors 1 only for verified unaffected sessions. For `split` or `bonus`, supply the exchange adjustment ratio old shares / new shares in both fields. For `dividend`, use the published positive price multiplier below 1 and share factor 1. Do not infer from jumps. Compound actions without a supported authoritative factor must be withheld. KNOWN_ON must be no later than the effective session. Provide one consistent, historically applicable sector index level per day or leave the full column blank. Source must be a public provenance label without credentials.
- The worker scales prices forward by inverse cumulative factors and volume by cumulative share factors, with no future events applied to earlier inputs. It rejects unmatched, nonpositive-volume, discontinuous or suspicious histories. Calendar gaps above five days block even legitimate long closures pending review. A date omitted from both inputs may escape detection.
- For growth funds first import the complete authorized scheme snapshot via the existing funds worker and enable FUND_PROVIDER=verified-import. Preserve scheme code as scheme_id, plan and option separately. Use a permitted semicolon AMFI .txt report with Scheme Code, Net Asset Value and Date (DD-Mon-YYYY) columns or normalized CSV/ZIP `SCHEME,DAY,NAV,BENCHMARK,SOURCE`. Benchmark must be a consistent comparable index level for each date or be omitted. Non-numeric NAVs require operator review. No missing values are imputed. Imports are append-only, exact duplicates are harmless, conflicting revisions roll back.
- POST /v1/mutual-funds/{scheme_id}/history takes monthly and optional goal in INR. Requires fresh master and growth NAV within seven days. Gaps above seven days block. CAGR uses 365.25 days per year after at least 365 days, rolling year uses the last available observation on or before the prior 365-day cutoff. Volatility is sample log-return deviation times square root of 252. SIP assumes fractional units on the first observed date in each month. Taxes, loads and cash drag are excluded. Monthly contributions are hypothetical. Missing distributions prevent equivalent IDCW analysis.

## Training and evaluation

```sh
python -m pip install -r requirements.txt -r ml-requirements.txt
python -m app.workers.intelligence train --series NSE:ISIN
python -m app.workers.intelligence evaluate --series NSE:ISIN
pytest -q -s tests/test_quant.py
```

Replace ISIN with the actual identifier. Run after verified EOD and session imports. QUANT_RETRAIN_DAYS defaults to 1 calendar day between origins. QUANT_MODEL_DIR defaults to .models and must be a protected local directory outside public assets. Secure the model store with the same access and backup controls as the source archive. Objects are content-addressed pickle files for trusted offline analysis only. Never load untrusted artifacts. API processes use only the stored JSON reports. Retain the exact environment, dataset digest, model version, code commit and artifact hash for reproduction. Rerunning one series/version/origin is idempotent. Set a new version for a changed algorithm.

- Each origin uses the trailing 50 sessions. Technical features include EMA, SMA, Bollinger bands using population dispersion, sample daily log volatility, maximum drawdown, relative sector return when complete and a typical-price volume proxy. Daily bars do not supply trade-level VWAP or intraday forecasts.
- Four horizons predict positive vs nonpositive close returns. Seed 421. Compare logistic regression, random forest, XGBoost and LightGBM against historical frequency and last-session direction. Fit scalers only on training observations. Chronological blocks are 50% training, 15% sigmoid calibration, 15% model selection by Brier score and 20% rolling-origin holdout. Purge labels touching the next block. Within-block labels can overlap. Alongside fixed holdout scores, three expanding-window refits of the selected model family each use fresh, purged calibration data before their evaluation block. No random shuffles. This is forecast scoring only, with no hypothetical trading strategy, commissions or strategy drawdown.
- Expected return mixes training class means by calibrated probability. The nominal 90% range uses calibration residual quantiles, with no promise of future coverage. Downside uses the negative lower bound floored at zero. Accuracy, precision, recall, F1, MAE, RMSE, Brier and interval coverage are unit fractions or decimal return errors. Logistic importance is absolute standardized weight, tree importance is model-specific.
- Suppress inference on sparse support, fewer than 30 spaced holdout origins, failure to beat both baselines on accuracy and Brier on validation and holdout, empirical coverage below 80%, absolute recent standardized feature mean above 3 or confidence below 60%. These are screening assumptions, not statistical guarantees. Model evidence expires after three calendar days or a newer EOD row. GET /v1/securities/{isin}/models?exchange=NSE requires private access. The evaluation worker appends matured outcomes only when the historical digest still matches.
- Keep the existing automation and n8n previews inactive until authorized. Use an external scheduler only after approval. Run quality, evaluate and train in that order, retry transient database failures with bounded backoff, and investigate drift or any rejected input before continuing. No AI calls are used. Keep Adaption disabled and Upstox optional.

## v2 release controls

Run `python -m app.workers.intelligence install-releases` once after intelligence.sql. Use `quality --series NSE:ISIN` for missing session dates and horizon counts. Probability calibration now uses a purged tail of the training block, separate from interval residuals. Run `cycle` explicitly to evaluate and retrain due series. Drift above 3 bypasses the cadence on the next origin. No schedule is installed. Use `metrics --series NSE:ISIN` for all matured v2 candidates including shadow runs. Use `promote --series NSE:ISIN --horizon 5` after review or `rollback` with the same arguments. Rollback restores the previous selection, never expired estimates. Without current approval the API withholds estimates. Intraday processing accepts verified minute-open bars and an explicit IST calendar in app.services.intraday. Its horizons count bars and its outputs are evaluation only.

## Remaining manual verification

Obtain permission for real exchange history, verified action factors, sector series, AMFI data and benchmark histories. Install private schemas in staging, test scoped identities, import audited files, check coverage, then run historical training and independent out-of-sample review. Verify production backup and restore before hosted rollout. No real performance, live-feed readiness or automatic retraining is implied by fixture tests.

## Current evidence flow and backtest checks

The baseline table above is historical. Use the [current matrix](../READINESS.md) for release decisions.

- The dashboard sends authenticated requests to FastAPI. The private models route reads the registry, release history and matured outcomes for the selected exchange and ISIN. Outcome aggregation also filters by model version and horizon. MAE and RMSE use fractional returns. The last target date describes outcome maturity, independently of forecast origin. Expired models may retain historical scores but cannot supply a current prediction.
- The DEMO accuracy route uses its own persistence ledger. The dashboard requests only its supported daily result. Kaggle evidence comes from the protected checkpoint through a separate read-only route. No benchmark can promote itself.
- After validating authorized source files, run quality, evaluate and train using the commands above. Inspect all four horizons for missing history, purged boundaries, calibration support, holdout coverage and drift. Do not select models or thresholds using holdout results.
- For a replay, select a private listing and a completed session or request GET `/v1/desk/{isin}/backtest?exchange=NSE&as_of=YYYY-MM-DD`. Check the source date and every matured target against the cutoff. Repeat with later bars appended and compare the earlier output. Replay is based on session dates. Without historical publication vintages it cannot prove what was known at publication time.
- Run `python -m pytest -q tests/test_quant.py tests/test_kaggle_research.py tests/test_intelligence.py tests/test_scientific.py` from backend. Database integration requires an empty disposable loopback database.

## Daily v3 operator sequence

1. Complete the [dataset approval checklist](../DATASET_ACQUISITION_CHECKLIST.md).
   Both `ALLOW_REAL_MARKET_TRAINING=true` and `REAL_DATASET_LICENSE_APPROVED=true`
   are required for the daily training, cycle and promotion commands. Leave
   both unset for offline software verification.
2. For approved private research follow the [Kaggle guide](../kaggle/README.md).
   Archive the signed-off inputs, calendar and result manifest. Compare both
   baselines, the individual models and the diagnostic ensemble. Record missing
   evidence separately for each horizon. Do not import a Kaggle report as a release.
3. For a separately authorized daily archive, run the quality check before fitting.
   Review the three purged folds, calibration, coverage, drift and digest before
   explicit promotion. Use the [private endpoint](README.md#private-daily-forecast)
   to verify the selected session and verify abstention after rollback in isolation.
