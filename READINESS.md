# MarketPrism verification matrix

These are 16 equally weighted engineering checks for this review. Only PASS counts toward the percentage. A blocked external dependency contributes zero even when intentionally disabled. This is a checklist score, independent of predictive accuracy or approval to launch.

| Check | Result | Evidence or decision |
|---|---|---|
| Private identity and cache protection | PASS | Duplicate credential mappings fail closed. Versioned API responses use no-store. |
| Database migrations and RLS | PASS | Disposable PostgreSQL, repeated core migration, checksum and index drift tests, optional notification grants and two-user isolation |
| Backup and recovery | PASS | Local DEMO dump restored into a separate database with health and row-count checks |
| Analytics and forecast expiry | PASS | Missing inputs and expired forecasts abstain. Freshness applies to both model and technical paths. |
| Historical evaluation | PASS | Versioned outcome aggregation, per-horizon errors, purged splits and feature leakage tests |
| Kaggle safety | PASS | Fixture-only validation, integrity checks and separate checkpoint display |
| Risk, planning and funds | PASS | Deterministic calculation and abstention tests |
| Provider privacy | PASS | Mocked explanation tests, optional external provider disabled by default |
| Dashboard | PASS | Unit tests, build, intercepted Edge smoke at 375, 768 and 1440 pixels, historical replay isolation |
| Workflow definitions | PASS | Six local previews and six inactive blueprints. Zero delivery and no external requests. |
| Notification safety | PASS | Mock caps, scoped opt-out, duplicate rejection and audited dry-run hooks |
| Code quality | PASS | Backend Ruff, changed Python module types, frontend JavaScript types and staged secret scan |
| Complete screen and data-state combinations | PARTIAL | Representative fixtures tested. No exhaustive browser matrix with real feeds. |
| Real benchmark | BLOCKED | REAL_TRAINING_BLOCKED. Both approvals absent. Version, checksum, rights and calendar still require review. No measured performance or coverage. |
| Live provider and WhatsApp | BLOCKED | Separate authorization required. No activation or external delivery. |
| Hosted rollout and recovery | NOT TESTED | No hosted changes. Verify staging permissions, encrypted recovery, capacity and ingress controls before launch. |

For the exact commit's Docker, migration and CI outcomes see [GitHub Actions](https://github.com/vidhi-421/marketprism-ai/actions). See [deployment](DEPLOYMENT.md), [security](SECURITY.md), [model evaluation](backend/ADVANCED.md) and [research approvals](DATASET_ACQUISITION_CHECKLIST.md) for release steps.
