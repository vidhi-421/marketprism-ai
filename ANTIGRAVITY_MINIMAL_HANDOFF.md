# Read-only provider preflight

## Required environment

Use a private non-production environment. Set DATABASE_URL for the instrument importer, then switch to the restricted API database login for serving. PRIVATE_USERS maps UUIDs to SHA-256 digests of private bearer tokens. Supply UPSTOX_ANALYTICS_TOKEN only to the backend from protected storage. Keep MARKET_DATA_PROVIDER in demo mode. Explicit Analytics requests use their own adapter.

## Rights and preconditions

Require an active account and approved read-only Analytics scope. Confirm rights for each exchange, user, retention period, display and intended use. Research-only Kaggle permissions do not cover commercial inference. Require installed coverage schema and matching official exchange masters. Do not enable backfill or any trading scope.

## Activation after approval

From backend with the virtual environment active, set MASTER_DATE to the actual snapshot date (YYYY-MM-DD). Use a disposable validation database. The commands replace the venue instrument snapshot.

```powershell
python -m app.workers.coverage download-instruments --exchange NSE --as-of $env:MASTER_DATE
python -m app.workers.coverage download-instruments --exchange BSE --as-of $env:MASTER_DATE
```

Switch DATABASE_URL to the restricted API login in a separate shell.

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 18000
```

## Token validation and expected outputs

In the verification shell use PRIVATE_TEST_TOKEN for the matching private user, TEST_ISIN for a verified NSE listing and START_DATE and END_DATE for completed authorized sessions within 365 days. Never send the Analytics token to the app as a private bearer.

```powershell
$base = 'http://127.0.0.1:18000'
Invoke-RestMethod "$base/health"
Invoke-RestMethod "$base/ready"
$headers = @{ Authorization = "Bearer $env:PRIVATE_TEST_TOKEN" }
$listing = "$base/v1/securities/$env:TEST_ISIN"
Invoke-RestMethod "$listing/quote?exchange=NSE" -Headers $headers | Select-Object data_status,source,source_timestamp,abstained,reason
Invoke-RestMethod "$listing/candles?source=upstox&exchange=NSE&interval=1D&start=$env:START_DATE&end=$env:END_DATE&limit=60" -Headers $headers | Select-Object data_status,source,source_timestamp,abstained,reason
```

Require healthy and ready responses, correct ISIN-to-instrument mapping, provider provenance, fresh delayed quote and completed historical candles. Quotes older than 300 seconds must abstain. Authentication errors, missing mappings, stale evidence, empty results or DEMO responses cannot validate the token. Stop on any mismatch.
