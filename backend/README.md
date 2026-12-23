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

### Private API

- GET /v1/securities?source=archive&q=500325 searches both venue names, symbols, BSE code and ISIN. Optional filters are exchange (NSE or BSE), sector, industry, market_cap, index and liquidity. Filters combine with AND and match categories case-insensitively. Pagination uses offset and limit (1–500). Filtering by venue preserves both listings on matched securities.
- GET /v1/securities/{isin}?source=archive includes each listing's source, date, receipt time, instrument key and EOD availability. The directory timestamp is the oldest listing snapshot in the page. Use venue metadata for precise provenance.
- GET /v1/securities/{isin}/candles?source=archive&exchange=BSE&interval=1D&limit=60 returns up to 60 observed daily candles, oldest first, with optional inclusive start and end dates. HISTORICAL timestamps retain date precision. Unknown delay is null. A search with no matches returns an empty list. Missing listings, unavailable prices or invalid requested ranges return an explicit abstention.

### Optional Upstox Analytics

Use only a protected server-side UPSTOX_ANALYTICS_TOKEN with read permissions. No OAuth, accounts, orders or portfolio calls are implemented. Leave MARKET_DATA_PROVIDER in demo mode. Instrument file downloads are explicit, use the public asset host without authorization headers, and do not supply the official directory. Import the exchange master first. For each venue run one of:

```sh
python -m app.workers.coverage instruments --exchange NSE --as-of DATE /data/NSE.json.gz
python -m app.workers.coverage download-instruments --exchange BSE --as-of DATE
```

Use the [Upstox instrument files](https://upstox.com/developer/api-documentation/instruments/). Only matching equity keys are attached. BSE code mismatches disable the key. GET /v1/securities/{isin}/quote?exchange=NSE requires an Analytics token and matching key. Quotes are conservatively labelled DELAYED with observed age, and abstain after 300 seconds. GET /v1/securities/{isin}/candles?source=upstox&exchange=BSE&interval=1D&start=YYYY-MM-DD&end=YYYY-MM-DD&limit=60 uses completed daily ranges up to 365 days apart. No provider access is implied by installation. Review the [Analytics Token permissions](https://upstox.com/developer/api-documentation/analytics-token/) before deployment.
