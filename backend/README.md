# MarketPrism DEMO
From backend with Python 3.12 run `pip install -r requirements.txt`, `pytest -q` and `uvicorn app.main:app`. Check /health and /ready. Timestamps use a frozen synthetic replay clock.

## Replay contract
GET /v1/securities returns one fictional ISIN, INDEMO000001. Append /INDEMO000001 to the directory URL for detail, then /candles?exchange=BSE&interval=5m or /research?horizon=1D&locale=hinglish. The /forecast route shares the research contract. English and NSE are defaults.

The default response contains one unadjusted synthetic bar per venue and interval (1m, 5m, 15m, 30m, 1H, 1D, 1W, 1M). Use `?interval=1D&limit=60` for up to 60 synthetic weekdays. Other intervals have only one observation. No gap filling. The fixed receipt time is one second after close. Set MAX_AGE_SECONDS in the process environment to change the freshness limit. Missing or rejected bars cause HTTP 503 and an abstention. Inspect /v1/reliability/status for affected keys.

Horizons 5m, 15m, 1D and 1W reuse the corresponding close and extremes. Equal odds are illustrative assumptions. /v1/accuracy abstains until evaluated outcomes exist. No model training or external feed runs.

GET /v1/market/overview summarizes directory coverage. GET /v1/securities/INDEMO000001/indicators?exchange=NSE uses 60 unadjusted daily candles. RSI and ATR use simple 14-period windows, MACD uses 12/26 EMAs and a 9-period signal, volatility is the sample deviation of 20 daily fractional returns, and VWAP weights typical prices across the full window. The replay ignores exchange holidays.

See [deployment](../DEPLOYMENT.md) for optional PostgreSQL persistence. Run pytest with TEST_DATABASE_URL pointing at an empty disposable database to include the integration test. It creates and modifies fixtures and refuses an existing marketprism schema.

## Research chatbot

POST `/v1/chat/research` accepts a question (3–500 characters), optional NSE symbol and locale (`english` or `hinglish`). For example:

```json
{"question":"TCS aur INFY ka 1 month comparison","locale":"hinglish"}
```

The default DEMO mode works offline. Ask for a market overview to see synthetic directory coverage. Other requests abstain when verified data is unavailable. Setting the main provider to a live provider is neither necessary nor supported.

For private NSE research, configure PRIVATE_USERS as described in DEPLOYMENT.md and use a private bearer token. Set these environment variables before starting FastAPI on the same host as Ollama:

```dotenv
RESEARCH_CHAT_MODE=nse
RESEARCH_LLM_PROVIDER=ollama
```

Ollama is the default selector. The backend calls `http://localhost:11434/api/chat` with `qwen3:4b`, no API key, no streaming and a constrained JSON schema. Check that `ollama list` includes this model. In Docker, localhost refers to the container itself. Run FastAPI directly on the Ollama host for this configuration. The model gets the question and optional symbol. Its text is never returned as market data. Local inference has a 180-second read timeout for CPU cold starts and the full request has a 205-second inference and retrieval budget. An offline model, invalid plan or timeout causes abstention without retrying through a cloud provider. Set RESEARCH_CHAT_MODE=demo for the offline directory fallback.

To opt into OpenAI instead, approve transmission of question text and possible model charges, then explicitly set RESEARCH_LLM_PROVIDER=openai, RESEARCH_LLM_MODEL to the approved strict tool-calling model and OPENAI_API_KEY through protected server configuration. OpenAI credentials alone do not select that provider. Storage is disabled on the Chat Completions request.

Both providers use the same allowlist and symbol, date and argument checks. Only validated arguments go to the two fixed NSE MCP hosts and the backend formats the explanation locally. No user identifier, raw question or provider result is written to chat audit metadata. With PostgreSQL this uses audit_events, otherwise structured server logs. Never submit secrets in questions.

Supported research includes the Nifty 50 overview, quotes, gainers or losers, turnover leaders, one-to-three-month history, comparison of two to five tickers, and trailing-year corporate actions. Use explicit NSE tickers and ISO dates. Market answers use NSE_DELAYED. Current-day data may be delayed by 1–3 minutes. The source timestamp retains the NSE trading date for daily data or ex-date for corporate actions, without inventing a time. Check abstained before displaying results. Unverified responses have no source timestamp. Trading requests return 403. Missing configuration and outages return 503. Timeouts return 504. Invalid or insufficient data returns an abstention. No order or delivery operation is available.

