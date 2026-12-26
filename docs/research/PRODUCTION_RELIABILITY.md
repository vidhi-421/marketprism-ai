# Production Reliability

**Purpose:** operational reliability plan for MarketPrism production deployment (research-grade, no live trading).

---

## 1. Monitoring

- Coverage tracking: empirical vs target conformal coverage.
- Drift monitoring: feature/label drift alerts.
- Calibration monitoring: ECE trend.
- Abstention rate monitoring.

## 2. Retraining cadence

- Scheduled retraining per data availability; no ad-hoc.
- Promotion via releases.py eligibility only.
- Rollback on eligibility failure.

## 3. Incident response

- Rollback to last eligible release.
- Ledger preserves full audit trail.
- No silent model swaps.

## 4. Data pipeline

- Automated backfill with rate-limit compliance (Upstox).
- Corrupted batch rejection (Stage 5).
- Freshness checks.

## 5. Security/compliance

- No secrets in repo; Upstox tokens in env only.
- Commercial redistribution restrictions respected.
- Research/educational framing maintained.

---

*End of Production Reliability.*