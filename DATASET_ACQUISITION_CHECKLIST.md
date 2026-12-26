# MarketPrism AI — Real Dataset Acquisition Checklist

Updated: 2026-12-25 · No scraping, no Upstox, no paid APIs required for personal/academic pilot testing.

> **Legal boundary**: Downloading public exchange files manually for **personal research or academic backtesting** differs strictly from **commercial SaaS redistribution**. Do **not** launch a public/commercial product using free portal downloads without written vendor licenses from NSE Data & Analytics Ltd, BSE Domestic Data Services, NSE Indices Ltd, or licensed AMFI distributors.

## 1. Official Sources & Exact Required Files

| Dataset | Official URL | Exact File Name / Format | Historical Range | Purpose |
|---|---|---|---|---|
| **NSE Equity Master** | `https://www.nseindia.com/market-data/securities-available-for-trading` | `EQUITY_L.csv` (`SYMBOL,SERIES,NAME OF COMPANY,ISIN NUMBER`) | Latest snapshot (+ historical delisted snapshots if available) | Listing directory & ISIN mapping |
| **NSE Daily EOD (UDiFF, July 2024+)** | `https://www.nseindia.com/all-reports` | `BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv.zip` | Daily trading days | Modern OHLCV + turnover |
| **NSE Daily EOD (Legacy)** | `https://www.nseindia.com/all-reports` | `cmDDMONYYYYbhav.csv.zip` | Up to 10–15 years (if manually permitted) | Historical backfill |
| **BSE Equity Master & EOD** | `https://www.bseindia.com/` / `https://marketdata.bseindia.com/` | Active master CSV + UDiFF CM zip or legacy `EQDDMMYY.CSV` | Same range as NSE | Dual-exchange cross-check |
| **Corporate Actions** | Exchange filings / authorized corporate action archive | Custom normalized CSV: `DAY,EXCHANGE,ISIN,ACTION,PRICE_FACTOR,SHARE_FACTOR,KNOWN_ON,SECTOR_INDEX,SOURCE` | Every split/bonus/dividend & trading session date | Leakage-free price/volume adjustments |
| **Sector & Benchmark Indices** | `https://www.niftyindices.com/` (licensed / subscription for commercial use) | `DAY,INDEX,CLOSE` (or merged into `SECTOR_INDEX` column above) | Matching EOD dates | Beta, relative strength, sector regime |
| **AMFI Mutual-Fund NAV** | `https://www.amfiindia.com/spages/NAVAll.txt` / `portal.amfiindia.com` | Semicolon `.txt` (`Scheme Code;...;Net Asset Value;Date`) | Daily + chunked 90-day windows | Fund CAGR, rolling returns, SIP/lump-sum |
| **RBI Macro Series (optional)** | `https://dbie.rbi.org.in/` | CSV/Excel with attribution: *"Database on Indian Economy, Reserve Bank of India"* | Monthly/quarterly | Macro feature fusion & risk-free rate |

## 2. Smallest Authorized Pilot Dataset (Fastest Path to Real Training)

- **Scope**: 10–20 liquid NSE mainboard stocks spanning 3–4 sectors (+ optional delisted names to reduce survivorship bias).
- **Minimum history by horizon (`quant.readiness(0)`, thresholds unchanged)**:
  - **`1D` pilot**: **≥ 374 trading sessions (~1.5 years)** → smallest valid real-data ML smoke & evaluation dataset.
  - **`5D` horizon**: **≥ 780 trading sessions (~3.1 years)**.
  - **`20D` horizon**: **≥ 2,970 trading sessions (~11.8 years)**.
  - **`60D` horizon**: **≥ 8,810 trading sessions (~35 years)** (single-stock stays properly abstained on shorter histories).

## 3. Recommended Local Folder Structure (Outside Git!)

```text
C:\marketprism-data\
  masters\        # EQUITY_L.csv, bse_master.csv, tags.csv
  eod_nse\        # BhavCopy_NSE_CM_*.csv.zip or cm*bhav.csv.zip
  eod_bse\        # UDiFF or legacy EQ*.CSV
  actions\        # sessions_factors.csv (with KNOWN_ON <= DAY)
  amfi\           # NAVAll.txt / historical_nav.txt
  checkpoints\    # pilot_ckpt.json (auto-managed)
```

*(Never commit raw exchange archives or `.models/` artifacts to GitHub.)*

## 4. Exact Validation & Import Commands (PowerShell)

