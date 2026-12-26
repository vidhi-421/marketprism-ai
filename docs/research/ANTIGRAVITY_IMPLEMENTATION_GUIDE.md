# Antigravity Implementation Guide

**Purpose:** phase-gated instructions for Antigravity to implement research without violating restrictions.

---

## Phase 0 — Read-only alignment

- Read all docs in `docs/research/`.
- Confirm no application code changes yet.
- Confirm branch `docs/scientific-research` not merged to main.

## Phase 1 — Tests first

- Implement NUMERICAL_TEST_SPECIFICATIONS tests.
- All must pass before any model code.

## Phase 2 — Baselines

- Implement naive/historical-mean/logistic/RF baselines.
- Purged CV + leakage tests.
- Report metrics; no promotion yet.

## Phase 3 — Conformal

- Implement split conformal (P0 baseline).
- Add CQR, then ACI.
- Coverage simulations must pass.

## Phase 4 — Abstention

- Implement selective prediction thresholds.
- Publish/withheld both reported.

## Phase 5 — Boosting + drift

- XGBoost/LightGBM with early stopping.
- Drift detection per pre-registered rules.

## Phase 6 — Promotion

- Use releases.py eligibility strictly.
- No manual overrides.

## Acceptance criteria

- All tests pass.
- Coverage ≥ target.
- No test-set tuning.
- Holdout untouched until final.
- Ledger complete.
- Rollback restores state.

## Restrictions

- No Upstox activation.
- No model training in research phase.
- No paid APIs.
- No deployment.
- No trading.
- Documentation-only commits to docs branch.

---

*End of Antigravity Implementation Guide.*