## Unified Indian equity coverage

The default securities and candles routes still use DEMO. The private archive is opt-in and independent of NSE MCP research chat, forecasts and scheduling. A failed archive or Analytics request abstains, never substituting a DEMO price. No archive data is bundled.

### Operator setup

Use PostgreSQL with the existing marketprism_api group (see DEPLOYMENT.md). Use a migration account to run the install command once on the intended database. This optional schema has its own lifecycle and does not change the replay migration registry. Use an owner-scoped import job, keep marketprism_coverage outside Supabase exposed schemas, and include it in backups if your data agreement permits. API sessions have read-only policies. Configure PRIVATE_USERS and send a private bearer token for every archive or Analytics request. Enable access only where source permissions cover those users.

From backend, use only authorized local files kept outside Git. Replace DATE with each snapshot's actual YYYY-MM-DD publication date and replace the paths below. Each invocation commits atomically. Masters, instrument maps and classifications are **complete replacements** of their respective snapshots (per exchange for masters and instrument maps). EOD imports append observations. Identical rows are idempotent and conflicts roll back the batch.

```sh
python -m app.workers.coverage install
python -m app.workers.coverage master --exchange NSE --as-of DATE /data/EQUITY_L.csv
python -m app.workers.coverage master --exchange BSE --as-of DATE /data/bse-active-equities.csv
python -m app.workers.coverage eod --exchange NSE /data/nse-day1.zip /data/nse-day2.zip
python -m app.workers.coverage eod --exchange BSE /data/bse-day1.csv
python -m app.workers.coverage tags --as-of DATE /data/classifications.csv
```

