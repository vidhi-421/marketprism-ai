# MarketPrism AI — Phase 4 Status Checkpoint

Updated: 2026-12-24 · Branch: `main` · Baseline Phase 3 commit: `2d5a6303ddf55dc3d5d1a393df949c94a8b56000`

## Status Legend

- `PASS` — Implemented and successfully verified in tests.
- `PARTIAL` — Implemented, with remaining gaps or only partially verified.
- `BLOCKED` — Requires unavailable licensed data, credentials, permissions, or infrastructure.
- `NOT TESTED` — Implemented but not yet executed.

## 1. Phase 4 Implementation Tracker

| Area | Status | Evidence / Blocker |
|---|---|---|
| **Repository audit & checkpoint** | PASS | Verified `origin/main` = `2d5a630`; preserved pre-existing editor newline/indent diffs untouched. |
| **Authorized source & licensing research** ([DATA_SOURCES.md](DATA_SOURCES.md)) | PASS | Researched NSE, BSE, Nifty Indices, AMFI, RBI DBIE; documented commercial vs personal/academic licensing boundaries. |
| **Legacy Bhavcopy + Modern UDiFF + Turnover ingestion** (`history_pipeline.py`) | PASS (pipeline) / BLOCKED (real files) | Auto-detects modern UDiFF, legacy NSE CM Bhavcopy (`cm*.csv`), and legacy BSE Bhavcopy (`EQ*.CSV`); preserves turnover (`TTLTRFVAL`/`TOTTRDVAL`/`NET_TURNOV`), SHA-256 checkpoints, quarantine reports, calendar checks, synthetic provenance rejection. |
| **Manual local pilot CLI** (`workers/pilot.py`) | PASS (CLI) / BLOCKED (real files) | Single offline command validates authorized EOD directories and AMFI `;`-delimited `.txt` files, optionally checks `compute_quant_suite`; zero network/Upstox calls. |
| **Ensemble ML, ECE calibration & regime metrics** (`services/ensemble.py`) | PASS (fixture smoke) / BLOCKED (real data) | Validation-Brier-weighted soft-voting ensemble (`daily-ensemble-v1`), binned Expected Calibration Error (ECE), train-quantile volatility regime slicing (`low_vol`/`normal_vol`/`high_vol`), identical strict abstention gates. Zero weakening of `quant.py`. |
| **Mathematical research validation & experimental candidates** ([MATH_VALIDATION_REPORT.md](MATH_VALIDATION_REPORT.md), `research_models.py`, `test_math_validation.py`) | PASS (reference verified) / BLOCKED (real data) | Verified MACD(12,26,9), Wilder ADX, CCI typical-price, GBM log-return drift, first-passage `target==last` boundary fix, exact `readiness(0)` minimums (`1D=374`, `5D=780`, `20D=2970`, `60D=8810` sessions), Wilson CIs, ARIMA, GARCH(1,1), Beta calibration, MBB intervals, quantile regression, regularized L1 selection, purged stacking, regime detection, champion/challenger gate. |
| **Scientific research integration** ([SCIENTIFIC_AUDIT.md](SCIENTIFIC_AUDIT.md), [DATASET_ACQUISITION_CHECKLIST.md](DATASET_ACQUISITION_CHECKLIST.md), `conformal.py`, `cross_sectional.py`, `fundamentals_intel.py`, `test_scientific.py`) | PASS (verified) / BLOCKED (real data) | Split Conformal, CQR, ACI, weighted sequential conformal, risk-coverage/AURC, date-grouped purged cross-sectional splits, survivorship audit, Haar wavelets, calibrated SVM/SGD baselines, financial ratios, sector checklists, DCF/PE valuation scenarios, event-study CAR, credibility-weighted news/lexicon sentiment, point-in-time feature fusion, combined bilingual deterministic notes. FinBERT and LSTM honestly documented as `DEFERRED`. |
| **`009_notifications.sql` Postgres 16 migration + RLS test** (`tests/test_notifications_db.py`) | PASS (verified in CI Postgres 16) | Verified green in GitHub Actions `Backend` run `51641532051` on `82e8adb`. |
| **Real NSE/BSE historical data collection (10–15y)** | BLOCKED | Automated/commercial downloads prohibited without license; zero authorized raw files supplied. |
| **Real-data ML training & accuracy metrics** | BLOCKED | Dependent on verified real historical datasets. Zero fabricated metrics or promoted models. |
| **Real AMFI mutual-fund live ingestion** | BLOCKED | AMFI Terms of Use restrict commercial redistribution; manual `.txt` importer ready. |
| **Upstox / Live intraday (`1m/5m/15m/30m`)** | BLOCKED | Strictly disabled per policy (final manual stage). |
| **Live WhatsApp / Kapso & Production hosting** | BLOCKED | Strictly inactive per policy (manual stage only). |

## 2. Environment Notes

- Local Windows workspace: Node v24.21.0, Python 3.12.13 (`scratch/be-venv` with `requirements.txt` + `ml-requirements.txt`), Microsoft Edge (Playwright).
- No local `docker`, `psql`, `pg_ctl`, or `initdb` installed → real PostgreSQL 16 verification runs in GitHub Actions `Backend` workflow (`tests` + `migrations` jobs).
