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