- [NSE security master](https://archives.nseindia.com/content/equities/EQUITY_L.csv) uses EQ series. Use [NSE reports](https://www.nseindia.com/all-reports) and [BSE Bhav Copy](https://www.bseindia.com/markets/MarketInfo/BhavCopy.aspx) final UDiFF cash-market STK files (UTF-8 CSV or one CSV per ZIP). NSE records without EQ series are excluded. No intraday interpolation, corporate-action adjustments or price fills are performed. Use completed official files only.
- Export the active equity segment from [BSE List of Securities](https://www.bseindia.com/corporates/List_Scrips.html). Supply Security Code, Security Id, Issuer Name or Security Name, ISIN No and optional Status, Industry and Sector. Availability and download permissions vary. Do not automate around access restrictions.
- Optional classifications CSV columns are ISIN, sector, industry, market_cap, indices, liquidity, source. Use pipe-separated index names, named market-cap and liquidity categories, and a source attribution per row. Missing classifications remain null. No classification is inferred from prices. Tags take precedence over explicit BSE fields.
- ISIN identifies the security. A single ISIN has one directory entry with separate venue records. Different share classes with distinct ISINs remain distinct even when issuer names match. NSE supplies the display name when present. Historical rows retain their own symbols. Only securities in a currently imported master are searchable.

### Optional authorized NSE retrieval

NSE publishes an [equity master](https://www.nseindia.com/market-data/securities-available-for-trading)
and [final CM UDiFF reports](https://www.nseindia.com/all-reports). The
[website terms](https://www.nseindia.com/static/nse-terms-of-use) restrict automated
collection and simulation. Public visibility alone does not authorize this job.
Leave `NSE_ARCHIVE_AUTHORIZED` unset unless you have separate permission for
automated access to these archive files, storage and the intended research
uses, including replay. The switch records an operator decision and confers no
rights. Keep BSE on the authorized local-file path, including after HTTP 406.
Never use an alternate host to circumvent denial.

From backend, run `python -m app.workers.nse install` once after coverage setup
with the archive owner, on the same protected database as the file importer.
This optional extension adds owner-only RLS tables for receipts and a shared
request gate. Include them in archive backups. Use the isolated archive import
job, never the web server or the DEMO worker, for these commands.

Only when authorized, set `NSE_ARCHIVE_AUTHORIZED=true` in that job's environment
and schedule the following separate commands on permitted reporting days.

```sh
python -m app.workers.nse master
python -m app.workers.nse eod
```

For example, run the master at 17:00 IST and daily EOD at 17:15 IST before
the 18:30 scan. No schedule is installed automatically. EOD defaults to the
current Indian date after 16:30 IST. Use `--day YYYY-MM-DD` for one completed
historical session. Holidays, missing reports and invalid files abstain with
nonzero status. No previous session is silently substituted. An optional
`--sha256` accepts a trusted lowercase 64-character digest of the original file.

- One HTTPS GET per run at most, one attempt per five minutes per database,
  no redirects or external fallback, 10-second I/O timeout and 30 seconds overall.
  Denials and throttling extend the cooldown to at least an hour. Stop the
  schedule on access denial and review permissions. Honor longer provider limits.
- Validation checks the ZIP member, size, CRC, CSV schema, exchange, session,
  unique eligible ISINs and OHLCV. Safety limits are 8 MiB transferred, 32 MiB
  expanded, at least 1,000 eligible securities and at most 5% master shrinkage.
  Review legitimate format or universe changes manually.
- Successful output is HISTORICAL. EOD uses the verified session date. The
  master uses the server's Last-Modified date in India and requires a timestamp
  no older than seven days. Each receipt includes the URL, SHA-256, source day,
  Last-Modified when available, UTC receipt time and accepted count. The digest
  supports deduplication and comparison, not publisher authentication.
- A recorded EOD session returns the existing receipt without a new download.
  A same-day master with identical bytes is a no-op. Conflicting digests or
  price revisions abstain. Archive writes and receipt insertion commit together.
  A failed request still consumes its rate-limit slot.

### Private API

- GET /v1/securities?source=archive&q=500325 searches both venue names, symbols, BSE code and ISIN. Optional filters are exchange (NSE or BSE), sector, industry, market_cap, index and liquidity. Filters combine with AND and match categories case-insensitively. Pagination uses offset and limit (1–500). Filtering by venue preserves both listings on matched securities.
- GET /v1/securities/{isin}?source=archive includes each listing's source, date, receipt time, instrument key and EOD availability. The directory timestamp is the oldest listing snapshot in the page. Use venue metadata for precise provenance.
- GET /v1/securities/{isin}/candles?source=archive&exchange=BSE&interval=1D&limit=60 returns up to 60 observed daily candles, oldest first, with optional inclusive start and end dates. HISTORICAL timestamps retain date precision. Unknown delay is null. A search with no matches returns an empty list. Missing listings, unavailable prices or invalid requested ranges return an explicit abstention.

### Daily technical analysis and directional research

Use the private bearer authentication above with
`GET /v1/securities/{isin}/analysis?exchange=NSE` or `?exchange=BSE`.
The only accepted source is `archive`. Import the matching master and a continuous
series of final UDiFF files first. No database changes beyond the archive setup
are required. This endpoint reads the latest 300 observations at most. It does
not write predictions into the synthetic ledger. Existing DEMO routes, including
`/forecast`, remain available for replay. Neither Qwen nor another language
model supplies indicators, prices or forecasts.

**Data checks.** Source verification relies on the operator obtaining authentic
official files. The importer checks exchange and security identifiers and the API
requires a matching master for the venue and ISIN. Files are not digitally
authenticated by this service. The API revalidates OHLCV, timestamps, positive
volume and chronological order. It abstains for fewer than 50 observations,
gaps over five calendar days or absolute close-to-close moves over 30%. The latter
can indicate an unadjusted corporate action. Smaller breaks and missing sessions
may go undetected. No prices are filled or adjusted. Horizons count observed
daily bars, not calendar days. Check file completeness against the exchange calendar.

**Reading a response.** Expect HISTORICAL, exchange, symbol, source, trading
date in source_timestamp, receipt and generation times, sample size and model
version. Unknown delay is null. Missing or malformed data produces an abstention.
If the last date is more than three calendar days old in India, historical
features remain visible but every current forecast abstains. Check each
`forecasts` entry independently. The overall abstained flag is true when none
qualify. A direction is either up or down relative to the last observed close.
There are no price targets, execution actions or promised returns.

**Feature definitions for eod-momentum-v1**

- Each evaluation uses the trailing 50 bars. RSI and ATR use 14-period Wilder smoothing.
  MACD uses SMA-seeded 12/26 EMAs and a 9-period signal. Flat closes yield null RSI.
  ATR percent is 100 times ATR divided by close.
- Trend compares the 10- and 50-close averages, with a sideways band of half
  an ATR. Support and resistance extend inward from 20-bar lows and highs by
  half an ATR, capped at half the observed range.
- VWAP is a 20-bar daily proxy weighted by volume using (high + low + close)/3.
  It cannot reproduce intraday trade VWAP. Volume confirmation requires at least
  1.5 times the mean volume of the preceding 20 bars.
- Patterns describe the latest bar or sequence. Doji and Marubozu use body
  fractions of at most 10% and at least 90% respectively. Pin Bar requires a
  dominant wick of at least 60%. Hammer, Inverted Hammer and Shooting Star
  also check prior direction and wick-to-body ratio. Bullish/Bearish Engulfing
  and Harami compare opposite bodies. Inside Bar requires strict range containment.
  Morning and Evening Stars require a small displaced middle body and reversal
  past the initial body's midpoint. Patterns can overlap. Strength measures
  geometry on a 0–1 scale. Pattern confidence blends 80% strength and 20%
  volume evidence capped at the confirmation threshold. Both are descriptive.

**Inference and evaluation.** Each of 1D, 5D and 20D requires a move of at
least one quarter ATR over that lookback. Three of four checks must agree with
its direction (trend, close versus VWAP, RSI above 55 or below 45, MACD versus
signal). Zero ATR, undefined RSI and ATR at or above 10% suppress candidates.
Patterns are reported separately. At each close, only already matured candidates
of the same direction and horizon contribute to confidence, calculated as
(hits + 1)/(observations + 2). At least 12 examples and a score of 0.60 are
required. This is a smoothed historical frequency, not a calibrated probability.

Walk-forward eligible counts all origins with a complete window and observed
target. Evaluated counts only issued calls with a matured target. Unchanged
closes count as misses. Accuracy is correct/evaluated or null without evaluations.
These are overlapping retrospective simulations on the current archive, without
point-in-time file arrival reconstruction. They do not establish future performance.

Run `python -m pytest tests/test_technical.py tests/test_coverage.py` from backend.
Set TEST_DATABASE_URL only to a disposable local PostgreSQL cluster to include
the restricted-role integration test. Its synthetic fixtures stay in a rolled-back
test transaction.

### Personal Research & Allocation Guide

Connect with an individual private token in the dashboard. The guide follows
the scanner filters. Complete the form once per open page, then select a
listing from the directory or open the mutual-fund tab. Clear profile removes
the form and results. No profile, income, holdings, financial goal or private
question is persisted. Reloading or reconnecting starts a new session. The
only planning audit fields are request ID, operation and data status. Keep
request body capture disabled at the proxy and in observability tools.

All six endpoints require the existing bearer authentication. Responses use
Cache-Control no-store. No personal session identifier is passed in a URL.

| Endpoint | Contract |
| --- | --- |
| GET /v1/planning/profile | Returns an empty profile, required fields and illustrative screening thresholds. |
| POST /v1/planning/assessment | Send the form as JSON. Returns hypothetical cash flow, readiness, priorities, goal gap and decline scenarios. |
| GET /v1/planning/compare/{symbol} | Specify exchange=NSE or BSE. Use ISIN, venue symbol or BSE code, plus optional horizon 1D, 5D or 20D. Unknown or ambiguous matches abstain. |
| GET /v1/mutual-funds | Returns eligible schemes from the authorised import, or explicit unavailability. |
| GET /v1/mutual-funds/{scheme_id} | One scheme in the same schemes array. |
| POST /v1/mutual-funds/compare | JSON object with scheme_ids, an array of two to four distinct IDs. All requested records must be fresh. |

Assessment requires monthly_income (take-home), monthly_expenses (excluding
debt payments), emi, savings (including investments but excluding the separate
emergency_fund), emergency_fund, financial_goal, goal_remaining,
timeline_months, monthly_investable, risk_preference (conservative, balanced
or aggressive), stock_exposure, mutual_fund_exposure, sector_exposure and
loss_budget_percent. Use rupees and percentages from 0 to 100 on this route.
Report the largest current sector exposure as a percentage of savings.
The risk endpoint itself uses fractions. The guide converts automatically.

These are application assumptions for education, not regulatory thresholds.
Surplus is monthly income less expenses and debt payments. Debt pressure
starts at 40% of income. With zero income the ratio is unavailable. The
reserve target is six months of expenses including EMI. A reserve shortfall,
nonpositive surplus, high debt, a timeline under 12 months or no available
capacity pauses the scenario. The required contribution divides the remaining
goal by months with no assumed returns. The goal shortfall compares that
contribution to positive surplus limited by the stated monthly budget.

The monthly ceiling is shared, never additive across securities. It is limited
by positive surplus, the stated budget, unallocated capital, the 5% cap,
remaining sector capacity and the amount that would exhaust the declared loss
budget in a hypothetical 10% decline. The concentration check assumes the
entire amount increases the largest sector and warns above 25%. The stock
panel further limits its educational range to the verified Kelly ceiling.
No Kelly estimate is computed for funds. The stress table remains hypothetical.

The profile screen matches conservative, balanced and aggressive preferences
to stock volatility bands up to low, medium and high respectively. The separate
fund screen uses the first two, four or six [Riskometer bands](https://investor.sebi.gov.in/riskometer.html).
The two scales measure different risks. Neither establishes future performance.
The existing security analysis below the guide contains technicals, issuer
disclosures, fundamentals and replay. The profile comparison uses the latest
window and is hidden when viewing a dated replay.

#### Optional verified mutual-fund import

No provider is enabled by default. There is no sample catalog or internet
fallback. Install the optional private schema after runtime_roles.sql as the
database owner. Keep marketprism_funds outside exposed Supabase schemas.
The API group receives only SELECT with RLS. No personal data goes into it.
Use a protected import account with permission to replace the snapshot.

```sh
python -m app.workers.funds install
python -m app.workers.funds import --file /private/schemes.json --sha256 TRUSTED_SHA256
```

Set FUND_IMPORT_AUTHORIZED=true only on the import job after verifying the
publisher, licensing and checksum through a trusted channel. The hash verifies
file integrity, not publisher identity. Set FUND_PROVIDER=verified-import on
the API after successful import. Include the schema in authorised backups.
Imports are atomic full replacements. Omitted schemes leave the catalog.
Repeated identical imports are no-ops. Future dates, snapshots over 45 days
old, duplicate IDs, bad weights and older or conflicting records are rejected.

Supply a UTF-8 JSON array up to 32 MiB using the [Scheme model](app/adapters/funds.py).
Required keys are scheme_id, scheme_name, amc, plan (direct or regular),
option (growth or IDCW), category (equity, debt or hybrid), riskometer
(low, low_to_moderate, moderate, moderately_high, high or very_high),
expense_ratio_percent, aum_inr, exit_load, minimum_sip_inr,
minimum_lump_sum_inr, return_1y_percent, return_3y_percent, return_5y_percent,
holdings, sector_exposure, source and timezone-aware source_timestamp.
Use published trailing one-year and annualised three- and five-year returns
on a consistent basis. Use null for unavailable returns and minimums. Holdings
and sector exposure are maps of reported names to percentages. Never infer
missing holdings or use private URLs or credentials in the source label.

Educational research guidance only. Not personalised investment advice.

### Risk & Guidance

Use GET `/v1/securities/{isin}/risk-guidance?exchange=NSE&horizon=1D` for the
evidence view. Horizons are 1D, 5D and 20D. Optional as_of (YYYY-MM-DD)
selects a historical replay with freshness measured at that cutoff.
The same private archive authentication and RLS policies apply. DEMO
listings display insufficient evidence and allow only hypothetical declines.

POST to the same path for calculations. Send a JSON body with exchange,
capital in INR, optional allocation in INR, horizon, fraction (quarter or
half), loss_budget (default 0.01), optional as_of and optional sector_exposure.
Rates are fractions in the API and percentages on screen. Sector exposure
means existing exposure to this same sector as a share of total capital,
excluding the new hypothetical amount. Combined exposure above 25% triggers
an illustrative warning. Unknown exposure produces no assessment. The server
does not persist financial inputs or include them in request audit metadata.

The calculation uses only matured, non-flat observations from the selected
exchange, forecast horizon and direction. A win means the observed close rose
relative to the origin close, including for downward forecast groups.
Both gains and losses and at least 30 observations are required. Overlapping
windows can be correlated. The model score gates evidence quality and never
supplies the historical win rate. The server computes p, mean gain W and
mean absolute loss L. It rejects client overrides.

The illustrative allocation ranges from zero to the smaller of 5%, the
selected loss budget divided by estimated downside, and nonnegative
fractional Kelly (one quarter or one half of p/L − (1−p)/W). The reference
is two 14-period ATRs below the observed close. A distance below 4% is low,
4% to below 8% medium and 8% or more high. These are illustrative volatility
bands. Reward per unit of risk divides W by the downside fraction. The maximum
acceptable loss is a scenario budget. Actual losses may exceed it. The impact
table uses the amount entered even if it exceeds the educational range.
No execution, portfolio changes or delivery occur.

Educational risk guidance only. Not personalised investment advice.

### Private scanner and disclosures

After the coverage setup, run `python -m app.workers.research install` once as migration owner on the intended PostgreSQL database. This installs the optional [research schema](app/db/research.sql) alongside the archive without changing the DEMO registry. The API role can read the two new RLS tables. The worker role can read listings and observations and append summaries and filings. Do not expose this schema via PostgREST. Keep credentials in the protected environment and use separate runtime and owner sessions. Include the private schema in authorized backups.

From backend run these jobs with the restricted worker account.

```sh
python -m app.workers.research monitor /data/disclosures.jsonl
python -m app.workers.research scan
```

The [optional UTC crontab](research.cron.example) polls local disclosure files every 30 minutes and runs the EOD analysis and scan twice a day after authorized UDiFF imports. Adapt the directories and use a protected environment loader before installing a schedule. No n8n activation is needed. A transaction lock prevents concurrent scans. The model, ISIN, venue, session and newest receipt in the 300-bar window identify a summary. An updated window hides the old result until the next scan. Run near the database to minimize per-listing latency. Large universes require deployment-specific load testing.

**Input contract.** Supply one JSON object per line from operator-verified NSE or BSE issuer filings. No automatic publisher access, entitlement validation or third-party headlines are implied. Include uppercase isin, exchange, the exchange reference identifier as reference, an ISO published timestamp with timezone, and kind. Never include credentials or signed links.

| kind | Additional fields |
| --- | --- |
| news or action | headline and optional effective date (YYYY-MM-DD) |
| fundamentals | period_end date, period (quarter or year), basis (standalone or consolidated), positive revenue_inr, signed net_income_inr and optional eps_inr as numeric rupees |

Normalize amounts to INR before import. Missing EPS stays null. The summary derives net margin from reported net income divided by revenue. Do not mix accounting periods or bases. Identical references within an ISIN, venue and kind are idempotent. Conflicting filings roll back the entire import. Use distinct official amendment references. No full articles are required.

**Authenticated read API** (paths relative to /v1)

- GET /desk/filters lists observed categories, optionally for one exchange. GET /desk/scanner accepts q, exchange, sector, industry, market_cap, liquidity, offset and limit. Search matches either listing when no exchange is selected. Only recent summaries with a qualified horizon can rank. Choose the most recent qualifying venue per ISIN, then highest confidence, then NSE on ties. Rank companies by their strongest qualified horizon. Uncertainty is one minus the smoothed score, not an error bound. Empty results abstain. Use /securities?source=archive for the full directory including companies without enough observations.
- GET /securities/{isin}?source=archive returns venue details. GET /securities/{isin}/analysis?exchange=NSE combines candle patterns, indicators, zones and confidence. GET /desk/{isin}/backtest?exchange=BSE&as_of=YYYY-MM-DD truncates the daily observations before computing any features. It returns each matured call and outcome under forecasts by horizon. The chosen date acts as the simulation clock. This is an observed-close replay conditional on today's listing universe. Later imports of earlier sessions can revise a historical simulation. No price paths are invented.
- GET /desk/{isin}/disclosures?exchange=NSE&kind=action returns the latest 50 matching items. Optional since is an exclusive publication timestamp with timezone. Stale batches remain historical and abstain after seven days for news/actions or 150 days for accounts. No findings do not imply no announcements. The existing POST /chat/research also supports NSE corporate actions through the configured NSE MCP tools and local Ollama selector. The chat does not query BSE.
- GET /desk/{isin}/alert?exchange=NSE&level=100 checks the last two verified closes for a threshold crossing. The event key identifies repeated checks for the same session and level. Missing, stale or discontinuous inputs abstain. Nothing is subscribed, sent or executed. This route never invokes n8n.

### Optional Upstox Analytics

Use only a protected server-side UPSTOX_ANALYTICS_TOKEN with read permissions. No OAuth, accounts, orders or portfolio calls are implemented. Leave MARKET_DATA_PROVIDER in demo mode. Instrument file downloads are explicit, use the public asset host without authorization headers, and do not supply the official directory. Import the exchange master first. For each venue run one of:

```sh
python -m app.workers.coverage instruments --exchange NSE --as-of DATE /data/NSE.json.gz
python -m app.workers.coverage download-instruments --exchange BSE --as-of DATE
```

Use the [Upstox instrument files](https://upstox.com/developer/api-documentation/instruments/). Only matching equity keys are attached. BSE code mismatches disable the key. GET /v1/securities/{isin}/quote?exchange=NSE requires an Analytics token and matching key. Quotes are conservatively labelled DELAYED with observed age, and abstain after 300 seconds. GET /v1/securities/{isin}/candles?source=upstox&exchange=BSE&interval=1D&start=YYYY-MM-DD&end=YYYY-MM-DD&limit=60 uses completed daily ranges up to 365 days apart. No provider access is implied by installation. Review the [Analytics Token permissions](https://upstox.com/developer/api-documentation/analytics-token/) before deployment.

## Private daily forecast

`POST /v1/forecast` requires the existing private Bearer authentication and
rate limit. Supply JSON with exactly one of `symbol` or `isin`, a horizon
(`1D`, `5D`, `20D` or `60D`), and optionally `exchange` (`NSE` by default or `BSE`).

```json
{"symbol":"INFY","exchange":"NSE","horizon":"5D"}
```

This example describes a request only. The API resolves the exchange listing
and reads the latest release decision and its immutable worker prediction in
one read-only query. The worker computes features through the origin session.
The API never unpickles artifacts, fits models, requests prices or initiates
a transaction on a user's behalf. A rollback to an empty release hides all
earlier forecasts. The API rechecks v3 eligibility and the latest EOD session,
receipt time, source, expiry and internal consistency.

Successful responses include `probability_up`, `probability_down`, `confidence`,
`expected_return`, `interval90` and `downside_risk` as fractions. Only
`expected_return_pct` uses percentage units. The interval is nominal.
`source_timestamp` is the session date. `received_timestamp` and `generated_at`
are archive receipt and registry creation times. `model_version`, `model_name`,
`source` and `data_status` identify the evidence. Existing EOD reports default
to HISTORICAL. DEMO, DELAYED and RESEARCH_ONLY labels are retained. An unverified
LIVE claim is preserved only as `reported_data_status` on an abstention.

Check `abstained` first. Missing promotion, rollback, a newer session, age over
three calendar days, failed checks or a missing archive produce HTTP 200 with
`evidence=INSUFFICIENT_EVIDENCE`, a `reason` and no forecast numbers.
Invalid credentials return 401 and invalid request bodies return 422.
Responses are non-cacheable. The existing securities replay endpoint is separate.

### Dashboard and notification API checks

The signed-in stock panel requests `POST /v1/forecast` for the chosen listing and horizon.
It withholds mismatched, stale or incomplete estimates. A missing promotion displays
the supplied abstention reason. Public DEMO uses the original forecast card endpoint.
Historical replay never requests a current prediction. No frontend key is required.
See the [mock notification checks](../DEPLOYMENT.md#mock-notification-checklist) for
authenticated consent, revocation, preview limits and workflow validation.
