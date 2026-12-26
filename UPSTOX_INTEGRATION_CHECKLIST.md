# MarketPrism AI — Final Upstox Integration Checklist

Status: **PREPARED ONLY — NOT ACTIVE** (no credentials requested, no API calls made).

## 1. Ready Interface

- Protocol: [HistoricalBackfillProvider](backend/app/adapters/provider.py) (`max_days_per_request`, `requests_per_second`, `entitled(dataset)`, `fetch_daily_chunk(...)`, `fetch_corporate_actions(...)`).
- Existing read-only Upstox transport: [upstox.py](backend/app/adapters/upstox.py) (`instruments`, `read` with `<= 365`-day daily candle windows, strict `Bearer` scoping, no credential leak to asset host).

## 2. Automated Post-Upstox Pipeline (Zero Manual ZIP Downloads)

Once authorized credentials and licensing permissions are provided:

1. **Configure secrets (outside Git / secret manager)**:
   - `UPSTOX_ANALYTICS_TOKEN` (read-only analytics scope).
   - `MARKET_DATA_PROVIDER=upstox` (only after entitlement sign-off).
   - `DATABASE_URL` (staging PostgreSQL first; verify restore backup before production).
2. **Instrument directory sync**:
   - Run `python -m app.workers.coverage download-instruments --exchange NSE --as-of YYYY-MM-DD` (and `BSE`).
   - Verify ISIN mapping and active/delisted retention (flag survivorship risk if active-only).
3. **Automated chunked historical backfill**:
   - Implement `UpstoxBackfillAdapter` satisfying `HistoricalBackfillProvider` wrapping `upstox.read()` in `<= 365`-day chunks respecting rate limits (`requests_per_second`), retry/backoff, SHA-256 checkpoints, and PostgreSQL atomic append (`marketprism_coverage.daily`).
   - Target ≥ 374 sessions (`1D`), ≥ 780 sessions (`5D`), ≥ 2,970 sessions (`20D`). Keep `60D` abstained unless ≥ 8,810 sessions or validated pooled evidence exist.
4. **Corporate-action validation**:
   - Populate verified `marketprism_quant.observations` (`ACTION`, `PRICE_FACTOR`, `SHARE_FACTOR`, `KNOWN_ON <= DAY`, `SECTOR_INDEX`).
   - Run `python -m app.workers.intelligence quality --series NSE:<ISIN>`.
5. **Automated ML training, calibration & evaluation (CPU-only)**:
   - Run `python -m app.workers.intelligence train --series NSE:<ISIN>` and `evaluate`.
   - Compare Logistic, Random Forest, XGBoost, LightGBM, SVM/SGD baselines, quantile regression, and Brier-weighted ensemble using purged chronological splits, dedicated calibration blocks, conformal prediction, and untouched holdout.
6. **Evidence-based promotion (no weakened thresholds)**:
   - Promote strictly via `python -m app.workers.intelligence promote --series NSE:<ISIN> --horizon <H>` only when beats both baselines on validation & holdout, coverage ≥ 80%, ≥ 30 independent origins, drift `z <= 3`, and confidence ≥ 60%.
7. **Automated scheduling & notifications (explicit approval required)**:
   - Keep `live_delivered=false` / `whatsapp_enabled=false` until WhatsApp/Kapso credentials, approved templates, and opt-in verification are completed.


## Final authorization gate

**BLOCKED for this release.** Intercepted browser coverage, offline Kaggle tests and restored PostgreSQL fixtures provide no evidence of provider connectivity or entitlement. Do not enable the adapter during this verification cycle.

No provider connection or credential change was made in this review. Wait for explicit authorization and documented market-data entitlements. Before release, check server-side OAuth and token rotation, read-only quote and candle scopes, bounded retries, freshness cutoffs, delayed labels and an offline fallback. Reject execution scopes. Validate the sandbox separately and retain historical and DEMO labels on fallback.

## Release decision

Deferred. A GitHub push or staging database approval grants no provider authorization. Record a separate approval, permitted instruments, data rights, sandbox scope, expiry and revocation owner before starting provider work. Keep the optional adapter inactive and provider secrets absent from the release review environment.

## Read-only provider acceptance

Record the provider's documented requests per second, burst quota, maximum
history window and retry policy alongside the license reference and dataset
entitlements. Enforce the stricter applicable limit, finite retries and timeouts.
Require protected server-side authentication and revocation, timestamped
provenance, delay labels and explicit rights for storage, training and display.
The current daily API reads the internal registry only. No new provider is enabled.
