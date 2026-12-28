# Optional Adaption explanations

The backend uses the official [Responses API](https://docs.adaptionlabs.ai/api/resources/responses) through the existing provider in `app/adapters/explanations.py`. It posts to `https://api.prod.adaptionlabs.ai/api/v1/responses` with server-side bearer authentication and store disabled. A credential being present does not authorize a billable request.

| Backend setting | Behavior |
|---|---|
| ADAPTION_ENABLED | Defaults to false. Set true only with provider-use approval. |
| ADAPTION_API_KEY | Protected backend secret. Do not put this in client configuration or a committed file. |
| ADAPTION_MODEL | Approved Responses model identifier. No implicit remote model. |
| ADAPTION_TIMEOUT_SECONDS | Defaults to 20. Must be finite and greater than zero, at most 60. |
| ADAPTION_REASONING_MODEL | Optional approved alternate for comparisons, financial filings and forecast explanations. |
| ADAPTION_BUDGET_DB | Absolute path on private persistent storage outside the repository. Use one shared ledger on one server. |
| ADAPTION_REQUEST_UNITS, ADAPTION_DAILY_UNITS, ADAPTION_TOTAL_UNITS | Required positive integer ceilings in the same operator-defined units. Request ≤ day ≤ lifetime. |
| EXPLANATION_LOCAL_ENABLED | Defaults to true. Allows local Ollama qwen3:4b at localhost port 11434. |
| PRIVATE_USERS | Required for authenticated optional explanations. See [setup](../DEPLOYMENT.md). |

The dashboard opt-in adds `?explain=true`. Optional wording is independent of RESEARCH_CHAT_MODE, which controls the existing NSE tool flow. Desk responses begin with deterministic evidence. Verified categorical context and paired reviewed templates are sufficient to select plain or context. Never send user questions, financial profiles, headlines, tokens, raw market records or numerical predictions as model inputs. Remote prose, tool requests, mismatched models and incomplete replies are rejected. Numbers, citations, language, dates and abstentions come from the server.

The selector permits 4,096 UTF-8 prompt bytes, 256 generated tokens and a 64 KiB response. The process caches at most 128 approved selections for five minutes. Only connection timeouts get one additional attempt inside the same deadline. No retry follows a read timeout. Redacted telemetry records provider, success, latency and data status. A failed selection falls back to local Ollama if enabled. If optional wording is unavailable, desk chat retains its deterministic answer. The desk limits optional wording to eight seconds. It skips replay, blocked questions, abstentions, DEMO and private receipt checks.

**PASS** with intercepted responses and offline fallback tests. **BLOCKED** for a live check without explicit provider approval. No billable request was made.

## Credit control

On Render, select `postgres` as the budget database. The hosted profile accepts only `qwen4-35b-a3b` and pre-reserves one credit for each uncached request, capped at ten per UTC day and 100 lifetime. A transaction lock serializes reservations. Unique bounded slots and append-only grants enforce both ceilings across replicas. The hosted path does not retry or substitute local wording. It returns an UNAVAILABLE explanation when selection fails. Verified backend values remain independent. Only authenticated, requested, dated stock, forecast, news, comparison and risk explanations qualify. DEMO, hypothetical, stale and abstained evidence cannot trigger a hosted request.

### Local SQLite profile

Before remote use, verify the current tariff and reserve a conservative maximum per attempt across both models and all allowed tokens. Each HTTP attempt commits its reservation in SQLite before sending. Failed attempts stay counted. Inspect daily UTC totals with `SELECT day, attempts, units FROM reservations ORDER BY day`. The ledger records reservations, not provider invoices. Missing settings, exhausted limits or ledger errors prevent the HTTP attempt. Avoid ephemeral or independently replicated ledgers. The categorical selector can receive the detail setting and flags for mixed tone or an interval crossing zero. No [Adaptive Data](https://docs.adaptionlabs.ai/adaptive-data/overview/) or [AutoScientist](https://docs.adaptionlabs.ai/autoscientist/overview) jobs were launched. These require separate rights, evaluation and spending approval.
