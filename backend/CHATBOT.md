# Ask MarketPrism

Open Research Chat, select a stock or enter its exact exchange symbol, BSE code or ISIN, then choose NSE or BSE and a horizon. Use the language menu for English or Hinglish. The browser carries the selectors and previous intent in memory. A new listing, replay or sign-in resets the conversation. Each question reads evidence again. The service never treats a previous answer as data.

## POST /v1/chat/research

Use JSON and a private bearer token for archive data. Do not put tokens in a URL, question or browser storage. See [private authentication](../DEPLOYMENT.md). In local development without private configuration only synthetic research and public DEMO responses are available.

| Input | Contract |
|---|---|
| question | Required string, 3 to 500 characters after trimming. One subject at a time. |
| locale | english (default) or hinglish |
| symbol | Optional legacy ticker, 1 to 30 characters. Overrides context.symbol. |
| context | Optional object. Including it selects the deterministic research desk. Omitting it preserves market overview and the existing server-side NSE MCP flow. |
| context.symbol | Optional exact ticker, BSE code or ISIN up to 40 characters. A named instrument in a question overrides the selection. No fuzzy company matching. |
| context.exchange | NSE (default) or BSE |
| context.horizon | 1D, 5D (default), 20D or 60D. Explicit supported periods in a question take precedence. |
| context.previous | Nullable intent from the last desk response. Allows a simple-language follow-up. |
| context.as_of | Optional ISO date through the end of that IST day, capped at now. Future dates abstain. |
| explain | Optional query parameter. Only true opts into [reviewed additional wording](ADAPTION.md). |

Unknown JSON fields are rejected. Never supply an answer, profile, model score or history. The desk supports forecast, change, news, trend, quote, index, risk, receipt and help. A blocked or legacy research response is not a follow-up intent. Names outside the controlled grammar may require entering a symbol in the selector.

### Examples

```json
{"question":"Reliance ka 5-day outlook batao.","locale":"hinglish","context":{"exchange":"NSE","horizon":"5D"}}
```

```json
{"question":"Mujhe simple language mein explain karo.","locale":"hinglish","context":{"previous":"forecast","symbol":"RELIANCE","exchange":"NSE","horizon":"5D"}}
```

An illustrative abstention for an authenticated forecast request with no promoted model follows. Identifiers and times are examples only.

```json
{
  "request_id":"00000000-0000-4000-8000-000000000001",
  "action":"research_chat","locale":"hinglish","tool":null,
  "intent":"forecast","symbols":["RELIANCE"],"exchange":"NSE",
  "horizon":"5D","as_of":null,"model_version":"daily-purged-v3",
  "data_status":"UNAVAILABLE","abstained":true,"reason":"no_active_promotion",
  "answer":"Is period ka approved model active nahi hai.",
  "evidence":{},"confidence":null,"risks":{},"citations":[],
  "source":"MarketPrism research archive","source_timestamp":null,
  "received_timestamp":"2026-01-02T10:00:00Z","freshness_days":null,
  "delay_notice":"","disclaimer":"Research only. No guaranteed outcomes or investment advice."
}
```

### Response and errors

- Read data_status, abstained and reason before interpreting numbers. Labels include DEMO, HISTORICAL, RESEARCH_ONLY, DELAYED, NSE_DELAYED, STALE and UNAVAILABLE. A live claim on an EOD model fails verification. The desk never upgrades a label to LIVE.
- Source dates represent trading sessions. Datetimes carry offsets. received_timestamp falls back to response time if there is no receipt. Each citation carries source, source_timestamp and received_timestamp. freshness_days compares IST dates at the requested cutoff. It is nullable. model_version and bilingual explanation are optional.
- Forecast evidence has expected_return, probability_up, interval90 and uncertainty as fractions. confidence is directional confidence, never a verified win rate. risks.downside is derived from the lower interval bound. A change answer describes two release origins and the registry action. It cannot establish a causal market explanation.
- Descriptive risk uses unadjusted daily closes, historical 95% VaR, worst 5% average loss and 50-session drawdown. These can accompany an abstention from forward risk scoring. Technical sizing supports 1D, 5D and 20D only. No synthetic 60D risk score. Trend evidence includes indicators. News reports a word score on [-1,1] and headline count only. A single index close cannot establish a trend.
- Replay checks master and candle receipts, and both publication and receipt for news. Replay never calls the news provider, Adaption or NSE MCP. No current promoted model or current index snapshot is substituted into replay. Historical answers may be missing because the master is a current snapshot.
- “WhatsApp delivery status” reads only the authenticated user's latest local delivered/read confirmation linked to an accepted message. The timestamp is the ledger recording time. The signed Kapso receiver is the receipt path. No phone, message, event key, scheduling or outbound operation is available through chat.
- HTTP 200 includes normal abstentions. HTTP 401 means authentication failed, 403 blocks unsafe requests, 422 indicates schema errors, 429 requests a pause, 503 means the source is unavailable and 504 means timeout. Desk lookup has a 12-second application deadline with database and provider limits underneath. Manual retry reissues a read. Private sessions are throttled at 60 requests per minute per identity, with a shared public research bucket for unauthenticated development. Do not retry a safety refusal.
- No-store responses and metadata-only audit events. No raw question, transcript, credentials or model-authored numbers are persisted by chat.

## Archive research extensions

Use `compare RELIANCE vs TCS` for unadjusted returns across matching dated bars, `sector trend` for equal-weight archive changes with at least two classified constituents, and `financial ratios` for the latest reported net margin. Comparisons require aligned observations but cannot certify exchange calendar completeness. Context accepts detail (beginner or advanced) and peer for follow-ups. Advanced mode shows model-wide feature importance when available. Headline labels and positive/negative counts describe wording only.

For `document revenue`, use only excerpts authorized for every private desk user. Set RESEARCH_DOCUMENTS_AUTHORIZED=true, RESEARCH_DOCUMENTS_PATH and RESEARCH_DOCUMENTS_SHA256 for a reviewed UTF-8 JSON array up to 2 MB. Each item requires isin, reference, positive page, kind (annual, quarterly, earnings, disclosure or research), text, published and received with timezone. At most three matching excerpts known by the cutoff are displayed locally. No document upload or remote file search.

Authenticated current desk queries with `?preview=true` can render a notification draft from verified evidence. The digest identifies the event, not a recipient. The preview cannot read recipients, enqueue work, change consent or send messages.
