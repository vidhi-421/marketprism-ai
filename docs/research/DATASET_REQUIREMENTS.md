# Dataset Requirements

**Purpose:** required datasets, sources, coverage, licensing, and storage/RAM/CPU estimates. Estimates are `ASSUMPTION`-based planning figures; verify before committing infrastructure.

---

## 1. Core OHLCV

- **Source (primary):** Upstox Historical Candle V3 (daily from Jan 2000; intraday from Jan 2022).
- **Coverage:** NSE/BSE listings via instrument master/search.
- **Licensing:** free API access; commercial multi-user display restricted (see `PRODUCTION_RELIABILITY.md`).
- **Storage estimate:** ~120 bytes/row incl. index overhead. Pilot 15: ~98k rows → ~25–35 MB. NIFTY 500: ~3.3M rows → ~1–1.2 GB. Full 2,000: ~13.1M rows → ~3–5 GB (6–15 GB with WAL/backups/overhead).
- **RAM/CPU:** ingestion at 1 req/s; full 2,000-stock backfill ~3–5 hours. Daily incremental ~45–60 min for 2,000 stocks.

## 2. Instrument master / ISIN

- **Source:** Upstox JSON master files (`complete.json.gz` etc.) + search API.
- **Coverage:** daily ~6 AM refresh; delisted omitted; use `instrument_key` as durable identity.
- **Storage:** small (tens of MB).

## 3. Corporate actions

- **Source:** Upstox corporate-actions by ISIN (dividends, bonus, splits, rights).
- **Coverage:** depth `[UNVERIFIED]`; point-in-time availability `[VERIFY]`.
- **Storage:** small.

## 4. Company fundamentals

- **Source:** Upstox fundamentals by ISIN (income statement, balance sheet, cash flow, profile, key ratios, share holdings, competitors).
- **Coverage:** history depth and point-in-time behavior `[VERIFY]`; values in INR crore.
- **Storage:** small-to-moderate.

## 5. Historical delisted securities

- **Source:** not verified in Upstox; BOD omits delisted; Plus covers expired contracts. Need NSE/BSE delisted archives or another authorized source.
- **Priority:** P0/P1 (survivorship bias).

## 6. Historical index membership

- **Source:** not verified; need index provider/constituent files.
- **Priority:** P1.

## 7. Financial news (historical)

- **Source:** Upstox news provides only past 7 days; historical news needs a separate authorized/licensed source.
- **Priority:** P1/P2.

## 8. AMFI mutual fund NAV

- **Source:** AMFI archive `[VERIFY]`; Upstox has a mutual-fund master but NAV history endpoint not verified.
- **Priority:** P2.

## 9. Macroeconomic indicators

- **Source:** RBI/DBIE, MoF, or licensed macro provider `[VERIFY]`.
- **Priority:** P2.

## 10. Sector classifications (point-in-time)

- **Source:** NSE/BSE sector indices or licensed classification `[VERIFY]`.
- **Priority:** P2.

## 11. Minimum viable pilot

- **10–20 stocks**, 10+ years daily OHLCV, corporate actions, basic fundamentals.
- **Expansion:** 50 → NIFTY 500 → all eligible.

## 12. CPU/RAM/compute

- **Pilot:** trivial (MBs, seconds).
- **NIFTY 500:** ~1 GB storage, minutes-to-hours ingestion, training on CPU feasible with simple models.
- **Full universe:** ~3–5 GB storage (6–15 GB with overhead), ~3–5 hours ingestion, training feasibility depends on model complexity; keep models simple.
- **Libraries:** pandas, numpy, scipy, scikit-learn, lightgbm/xgboost, statsmodels, arch, psycopg, supabase client, playwright (tests only).

---

*End of Dataset Requirements.*