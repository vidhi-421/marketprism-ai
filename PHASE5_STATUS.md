# MarketPrism AI — Phase 5 Status Checkpoint

Updated: 2026-12-25 · Branch: `main` · Starting checkpoint: `bb0a0495f815ec28706d88290dbdca91e754fa64`

## Status Summary

- **Engineering, Scientific Audit & Readiness**: **PASS**
- **Real Market Data Import, Training & Model Promotion**: **BLOCKED** (zero authorized real NSE/BSE/AMFI files present in `C:\marketprism-data\`; automated scraping strictly prohibited by portal terms & policy).

## 1. Local Workspace & Data Folders

Prepared outside Git:
- `C:\marketprism-data\masters\` — `0` files
- `C:\marketprism-data\eod_nse\` — `0` files
- `C:\marketprism-data\eod_bse\` — `0` files
- `C:\marketprism-data\actions\` — `0` files
- `C:\marketprism-data\indices\` — `0` files
- `C:\marketprism-data\amfi\` — `0` files
- `C:\marketprism-data\financials\` — `0` files
- `C:\marketprism-data\checkpoints\` — `0` files

Verified by offline scanner: `python -m app.workers.phase5_ingest` (`ready_for_real_training: false`, zero network/Upstox calls).

## 2. Scientific Correctness Corrections Applied (Phase 5)

| Finding | Correction Applied | File |
|---|---|---|
| Finite-sample conformal quantile silent clipping when `ceil((n+1)(1-α)) > n` | Now returns `+inf`, sets `abstained=True`, and outputs `(-inf, +inf)` intervals instead of falsely pretending finite coverage. | `backend/app/services/conformal.py` |
| Weighted-conformal vs original SPCI confusion | Relabeled exponential decay method as weighted-conformal approximation and added causal lagged-residual conditional quantile estimator (`spci_lagged_quantile_forecast`, Xu & Xie 2023 inspired). | `backend/app/services/conformal.py` |
| Multi-horizon outcome leakage in online ACI | Added `horizon: int = 1` parameter + FIFO delayed-reveal buffer so residual `r_{t-h}` only updates `α_t` once matured at step `t >= h`. | `backend/app/services/conformal.py` |
| IID Wilson CIs understate uncertainty under clustered misses | Added lag-1 autocorrelation `effective_sample_size` and moving-block bootstrap 95% CI (`coverage_ci_mbb`) alongside `coverage_ci_iid`. | `backend/app/services/conformal.py` |
| Missing balanced accuracy & raw AURC | Added `compute_classification_report` (`balanced_accuracy`, `effective_n`, `accuracy_ci_iid`, `ece`) and `aurc_raw` in `risk_coverage_curve`. | `backend/app/services/conformal.py` |
| Wavelet scale jumps across power-of-2 boundaries | Added optional fixed power-of-2 `window` parameter and explicit causality invariance test. | `backend/app/services/cross_sectional.py` |
| Event-study naive constant-variance assumption | Added `degrees_of_freedom`, two-sided Student-t `p_value`, `event_vol_ratio`, and `variance_shift_warning` (>1.5× volatility spike). | `backend/app/services/fundamentals_intel.py` |
| Explicit UI status labels | Added `displayStatusLabel()` distinguishing `REAL HISTORICAL DATA`, `DEMO DATA`, `STALE DATA`, `EXPERIMENTAL MODEL`, and `INSUFFICIENT EVIDENCE`. | `frontend/src/model.js` |

## 3. Official Manual Downloads Required From You

Download only where permitted for your intended use (**personal/academic research vs commercial SaaS** — see `DATA_SOURCES.md` and `DATASET_ACQUISITION_CHECKLIST.md`):

| Source URL | Exact File | Date Range | Registration / Approval | Destination Folder | Restrictions |
|---|---|---|---|---|---|
| `https://www.nseindia.com/market-data/securities-available-for-trading` | `EQUITY_L.csv` | Latest snapshot | None for public web | `C:\marketprism-data\masters\` | Commercial redistribution requires NSE Data & Analytics license |
| `https://www.nseindia.com/all-reports` | `BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv.zip` (Jul 2024+) or `cmDDMONYYYYbhav.csv.zip` (legacy) | **≥ 374 sessions (~1.5 yrs)** for `1D` pilot; ~3.1 yrs for `5D`; ~11.8 yrs for `20D` | None for personal web download | `C:\marketprism-data\eod_nse\` | Personal/academic only; no automated scraping or commercial redistribution |
| `https://www.bseindia.com/` / `https://marketdata.bseindia.com/` | Active master + UDiFF/legacy `EQ*.CSV` | Same range (optional dual-exchange) | None for public web | `C:\marketprism-data\eod_bse\` | Commercial feeds via `datafeed.sales@bseindia.com` |
| Exchange filings / authorized corporate-action archive | `DAY,EXCHANGE,ISIN,ACTION,PRICE_FACTOR,SHARE_FACTOR,KNOWN_ON,SECTOR_INDEX,SOURCE` | Matching EOD dates | Verify source rights | `C:\marketprism-data\actions\` | `KNOWN_ON <= DAY` required (no look-ahead) |
| `https://www.niftyindices.com/` | Sector/benchmark index history | Matching EOD dates | Paid subscription for commercial use | `C:\marketprism-data\indices\` | Strict Index License Agreement required for redistribution |
| `https://www.amfiindia.com/spages/NAVAll.txt` / `portal.amfiindia.com` | Semicolon `.txt` NAV export | Latest + chunked 90-day windows | None for personal web | `C:\marketprism-data\amfi\` | Personal non-commercial use only under default Terms of Use |
| `https://dbie.rbi.org.in/` | Macro CSV/Excel (repo rate, CPI, etc.) | Monthly/quarterly | None | `C:\marketprism-data\financials\` | Cite *"Database on Indian Economy, Reserve Bank of India"* |

## 4. Actual Real-Data Counts & Model Status

- **Real securities imported**: `0` (DEMO DB holds `1` synthetic security / `2` listings / `134` synthetic bars).
- **Actual historical coverage**: None.
- **Actual models trained on real data**: `0` (`BLOCKED`).
- **Models promoted**: `0` (all fixture-trained models strictly withheld under `INSUFFICIENT_EVIDENCE`).
- **Upstox / Live intraday / Live WhatsApp / Production hosting**: Inactive by policy.

