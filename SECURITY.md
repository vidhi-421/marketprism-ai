Keep credentials outside Git in a server secret manager. Report issues privately to the owner. Require authentication, rate limits and tested row policies before enabling user data.

## Automation boundary
Only use process environment or a managed secret store for credentials. The example file lists empty placeholders. Never add credentials to n8n exports, images, logs or Git. Only give a process the credentials it needs. The API uses PostgreSQL directly. Supabase service-role, outbound n8n and WhatsApp placeholders are reserved and unused. No outbound sender exists. A token alone cannot authorize data access or delivery.

Keep the demo network private, allow the worker only its approved PostgreSQL connection, and block other egress. All provider selections other than blank or DEMO are blocked. Before live operation review licensing, entitlement scope, venue calendars, exact timestamp semantics, credential rotation, timeout enforcement and quality thresholds. Implement the AuthorizedProvider protocol and a separately reviewed live storage and publication path. Never point the replay writer at a provider database. Reject unverified sources and keep replay records isolated.

Treat imported workflows as executable code. Review changes before import. Do not enable delivery without consent, opt-out, spend and rate controls and explicit approval. Monitor failures and rotate exposed secrets immediately.

## Database isolation
Use one dedicated MarketPrism project with separate migration, API and worker identities. Never reuse credentials from another application. SUPABASE_URL identifies the destination, DATABASE_URL authenticates SQL and SUPABASE_SERVICE_ROLE_KEY is not used by the SQL path. Leave the latter out of API and worker deployments. Do not supply any of these to workflow exports, test fixtures, browser clients, CI logs or issue reports. Inject runtime values through protected process environments. Remove conflicting PostgreSQL service and host-address overrides.

Review app/db/runtime_roles.sql before bootstrap. Runtime roles cannot manage schemas or edit ledger history. Row policies depend on the authenticated backend setting marketprism.uid inside a transaction. Never give those logins to end users. After any suspected exposure revoke affected access, rotate secrets, restart processes and audit recent access. Never paste values into a support conversation.

## Hosted verification
The client used verify-full and the local PostgreSQL CA to authenticate the Supabase session pooler. The database-side session reported no TLS on the pooler-to-database hop. End-to-end TLS across both hops has not been established. Keep the pilot synthetic. Require a verified direct connection or evidence of encrypted upstream transport before handling sensitive records.

All 18 internal tables have RLS enabled. Neither anon nor authenticated had schema usage or table grants. No policies grant general access to reserved data. The API and worker groups are NOLOGIN, NOSUPERUSER and NOBYPASSRLS. Hosted sessions switch roles transaction-locally. The supplied migration login was used for this verification. Use separate restricted runtime credentials before continuous hosting. Owners and privileged administrators can bypass ordinary RLS. Never distribute the migration login to applications or users.

## Release review

- Use distinct high-entropy bearer credentials and unique UUIDs. Configure separate hook identities. Ambiguous credential maps fail closed. All versioned responses include no-store. Keep tokens, query strings, profiles and raw request bodies out of proxy and application logs.
- Validate role membership, forced user-table RLS and column privileges with two independent test identities. Apply the optional notification grants only after reviewing the [deployment checklist](DEPLOYMENT.md). A profile opt-out also revokes hook consent. Granting profile consent does not automatically authorize other channels.
- Enforce shared rate limits at the trusted ingress before multi-instance deployment. In-process counters are per worker. Limit mock receipt payloads to 64 KiB. Keep Adaption disabled by default. Explanations use categorical inputs and approved bilingual copy, with no authority over calculations.
- Rotate any credentials previously shared outside a protected secret manager. Verify recovery, redaction and denied anonymous access before hosting.

## Approval boundaries

The [staging verifier](HOSTED_VERIFICATION.md) requires a separately confirmed staging reference and rejects the existing MarketPrism project. The environment gate records operator intent. It cannot establish ownership by itself. Keep privileged login credentials out of its process. Catalog success covers the tested grants and policy predicates only. Check actual user isolation, inherited privileges, API access and log redaction separately.

A repository push does not authorize database access, credential provisioning, a hosted browser session, model training, external messaging, live feeds or deployment.
