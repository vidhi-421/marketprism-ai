# Antigravity · authorized read-only preflight

1. Confirm the account, data rights and connectivity test are approved. Set only UPSTOX_ANALYTICS_TOKEN via the backend secret manager. Never print it.
2. From backend with the existing Python environment, during an active session, run `python -m app.workers.provider_preflight --approved-read-only`. The command matches INE002A01018 on NSE and BSE, checks a delayed quote no older than five minutes and verifies completed daily candles from the last fortnight. It stops at the first failure.
3. Report both PASS lines or the exact stage and sanitized error. A stale market or denied entitlement is a blocker. Do not bypass it.

No jobs are enabled and nothing is persisted. Backfill and prediction release remain separate because an analytics token cannot certify calendar, adjustments, rights or model quality.

The optional backend intelligence quality/train flag `--verify-provider` is outside Antigravity's connectivity task. It requires separate backfill authorization, UPSTOX_BACKFILL_ENABLED=true and UPSTOX_LICENSE_REFERENCE. It cross-checks completed candles against the dated archive and rejects missing sessions or mismatched OHLCV before training. It never labels provider records as exchange files or replaces adjustment evidence.