```powershell
cd backend

# 1. Offline validation pilot (zero DB writes, zero network, zero Upstox)
python -m app.workers.pilot `
  --dir "C:\marketprism-data\eod_nse" `
  --exchange NSE `
  --format auto `
  --source-label "NSE Bhavcopy Archive" `
  --license-note "personal-research" `
  --checkpoint "C:\marketprism-data\checkpoints\nse_ckpt.json" `
  --amfi-file "C:\marketprism-data\amfi\NAVAll.txt" `
  --run-quant

# 2. Import master + classifications + EOD into staging PostgreSQL
python -m app.workers.coverage master --exchange NSE --as-of YYYY-MM-DD "C:\marketprism-data\masters\EQUITY_L.csv"
python -m app.workers.coverage eod --exchange NSE "C:\marketprism-data\eod_nse\*.zip"

# 3. Compute SHA-256 and import verified corporate-action factors + AMFI NAV
$sha = (Get-FileHash "C:\marketprism-data\actions\sessions_factors.csv" -Algorithm SHA256).Hash.ToLower()
$env:QUANT_IMPORT_AUTHORIZED="true"
python -m app.workers.intelligence import --file "C:\marketprism-data\actions\sessions_factors.csv" --sha256 $sha
$env:QUANT_IMPORT_AUTHORIZED="false"

# 4. Check quality, train, evaluate (CPU-only, offline)
python -m app.workers.intelligence quality --series NSE:INE002A01018
python -m app.workers.intelligence train --series NSE:INE002A01018
python -m app.workers.intelligence evaluate --series NSE:INE002A01018
```

## 5. Estimated Storage & Computation Requirements

- **15 years daily EOD (2,000 NSE equities)**: ~7.5M rows (~120–250 MB compressed ZIPs; ~1.2–2.0 GB in PostgreSQL with indexes).
- **CPU-only training (1 stock, 4 horizons, 4 models + ensemble)**: ~10–40 seconds on a modern laptop CPU (zero GPU required for tabular GBDT/linear/ARIMA/GARCH/conformal models).
- **Disk for model artifacts**: ~1–3 MB per stock-origin (`QUANT_MODEL_DIR=.models` kept private outside public web root).


## Manual approvals for a Kaggle benchmark

- [ ] Verify private research rights, upstream restrictions, attribution and retention terms for the exact version. Record authorization outside Git. Leave both training flags off while unresolved.
- [ ] Inspect the file inside Kaggle. Verify SHA-256, schema, exchange sessions, listing and delisting history, symbol changes, point-in-time availability and adjustment methodology. Reject retrospectively revised features unavailable at each origin.
- [ ] Prepare the [private job specification](kaggle/README.md) with an independent calendar. Verify the account, offline CPU quota and private output directory. Never upload credentials or raw observations.
- [ ] Enable the two flags only for the approved invocation. Review coverage, residual calibration, holdout and abstention reasons. Keep outputs outside the model registry. Commercial use needs separate rights.

## Evidence to retain outside Git

- [ ] Record reviewer, scope, expiry, dataset slug, exact version and input SHA-256. Retain the upstream permission record and an independent calendar including exceptional sessions.
- [ ] Confirm adjustment factors and publication timestamps for the selected history. Check inactive securities and exclusions. Reject inputs that cannot establish availability at each prediction origin.
- [ ] After approval, reconcile output hashes, row counts and holdout dates with the private job. Record the decision for each horizon. Revoke temporary training flags after the job.

## Release review of benchmark inputs

- [ ] Independently verify the exact downloaded bytes inside the private kernel against the approved digest. On mismatch, quarantine the job, preserve the previous report and obtain a new reviewed version. Do not automatically repin the changed file.

- [ ] Compare the canonical calendar digest and count with an independent record from the authorized exchange calendar. Include holidays and special sessions. Pin the full interval width before inspecting the holdout.
- [ ] Match the exact slug, version, input digest, research permission and selected instrument. Verify the first and last sessions and every missing session by identity. Confirm duplicate, OHLC, adjustment and publication-time checks on the actual file.
- [ ] If either approval flag is absent, record REAL_TRAINING_BLOCKED. Leave every real metric unreported. Never use a synthetic benchmark to fill the gap.

## Required sign-off before a private benchmark

- [ ] Record the owner, permitted use, attribution, expiry, redistribution limits and approval record. Verify the original source and version independently.
- [ ] Bind the exact file and SHA-256 to that version. Record the exchange calendar source, covered dates, ordered sessions, timezone and calendar digest.
- [ ] Reconcile identifiers and delistings. Reject duplicate or missing sessions, invalid OHLCV, absent required columns and unverifiable adjustment factors.
- [ ] Verify when features became observable, including sector data, restatements, action disclosures and effective dates. Same-date metadata alone cannot establish availability at the daily cutoff.
- [ ] Only after review, separately authorize the two training flags in protected configuration. Neither approval is currently enabled.
