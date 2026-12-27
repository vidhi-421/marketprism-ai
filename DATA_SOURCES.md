# MarketPrism AI — Official Data Sources & Licensing Matrix

## Research chat evidence

Authenticated `GET /v1/desk/{isin}/quote?exchange=NSE&as_of=YYYY-MM-DD` reads the latest matching unadjusted daily close. The date is optional. Both listing and daily receipt must be available at the IST cutoff. An age above three calendar days withholds the close. It never contacts a broker or treats EOD as live. The archived master, daily candles and checksummed index snapshots are separate inputs.

[Desk chat](backend/CHATBOT.md) reads promoted predictions through the same forecast gate as the dashboard. Descriptive history cannot replace failed model evidence. Current news may include explicitly enabled NewsAPI data. Replay uses timestamped archived disclosures only. No additional data licences were assumed.

## Private index and news inputs

The [panel audit](KAGGLE_INTEGRATION_REPORT.md) covers NSE equities only. It grants no additional rights for BSE, benchmarks, fundamentals, sector data, NAVs or macro data. Keep unavailable inputs empty.

Authenticated GET `/v1/desk/indices` accepts no client file path. Only after verifying the licence covers every private reader, set INDEX_SNAPSHOT_AUTHORIZED=true, INDEX_SNAPSHOT_PATH to an operator-controlled file outside Git and INDEX_SNAPSHOT_SHA256 to its independently reviewed lowercase digest. Supply a JSON array up to 16 KiB with one to four distinct records and exactly these fields.

- `name` and `source` must pair SENSEX with BSE or NIFTY 50, BANK NIFTY and INDIA VIX with NSE.
- `close` must be finite and positive. Offset-aware ISO `source_timestamp` must precede or equal `received_timestamp`, which cannot be in the future. Closes older than 24 hours are withheld. This conservative rule can suppress holidays.
- The dashboard loads private index snapshots after authentication. News context is requested on demand. NewsAPI text stays labelled unverified, with publication and receipt times. The lexicon score is explanatory only. No provider is activated by this view.

## Internal verification from 3719ed5

