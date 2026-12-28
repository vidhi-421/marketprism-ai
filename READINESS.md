# MarketPrism verification matrix

## Checkpoint c9d21d7

- Backend regression: 450 passed, 11 skipped locally without disposable PostgreSQL. The [hosted CI run](https://github.com/vidhi-421/marketprism-ai/actions/runs/52316857059) still fails `test_archive`; its Docker job was skipped. Archive integration remains **PARTIAL**.
- Frontend: 25 tests passed and the production build passed locally. [Frontend CI](https://github.com/vidhi-421/marketprism-ai/actions/runs/52316857026) passed.
- Ruff, formatting and both workflow validation groups passed locally. Docker was unavailable locally.
- Hosted archive persistence and production data rights remain **BLOCKED** pending verification and authorized source data. No new training or model promotion was performed.

## Production archive checkpoint

The pending production build excludes replay by default. The browser fixture mode is supplied only by the intercepted test harness. Archive search, charts and indicators use imported records, and legacy forecast requests abstain when no verified release exists. The authenticated forecast endpoint remains the source for qualified releases.

The last hosted archive inventory contained zero listings, daily records and sessions. Its cutoff is unavailable. The private Kaggle study remains research-only and has no approved releases. Serving rights and publication vintages require independent verification before importing data for deployment. See [model evaluation](MODEL_EVALUATION.md).

Render persistence and Adaption activation remain unverified after deployment. The existing credit ledger and 1/10/100 limits are documented in [deployment](DEPLOYMENT.md). Upstox remains deferred. Automation is inactive. Prior verification scores below describe the earlier checkpoint.

**13 of 16 checks passed, two partial, one blocked.** The runtime verification after 7f556ff passed 445 backend tests locally with 11 database-dependent skips. A further targeted deployment and limit check including the new Render startup guard passed 15 tests with one database skip. Ruff, formatting and all 12 inactive workflow checks passed. The prior local rehearsal covered 25 frontend tests, the production build, three intercepted browser widths and recovery. See the commit's Actions results for the disposable PostgreSQL run.

These are 16 equally weighted engineering checks for this review. Only PASS counts toward the percentage. A blocked external dependency contributes zero even when intentionally disabled. This is a checklist score, independent of predictive accuracy or approval to launch.

| Check | Result | Evidence or decision |
|---|---|---|
| Private identity and cache protection | PASS | Duplicate credential mappings fail closed. Versioned API responses use no-store. |
| Database migrations and RLS | PASS | Disposable PostgreSQL, repeated core migration, checksum and index drift tests, optional notification grants, two-user isolation and rejection of policy, index definition, role membership and column privilege drift |
| Backup and recovery | PASS | Local four-schema DEMO dump restored to a second empty database. Both passed health and the restricted read-only catalog verifier. Counts matched for 8 migration entries, 134 bars, 1 worker run, 8 demo predictions, 0 DEMO results and one each of the synthetic registry, quant outcome, sandbox event and disclosure records across 34 tables. See [recovery](backend/DATABASE.md). |
| Analytics and forecast expiry | PASS | Missing inputs and expired forecasts abstain. Freshness applies to both model and technical paths. [POST /v1/forecast](backend/README.md#private-daily-forecast) passed local authentication, restricted-role lookup, rollback, horizon, expiry and evidence checks. |
| Historical evaluation | PASS | Purged folds, delayed feedback, finite calibration ranks, fractional tail losses, tied selective risk and fail-closed stage tests. See the [research matrix](docs/research/RESEARCH_IMPLEMENTATION_MATRIX.md) for scientific limits. |
| Kaggle safety | PASS | Private cloud aggregate inspection plus synthetic benchmark validation, sector and corporate disclosure cutoffs, ordered calendar and digest checks, mismatched report rejection and separate checkpoint display |
| Risk, planning and funds | PASS | Deterministic calculation and abstention tests |
| Provider privacy | PASS | Mocked explanation tests, optional external provider disabled by default |
| Dashboard | PASS | Unit tests, production build and intercepted Edge checks passed, including replay isolation, the private forecast request, confidence display and stale abstention. |
| Workflow definitions | PASS | All 12 imported locally and inactive. Both health endpoints returned 200. Zero delivery and no external requests. |
| Notification safety | PASS | Mock caps, opt-out, category and watchlist scope, bounded transient retries, invalid receipt rejection, redacted preview logs and audited dry-run hooks |
| Code quality | PASS | Backend Ruff, changed Python module types, frontend JavaScript types and staged secret scan |
| Requested browser states with intercepted data | PASS | Loading, empty, error recovery, DEMO, stale, pending and research evidence, abstention reasons, model version and timestamps. All four horizons at 375, 768 and 1440 pixels. Hosted acceptance remains separate. |
| Real benchmark | PARTIAL | [Paired study](MODEL_EVALUATION.md) verified 22 pairs and 44 artifact digests, separate from 16 earlier fits. Zero eligible releases. Historical vintages and serving rights remain unverified. |
| Live provider and WhatsApp | BLOCKED | [Kapso](backend/WHATSAPP.md) mock, intercepted requests, signed receipts and isolated consent tests passed locally. No external send, activation or hosted webhook test. |
| Hosted rollout and recovery | PARTIAL | Vercel proxy and Render CORS verified in DEMO. Local FastAPI with the new restricted Supabase login passed health, readiness on retry, migration, registry, authenticated watchlist and notification preference reads. Anonymous watchlist returned 401. All four INFY horizons abstained. Hosted Render secret entry, authenticated checks after cutover and a separate staging recovery drill remain pending. |

The hosted credit ledger is installed and empty. There was no external inference, payment or message. The local mock process exercises the existing historical payloads, preferences, retry logic and deduplication ledger. Real delivery stays disabled.

## Analyzer delta from 7126294

- **PASS** for ten focused API and calculation tests, local PostgreSQL session joins and intercepted browser checks at 375, 768 and 1440 px. The existing watchlist, screener, sector charts, price alerts and fundamentals views remain in place.
- Private GET `/v1/desk/{isin}/pulse?exchange=NSE` compares the two latest observed venue dates. These can differ from official consecutive sessions. It excludes missing pairs, symbol mismatches, invalid bars, zero volume and absolute moves over 30%. Results are withheld after three calendar days or a gap over five days. Breadth and top five movers cover eligible archived listings only. Dates and exclusions are visible.
- Stock moves show close and volume changes alongside disclosures published and received that session. Headlines do not establish causality. The calendar uses the latest 100 qualifying filings from 90 days plus announced future actions. Earnings use filing dates only. News and adjustable volume alerts run on demand in the tab without delivery.
- The comparison table accepts two to five listings from the results page. Its chart retains the first pair. Check each listing's observation date and window length. Manual amounts stay in browser memory and clear on results refresh. Company HHI sums squared ISIN weights. The sector flag means a known sector exceeds half of entered value. Unknown sectors are reported separately.
- **BLOCKED** for real derivatives observations. Private GET `/v1/desk/{isin}/options?exchange=NSE` requires OPTION_CHAIN_AUTHORIZED=true, OPTION_CHAIN_PATH outside Git and independently reviewed lowercase OPTION_CHAIN_SHA256. The maximum file size is 1 MiB. Supply a JSON object with isin, exchange, source, expiry (ISO date), offset-aware observed and received timestamps and contracts. Supply one CE and PE per strike with strike, side, integer oi and optional provider iv, delta, gamma, theta, vega and rho in provider units. Only matched strikes for one unexpired expiry are supported. At more than 15 minutes the snapshot is withheld. PCR divides supplied put OI by call OI and is unavailable at zero call OI. Missing volatility and Greeks remain blank.

## Dependency matrix and manual blockers

This is a breakdown of the existing gates, not additional percentage points.

| Dependency | Status | Evidence or remaining action |
|---|---|---|
| [Chat](backend/CHATBOT.md) and frontend | PASS | Four forecast horizons, explicit symbol and venue, English and Hinglish, follow-ups, unavailable and stale evidence, retry and responsive state checks at 375, 768 and 1440 px. Controlled grammar. No arbitrary model prose. |
| Historical instruments, closes, candles and index snapshots | PASS | Private read paths and timestamp checks on fixtures. A single index close is insufficient for trend. |
| Risk and ML software | PASS | Synthetic purged comparisons, calibration, conformal diagnostics, fractional loss tail and abstention tests. No production inference claim. |
| Kaggle research training | PARTIAL | Both flags verified. Only the private retrospective study is complete. Require independent upstream and availability evidence, listing and action histories, raw traded volume, applicable rights and passing reliability tests before serving forecasts. |
| Option-chain snapshot | BLOCKED | Provide an authorized paired snapshot, source units and independent digest. No broker request is made. |
| Licensed market and index inputs | BLOCKED | Supply authorized source files and rights for the intended audience. See [data requirements](DATA_SOURCES.md). |
| Explanation and news adapters | PASS | Intercepted calls, cutoff checks, no sentiment-driven forecast. [Adaption](backend/ADAPTION.md) is optional. |
| External Adaption and NewsAPI probes | BLOCKED | Explicit usage approval and applicable service entitlements required. Neither was invoked live. |
| PostgreSQL and recovery | PASS | Local restricted-role replay, receipt ownership, migrations and 34-table restore verification. |
| Hosted verification | BLOCKED | Provide a separate approved staging target and restricted credentials in the [staging runbook](HOSTED_VERIFICATION.md). |
| Kapso and n8n safeguards | PASS | Signed receipt matching, cross-user rejection and deduplication tested with fixtures. Local n8n ready with 12 matched definitions and zero active. |
| Sandbox delivery | BLOCKED | Resolve the conflicting LIVE phone status with Kapso, approve a reachable HTTPS callback, verify recipient ownership and opt-in, then separately approve one sandbox message. No message sent. |
| Live preflight | BLOCKED | [Antigravity](ANTIGRAVITY_MINIMAL_HANDOFF.md) needs approved account access and a read-only token. Offline provider tests now included. No live request. |
| Production rollout | BLOCKED | Separate authorization and hosted acceptance required. |
| Trading and automated execution | NOT APPLICABLE | Research only. |

## Previous checks from e1db6f6

- **PASS** for private cloud inspection, synthetic four-horizon benchmark, grouped embargo and inner tuning tests. [Inspection limits](KAGGLE_INTEGRATION_REPORT.md) prevent release. No real metrics or intraday predictions.
- **PASS** for the private index snapshot and opt-in news context UI using fixtures. Adaption tests cover the 4,096-byte prompt limit, 256 output tokens, five-minute cache of approved identifiers (128 entries) and one connect-timeout retry within the total deadline. No paid or live explanation request.
- **PASS** for restricted local PostgreSQL restore comparison across 34 tables and [workflow safety](backend/WHATSAPP.md).
- **NOT TESTED** for the deferred provider. The nine excluded cases are test_private, test_archive, test_read_only (NSE and BSE), both test_upstox_backfill cases, test_partial_horizon_publication_and_22_step_orchestrator, test_missing_or_failed_stage_halts_without_logging_inputs and test_analysis_never_uses_demo_or_upstox. They exercise that adapter or its orchestration. See [future verification](ANTIGRAVITY_MINIMAL_HANDOFF.md).
- **BLOCKED** for separate staging, recipient consent, sandbox identity verification and licensed historical evaluation. Keep production inactive.

## Internal checks from 3719ed5

- **PASS** — A new 1,600-row synthetic fixture fits all four horizons and
  exercises three purged folds per horizon, calibrated models, both naive
  baselines, the ensemble, coverage, error, calibration and abstention checks.
  The existing checklist counts implementation and real evaluation separately.
- **PASS** — A local DEMO restore matched all 34 table counts and ordered
  row digests across four schemas. Restricted catalog checks passed on both
  copies. A separate restored-database browser rehearsal completed candles,
  analysis, quantitative analytics, forecast and planning after sign-in with
  no HTTP errors. All four horizons correctly withheld absent a release.
  Intercepted state tests covered 375, 768 and 1440 pixels.
- **PASS** — The final local run reported 379 passed and nine deselected,
  plus a Starlette TestClient deprecation warning. NewsAPI requests were
  intercepted. Signed receipts for another verified profile or an unknown
  phone could not mark the original message delivered. No real messages ran.
- **BLOCKED** — Both real-training flags are absent. Listing metadata matched,
  but file quality, usage permission and official sessions need independent
  approval. No hosted staging target was approved. No hosted SQL ran.
  See [the staging runbook](HOSTED_VERIFICATION.md) and [research results](KAGGLE_INTEGRATION_REPORT.md).

## News and real-data review from main 8309123

**PASS on fixtures** — Authenticated `GET /v1/desk/{isin}/news` requires
`exchange=NSE` or `exchange=BSE`. With an explicit timezone-aware
`forecast_as_of`, the endpoint queries only the local disclosure archive and
requires the listing, publication and receipt to be available by the cutoff.
Future cutoffs fail. Missing eligible evidence returns an abstention.

Without a cutoff, a verified listing can also supply the company name to
[NewsAPI Everything](https://newsapi.org/docs/endpoints/everything) in
development only. This requires explicit `NEWS_API_ENABLED=true` and a
server-side `NEWS_API_KEY`. Confirm account terms and quota first. The key
was detected in Windows user settings. Live access and entitlement were
**NOT TESTED**. No key, user query or private profile is returned to clients.

- The seven-day cutoff applies before normalized headline deduplication.
  The existing lexicon score is explanatory only. External publishers carry
  unverified source weight. They cannot influence probabilities or promotion.
- The provider shares a five-minute in-memory cache and rolling limits of five
  requests per minute and 80 per day per process. One transient retry counts
  against both budgets. HTTP 429 starts a cooldown. Restarts clear counters.
  Keep a single development process. No distributed quota enforcement is claimed.
- **BLOCKED** — Both training approvals remain absent. The [Kaggle review](KAGGLE_INTEGRATION_REPORT.md)
  distinguishes metadata checks from dataset-level verification. No historical
  performance or incremental news benefit was measured.

## Previous local integration review

See [Antigravity handoff](ANTIGRAVITY_HANDOFF.md). The score retains the
original 16 checks. No credit was added for partial external verification.

- **PASS** — A fresh disposable PostgreSQL cluster applied the core migrations
  twice, installed the extensions, ran a DEMO cycle and restored all four
  schemas into a separate empty database. All 34 table counts matched,
  including 134 replay bars. Both copies passed the restricted read-only
  catalog verifier. The final local pg_restore invocation took 2.23 seconds.
  This is a small fixture rehearsal, with no hosted recovery guarantee.
  The seeded ledger exercise in the matrix above is a separate earlier run.
- **PASS** — Edge loaded the production build against FastAPI on loopback
  with no mocked API responses. The test used an ephemeral private identity
  and synthetic exchange-shaped data in the restored copy. Candles, analysis,
  quantitative analytics, all four forecast horizons and a hypothetical
  readiness assessment succeeded after sign-in. No post-login HTTP errors
  occurred. The no-promotion path returned abstention on every horizon.
- **PASS** — The final run of 20 sequential authenticated no-promotion
  requests across four horizons measured 95.9 ms median and 108.9 ms
  nearest-rank p95. These are local latency observations only. Concurrent
  load, hosted performance and successful model inference remain unmeasured.
- **PASS** — Registry review rejects malformed fold boundaries, boolean
  scores, inconsistent sample sizes and invalid forecast intervals. The
  API and promotion checks share forecast consistency validation.
- **PARTIAL** — Public Kaggle versions and declared license labels matched
  the new preflight. Source rights, file hashes and real sample quality
  remain unverified. Both approvals are absent. No measured real accuracy,
  calibration, coverage or abstention rate exists.
- **BLOCKED** — The Kapso platform confirms sandbox identity and a matching
  inactive v2 registration. The Meta sender check still reports LIVE.
  No private recipient was configured or message sent. The hosted verifier
  returned HOSTED_VERIFICATION_BLOCKED before opening any remote connection.

For the exact commit's Docker, migration and CI outcomes see [GitHub Actions](https://github.com/vidhi-421/marketprism-ai/actions). See [deployment](DEPLOYMENT.md), [security](SECURITY.md), [model evaluation](backend/ADVANCED.md) and [research approvals](DATASET_ACQUISITION_CHECKLIST.md) for release steps.

## Registry and recovery

`daily-purged-v3` separates the new validation rules from earlier releases.
Previous reports remain in PostgreSQL. Existing v2 approvals do not authorize v3.
Training, scheduled cycles and manual promotion require both training approvals.
For an isolated staging restore, follow [HOSTED_VERIFICATION](HOSTED_VERIFICATION.md),
compare per-version registry, outcome and release counts and latest dates with
the source snapshot, verify artifact digests and run the restricted read-only
catalog check before any restart. The optional ledger check covers keys,
outcome/release links and role privileges. Keep scheduling disabled throughout.
