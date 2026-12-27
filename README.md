# MarketPrism AI

Read-only FastAPI equity research and a lightweight dashboard. The default directory and replay are **DEMO**. Private exchange-file analysis is **HISTORICAL**. The optional NSE research chat labels delayed observations separately. No messaging transport is required.

## Ask MarketPrism

Open Research Chat to ask about a selected listing, switch NSE/BSE, inspect a historical close or compare forecast releases. Use the [API contract and bilingual examples](backend/CHATBOT.md), [optional Adaption settings](backend/ADAPTION.md) and [readiness matrix](READINESS.md). The archive mode uses application evidence only. No model key is needed for the deterministic answers.

## Local validation and setup

- Use [the API guide](backend/README.md#private-daily-forecast) to configure private access. The signed-in quantitative panel requests the selected exchange, ISIN and horizon from `POST /v1/forecast`. The public dashboard uses DEMO replay. Historical replay excludes current model calls.
- Run `npm --prefix frontend test` and `npm --prefix frontend run build`. With Playwright and a supported browser installed, `python frontend/smoke.py` tests intercepted responses without a hosted site.
- For local database and recovery steps see [deployment](DEPLOYMENT.md#daily-backup-schedule). Use a disposable PostgreSQL test database. Keep [staging verification](HOSTED_VERIFICATION.md) separate and read-only.
- Use the [notification preview checklist](DEPLOYMENT.md#mock-notification-checklist) without provider credentials. No external delivery or paid service is required.
- Check the [benchmark report](KAGGLE_INTEGRATION_REPORT.md) and [release matrix](READINESS.md) before interpreting model results. Only approved datasets may be trained.

## Historical models and fund analytics

See the [advanced audit and runbook](backend/ADVANCED.md) for the optional PostgreSQL schema, authorized exchange-session and NAV imports, training, evaluation and deployment checklist. No Upstox token or AI credits are needed. The ordinary backend works without the ML packages. To reproduce the full tests, install both `backend/requirements.txt` and `backend/ml-requirements.txt` in a Python 3.12 environment and run `pytest -q` from `backend`. PostgreSQL tests require a disposable loopback `TEST_DATABASE_URL`, never the hosted project.

The private stock page shows the historical model comparison separately from the existing technical forecasts. The planning form accepts other near-term liabilities and shows severe downside scenarios. Verified growth fund cards support hypothetical monthly contributions and a goal comparison. Missing data produces an explicit evidence gap. No model is trained by opening a page.

## Optional explanation notes

In **Connect**, enable research explanations for the current authenticated session. API clients can add `explain=true` to stock analysis, risk guidance, planning assessment, mutual-fund and NSE chat requests. Without opt-in the existing responses are unchanged. DEMO never contacts explanation providers. A note's abstention applies only to the extra text. The original evidence, timestamps, warnings, abstention and calculations remain authoritative.

The default explanation provider is local Ollama (`qwen3:4b` on localhost port 11434, 12-second deadline). It must run in the backend's network namespace. Set `EXPLANATION_LOCAL_ENABLED=false` to disable local attempts. This setting is independent of NSE tool selection.

To opt into [Adaption Responses](https://docs.adaptionlabs.ai/api/resources/responses/methods/create), inject `ADAPTION_API_KEY` through the backend secret manager, set `ADAPTION_MODEL` to a permitted hosted model (e.g. `gemma-4-26b-a4b-it`) and set `ADAPTION_ENABLED=true`. The default is false. The deadline is `ADAPTION_TIMEOUT_SECONDS=20` (positive, at most 60). Do not enable until the operator approves remote processing and inference costs. Never paste credentials into the dashboard or commit them. Keep request and authorization header logging disabled.

Adaption gets a choice of reviewed bilingual phrases, topic, status, abstention flag and, for supported risk results, a categorical risk level. No question, profile, amounts, identifiers, source text or database rows enter the explanation prompt. Storage is disabled in the API request. Only an approved phrase identifier is accepted. Missing configuration, incomplete responses, timeout or invalid output fall back to local Ollama when enabled, then a fixed bilingual abstention. The backend renders all figures and provenance separately. Neither provider has tools or execution permissions in this flow.

## Research dashboard

With Node 22 or later run `npm --prefix frontend test` and `npm --prefix frontend run build`. Serve only the generated static assets with `python -m http.server 3000 --bind 127.0.0.1 --directory frontend/dist` and open http://127.0.0.1:3000 with the API on 127.0.0.1 port 8000. The optional browser test uses `uv run --no-project --with playwright python frontend/smoke.py` with Edge installed and intercepted fixture requests.

For deployment serve the assets over HTTPS on the same origin as /v1. Keep the dashboard private. Use an individual MarketPrism bearer token in Connect, never a database or provider credential. The page keeps it in memory until reload. Production requires authentication even for DEMO. Configure the [archive and research workers](backend/README.md#private-scanner-and-disclosures) before opening Top setups. No subscriptions, schedules, external feeds or deliveries are enabled by building the website.

### Attribution

The screening, event monitoring, risk checks, historical replay, threshold alerts and filing summaries take conceptual inspiration from [day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill), copyright (c) 2026 Jake Schincariol, [MIT License](https://github.com/Jakeschincariol/day-trader-skill/blob/main/LICENSE). MarketPrism implements these concepts independently using Indian exchange observations. No upstream source code, US provider clients or execution components are included.

Use Python 3.12. From the repository root run `docker compose up --build backend` or follow [local setup](backend/README.md). Check [readiness](http://127.0.0.1:8000/ready) and [daily indicators](http://127.0.0.1:8000/v1/securities/INDEMO000001/indicators).

See [deployment](DEPLOYMENT.md) for database setup and [security](SECURITY.md) before granting access.

## Scheduled DEMO replay

The optional worker runs once a minute against local PostgreSQL. It validates 134 synthetic bars across two listings, calculates daily indicators, checks eight forecast candidates and evaluates only exact completed horizons. The clock is fixed. Replays never manufacture a new price or outcome. The default API alone uses memory and does not start a schedule.

Follow [local database setup](DEPLOYMENT.md) first, then run `docker compose --profile db --profile automation up -d --build worker`. Inspect /v1/monitor/database and /v1/monitor/automation. Stop with `docker compose stop worker`. For a single pass run `python -m app.workers.schedule --once` from backend with the local database environment set.

[Six inactive n8n previews](backend/n8n) produce DEMO event metadata only. Run `node tests/workflows.mjs` from backend to exercise the preview code. No market or messaging integration is active. An empty provider selection or DEMO uses local fixtures. Any other selection requests live operation and fails closed until a licensed implementation passes review.

## Database and workflow verification
See [deployment and restore checks](DEPLOYMENT.md) and [secret handling](SECURITY.md). From backend run `pytest -q` with TEST_DATABASE_URL set only to an empty disposable local PostgreSQL database on an isolated cluster with role creation privileges. The integration test creates two NOLOGIN groups and deliberately tests schema drift. Discard that cluster after testing. Run `node tests/workflows.mjs` for all six inactive preview exports.

For DEMO checks inspect /health, /ready, /v1/monitor/database, /v1/monitor/automation and /v1/reliability/status. A connected database alone does not imply that market data is available. Live requests remain blocked pending a licensed adapter and verified permissions.

## Hosted database verification
The dedicated Supabase database passed client TLS and migration checks. Two one-shot DEMO runs retained 134 unique candles, two indicator rows and eight predictions. No outcomes were due. All five health and monitoring routes returned HTTP 200 through the local FastAPI test client backed by Supabase. No public deployment or recurring hosted schedule was started. The automation monitor reports stale more than three minutes after a one-shot run. See [deployment](DEPLOYMENT.md) for the replay procedure.

## Private historical benchmark

The [Kaggle operator guide](kaggle/README.md) covers the optional, CPU-only research job. Both approvals default off. The authenticated `GET /v1/research/kaggle` reads a private, checksum-checked checkpoint without triggering cloud work. Missing or invalid evidence returns `REAL_DATA_PENDING`. Historical results remain `RESEARCH_ONLY` and cannot replace DEMO or production forecasts.

## Verification and release scope

See the [readiness matrix](READINESS.md), [architecture and backtests](backend/ADVANCED.md) and [operator checklist](DEPLOYMENT.md). Private historical results, the synthetic DEMO ledger and the optional Kaggle benchmark have separate sources. Changing the ML horizon switches the historical evaluation series. Historical replay hides current predictions and simulations. The API never starts training or delivery from this view.

## Offline dashboard verification

Run `npm --prefix frontend test` and `npm --prefix frontend run build`. In a Python environment with Playwright 1.66.1 and installed Edge on Windows or Chrome on Linux, run `python frontend/smoke.py`. The browser loads the built site through local request interception. No hosted URL, account or data feed is needed. The [browser matrix](READINESS.md) covers four horizons at three viewport widths. Hosted sign-off remains separate.

## Approval-gated release review

Use the [readiness matrix](READINESS.md) for the latest local evidence and the [staging procedure](HOSTED_VERIFICATION.md) for the separate hosted sign-off. The staging verifier is read-only and requires an explicitly approved project. Deployment, benchmark training, live quotes and delivery each require independent authorization.

## Local database and notification checks

Use the [database inventory and recovery checklist](backend/DATABASE.md)
for migration order, optional schemas and local restore tests. The
[WhatsApp sandbox](backend/WHATSAPP.md) is an isolated, opt-in self-test.
Mock remains the default. No workflow or hosted delivery is enabled.