Public metadata matched [equity panel v3](https://www.kaggle.com/datasets/timontunes/nse-india-adjusted-equity-panel)
(CC BY-NC 4.0 label) and [index series v7](https://www.kaggle.com/datasets/sudalairajkumar/nifty-indices-dataset)
(CC BY-SA 4.0 label). The descriptions reference upstream data. Neither a
listing nor its label establishes authorization to train or redistribute.
Pin each authorized file's SHA-256 and reconcile it with an independently
approved session list and action history. No file was acquired. The table
below is a prior inventory, not fresh verification of provider terms.

NewsAPI was tested through intercepted responses only. Publication, receipt
and forecast cutoff order matter. Archive replays never fetch fresh headlines.
The seven-day window is evaluated before deduplication. The lexicon score is
explanatory only and excluded from the model and promotion path.

Updated: 2026-12-24 · Phase 4 research (no scraping or paid purchases performed).

> **Important distinction**: Personal or academic individual research access is **not** equivalent to commercial startup redistribution or public SaaS display rights. MarketPrism AI blocks automated ingestion unless the operator explicitly authorizes permitted files (`QUANT_IMPORT_AUTHORIZED=true` / `FUND_IMPORT_AUTHORIZED=true`).

| Source | Official URL | Available Data & Formats | Historical Coverage | Cost / Registration | Personal / Academic Use | Commercial Startup / Redistribution | Phase 4 Status |
|---|---|---|---|---|---|---|---|
| **NSE Reports & Archives** | `https://www.nseindia.com/all-reports` / `https://data.nseindia.com/raw-data` | Security master (`EQUITY_L.csv`), modern UDiFF Bhavcopy (`BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv.zip`), legacy CM Bhavcopy (`cmDDMONYYYYbhav.csv.zip`), delivery/turnover reports | Daily archives & multi-year historical reports (depends on portal/archive retention) | Public web download (free); commercial feeds via NSE Data & Analytics Ltd (paid) | Individual backtesting & personal research generally permitted under portal terms | **Prohibited without license** — requires NSE Data & Analytics agreement for display/API/redistribution | **BLOCKED** for automated/commercial collection; manual operator importer ready |
| **NSE Securities Available** | `https://www.nseindia.com/market-data/securities-available-for-trading` | Equity/SME/debt listing master (`SYMBOL`, `SERIES`, `ISIN NUMBER`, listing date) | Current snapshot | Free public download | Personal reference | Requires licensing for commercial redistribution | **BLOCKED** for automated/commercial collection; master importer ready |
| **BSE India & Market Data** | `https://www.bseindia.com/` / `https://marketdata.bseindia.com/` | Modern UDiFF Bhavcopy (`EQ` / `CM`); legacy CSV layouts phased out; corporate announcements & actions | Daily + historical archive | Public web download (free); commercial feeds via `datafeed.sales@bseindia.com` (paid) | Personal/academic research | **Prohibited without license** — requires BSE Domestic Data Services agreement | **BLOCKED** for automated/commercial collection; legacy & UDiFF parsers ready |
| **Nifty Indices** | `https://www.niftyindices.com/` | Benchmark & sector index histories, constituent weights | Multi-year via paid subscription / vendors | Paid subscription / formal license agreement | Limited site browsing | **Strictly prohibited without Index License Agreement** | **BLOCKED** — requires paid subscription or licensed vendor |
| **AMFI India** | `https://www.amfiindia.com/spages/NAVAll.txt` & `portal.amfiindia.com` | Latest daily NAV flat file (`;`-delimited), historical NAV portal (~90-day query windows); **no official REST API** | Daily current; chunked historical portal | Free public web page | Personal, non-commercial use only | **Prohibited by default Terms of Use** — written consent or licensed vendor (e.g., Morningstar, Value Research, CAMS, KFintech) required | **BLOCKED** for automated/commercial collection; AMFI `.txt` importer ready |
| **RBI DBIE** | `https://dbie.rbi.org.in/` | Macroeconomic, monetary, banking, interest rate & market time series (Excel/CSV/PDF) | Multi-decade | Free public repository | Permitted for research & education with attribution: *"Database on Indian Economy, Reserve Bank of India"* | Mass commercial reselling restricted; cite source clearly | **Available manually** (attribution required); no scraping performed |

## Manual Operator Workflow (Exact Files Needed to Unlock Real Data)

To move MarketPrism AI from `DEMO` to real `HISTORICAL` coverage without Upstox:

1. **Confirm legal usage rights** for your intended deployment (personal research vs commercial product).
2. **Download authorized local files** into a private directory outside Git (never commit raw archives):
   - NSE/BSE equity security master CSV (`EQUITY_L.csv` / BSE active master).
   - NSE/BSE daily EOD files (modern UDiFF CSV/ZIP or legacy CM Bhavcopy CSV/ZIP).
   - Verified corporate-action adjustment CSV (`DAY,EXCHANGE,ISIN,ACTION,PRICE_FACTOR,SHARE_FACTOR,KNOWN_ON,SECTOR_INDEX,SOURCE`).
   - Verified AMFI semicolon `.txt` NAV export (if fund analytics is desired).
3. **Run the offline pilot validator & summary CLI**:
   ```powershell
   cd backend
   python -m app.workers.pilot --dir "C:\path\to\authorized\files" --exchange NSE --source-label "NSE UDiFF Archive" --license-note "personal-research"
   ```
4. **After verification**, import into staging PostgreSQL with explicit authorization flags (`QUANT_IMPORT_AUTHORIZED=true`, `FUND_IMPORT_AUTHORIZED=true`) using `app.workers.coverage`, `app.workers.intelligence`, and `app.workers.funds`.
5. **Only after real multi-year series pass `quality` checks**, run `app.workers.intelligence train/evaluate/promote` (target 10–15 years only when actually present in verified files).

