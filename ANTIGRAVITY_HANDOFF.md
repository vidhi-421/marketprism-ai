# MarketPrism integration handoff for Antigravity

Base revision `16d38ee9d0ec630a34812c40f647c28ce2735377`. Start from current
`origin/main` and preserve subsequent changes. This review left provider code,
production hosting, database targets and outbound delivery unchanged.

## Integration boundary

1. Review [the provider checklist](UPSTOX_INTEGRATION_CHECKLIST.md) and
   `backend/app/adapters/provider.py`, `backend/app/adapters/exchanges.py`,
   `backend/app/adapters/upstox.py` and `backend/app/adapters/upstox_backfill.py`.
   Keep any later integration isolated to authorized read-only market data.
   Keep tokens server-side, exclude request headers and bodies from logs,
   and use recorded or synthetic test fixtures until entitlement is established.
2. Resolve the canonical ISIN and retain exchange, symbol and instrument key.
   Reject ambiguous mappings. Validate OHLCV, exchange sessions, corporate
   actions, publication cutoff, source and receipt times before storage.
   Retry only safe transient requests within provider limits. Repeated imports
   must not duplicate bars or advance a stale observation.
3. Preserve the existing authenticated `POST /v1/forecast` contract. Supply
   one identifier (symbol or ISIN), exchange and 1D, 5D, 20D or 60D. The
   daily endpoint reads a promoted snapshot. A new quote cannot authorize
   a model, change its origin or relabel an EOD forecast LIVE. Display
   `INSUFFICIENT_EVIDENCE` and the returned reason when abstained.
4. Serve the built dashboard and API under one origin or the documented
   local ports. Static assets must be reachable before private sign-in.
   Preserve bearer authentication on private routes and no-store responses.
   Exercise sign-in, archive selection, candles, horizon changes, planning,
   stale replay and logout. Never add order or portfolio execution.

## Independent approvals and acceptance

- **Staging** — Follow [hosted verification](HOSTED_VERIFICATION.md).
  Use a dedicated nonproduction project, restricted role and two test
  identities. Run `python -m app.workers.verify_staging` from backend.
  The read-only verifier checks the catalog. Separately verify API isolation,
  session pooling, recovery time and data loss on an authorized restore copy.
- **Research** — [Kaggle evidence](KAGGLE_INTEGRATION_REPORT.md) records public
  metadata only. Follow [dataset approval](DATASET_ACQUISITION_CHECKLIST.md)
  and [daily workflow](backend/ADVANCED.md#daily-v3-operator-sequence).
  Record rights, immutable digests, calendar and point-in-time evidence
  before enabling both flags. Keep Kaggle results research-only. Retain
  separate approval for registry promotion and rollback.
- **Messaging** — [Sandbox instructions](backend/WHATSAPP.md). Kapso reports
  a sandbox number, while the Meta-compatible endpoint reports LIVE. Keep
  the fail-closed sender check. Confirm the discrepancy with Kapso. The
  previous tunnel is closed and the v2 subscription inactive. Update that
  subscription only after approval of a fresh HTTPS URL. Require an isolated
  profile, verified phone, category consent, daily capacity and separate
  send approval. Reconcile by event ID before retrying an ambiguous receipt.
  Disable the subscription and close the tunnel after testing.
- **Release** — Run backend tests with an isolated TEST_DATABASE_URL,
  workflow validators, frontend unit/build/browser checks, migration and
  secret checks. Require green GitHub Actions on the exact revision.
  Review [readiness](READINESS.md) for what was measured. CI does not
  deploy, authorize real data or enable messaging.
