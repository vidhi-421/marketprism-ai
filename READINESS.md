# MarketPrism verification matrix

**81.25% checklist completion** (13 PASS, 0 PARTIAL, 2 BLOCKED, 1 NOT TESTED). This review passed 354 backend tests and 19 frontend tests. The [staging and hosted browser checklist](HOSTED_VERIFICATION.md) remains open.

These are 16 equally weighted engineering checks for this review. Only PASS counts toward the percentage. A blocked external dependency contributes zero even when intentionally disabled. This is a checklist score, independent of predictive accuracy or approval to launch.

| Check | Result | Evidence or decision |
|---|---|---|
| Private identity and cache protection | PASS | Duplicate credential mappings fail closed. Versioned API responses use no-store. |
| Database migrations and RLS | PASS | Disposable PostgreSQL, repeated core migration, checksum and index drift tests, optional notification grants, two-user isolation and rejection of policy, index definition, role membership and column privilege drift |
| Backup and recovery | PASS | Local four-schema DEMO dump restored to a second empty database. Both passed health and the restricted read-only catalog verifier. Counts matched for 8 migration entries, 134 bars, 1 worker run, 8 demo predictions, 0 DEMO results and one each of the synthetic registry, quant outcome, sandbox event and disclosure records across 34 tables. See [recovery](backend/DATABASE.md). |
| Analytics and forecast expiry | PASS | Missing inputs and expired forecasts abstain. Freshness applies to both model and technical paths. [POST /v1/forecast](backend/README.md#private-daily-forecast) passed local authentication, restricted-role lookup, rollback, horizon, expiry and evidence checks. |
| Historical evaluation | PASS | Purged folds, delayed feedback, finite calibration ranks, fractional tail losses, tied selective risk and fail-closed stage tests. See the [research matrix](docs/research/RESEARCH_IMPLEMENTATION_MATRIX.md) for scientific limits. |
| Kaggle safety | PASS | Fixture-only validation, sector and corporate disclosure cutoffs, ordered calendar and digest checks, mismatched report rejection and separate checkpoint display |
| Risk, planning and funds | PASS | Deterministic calculation and abstention tests |
| Provider privacy | PASS | Mocked explanation tests, optional external provider disabled by default |
| Dashboard | PASS | Unit tests, production build and intercepted Edge checks passed, including replay isolation, the private forecast request, confidence display and stale abstention. |
| Workflow definitions | PASS | Six local previews and six inactive blueprints. Zero delivery and no external requests. |
| Notification safety | PASS | Mock caps, opt-out, category and watchlist scope, bounded transient retries, invalid receipt rejection, redacted preview logs and audited dry-run hooks |
| Code quality | PASS | Backend Ruff, changed Python module types, frontend JavaScript types and staged secret scan |
| Requested browser states with intercepted data | PASS | Loading, empty, error recovery, DEMO, stale, pending and research evidence, abstention reasons, model version and timestamps. All four horizons at 375, 768 and 1440 pixels. Hosted acceptance remains separate. |
| Real benchmark | BLOCKED | REAL_TRAINING_BLOCKED. Both approvals absent. Version, checksum, rights and calendar still require review. No measured performance or coverage. See the [four-horizon report](KAGGLE_INTEGRATION_REPORT.md). |
| Live provider and WhatsApp | BLOCKED | [Kapso](backend/WHATSAPP.md) mock, intercepted requests, signed receipts and isolated consent tests passed locally. No external send, activation or hosted webhook test. |
| Hosted rollout and recovery | NOT TESTED | HOSTED_VERIFICATION_BLOCKED. No approved staging target or hosted URL. Only the verifier and backup rehearsal ran on disposable PostgreSQL. |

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
