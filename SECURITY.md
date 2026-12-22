Keep credentials outside Git in a server secret manager. Report issues privately to the owner. Require authentication, rate limits and tested row policies before enabling user data.

## Automation boundary
Only use process environment or a managed secret store for credentials. The example file lists empty placeholders. Never add credentials to n8n exports, images, logs or Git. Only give a process the credentials it needs. The API uses PostgreSQL directly. Supabase service-role, outbound n8n and WhatsApp placeholders are reserved and unused. No outbound sender exists. A token alone cannot authorize data access or delivery.

Keep the demo network private, allow the worker only its local PostgreSQL connection, and disable external egress. All provider selections other than blank or DEMO are blocked. Before live operation review licensing, entitlement scope, venue calendars, exact timestamp semantics, credential rotation, timeout enforcement and quality thresholds. Implement the AuthorizedProvider protocol and a separately reviewed live storage and publication path. Never point the replay writer at a provider database. Reject unverified sources and keep replay records isolated.

Treat imported workflows as executable code. Review changes before import. Do not enable delivery without consent, opt-out, spend and rate controls and explicit approval. Monitor failures and rotate exposed secrets immediately.
