# Local WhatsApp sandbox

## Private chat receipt lookup

The exact question “WhatsApp delivery status” in [desk chat](CHATBOT.md) reads the caller's local sandbox ledger under marketprism_sandbox and the caller's RLS scope. A delivered/read record must match an accepted event on user, event key and message key. Only the receipt state and ledger timestamp leave the reader. Mock success, an accepted request, an unrelated user's receipt or a late sent callback cannot establish delivery. This is a historical confirmation, not the state of every message.

The existing signed Kapso webhook remains the only external receipt path. Chat has no send, consent update, workflow activation or webhook registration action. The existing five-event registration was not changed. No live receipt or new recipient verification is claimed.

## Sandbox readiness

**PASS** for local workflow import. n8n 2.50.20 returned HTTP 200 on both /healthz and /healthz/readiness at 127.0.0.1:5678. The owner workspace contained all 12 imported workflows, zero active. Both definition validators passed. No schedules, credentials or messaging were enabled.

**BLOCKED** for delivery. Retain mock transport pending the sandbox identity issue below, a verified recipient, explicit opt-in and separate approval for one message. Recheck the signed webhook against an approved reachable HTTPS URL before relying on receipts.

## Local verification from 3719ed5

Mocked sender and PostgreSQL tests covered signed events, duplicate reservations,
daily caps, opt-out, user-scoped reads and redacted logs. The new negative cases
use a correctly signed receipt naming a different verified user or an unknown
number. Neither could acknowledge the first user's message. A matching test
receipt was recorded once despite duplicate delivery and a late sent event.
This tests ownership matching with fixtures only. Actual phone ownership and
consent remain unverified. No external message or n8n delivery was attempted.

## Earlier provider verification

Read-only provider checks confirmed the configured number matches a Kapso
sandbox and exactly one inactive v2 webhook covers the five requested events.
The signing secret matched in memory. No active tunnel or external send was
used in this review. The Meta-compatible phone details endpoint reports LIVE.
The sender therefore refuses delivery. Preserve this check until Kapso
confirms the correct sandbox-only sending contract. A new approved HTTPS
destination, verified private recipient and separate send approval are required.
Do not reuse an expired tunnel URL.

The default transport is mock. No scheduler or n8n workflow invokes the sandbox.
The tests intercept HTTP and use synthetic profiles. They establish no external
delivery. Actual [sandbox messages can consume credits](https://docs.kapso.ai/docs/whatsapp/meta-message-billing#sandbox-service-messages).
Obtain separate approval for costs and a specific consenting recipient before testing.

## Environment and access

1. Use APP_ENV=development and a loopback DEMO database. Follow [database setup](DATABASE.md)
   through 010, including notification access. Only an isolated trusted development
   process should be able to SET ROLE marketprism_sandbox. Never grant that role
   to hosted, public or client identities. Review verified recipient uniqueness
   before installation. Use a dedicated test profile in PRIVATE_USERS.
2. Keep WHATSAPP_PROVIDER=kapso, KAPSO_MODE=sandbox and KAPSO_ENABLED=false.
   Inject KAPSO_API_KEY and the numeric KAPSO_PHONE_NUMBER_ID into the backend
   process only. KAPSO_WEBHOOK_SECRET is separately required for inbound events.
   Never put values in a browser, workflow, repository, command history or logs.
3. Follow [sandbox enrollment](https://docs.kapso.ai/docs/how-to/whatsapp/use-sandbox-for-testing).
   Independently verify phone ownership and record the verified E.164 number
   in the local notification profile through a trusted operator. Obtain explicit
   consent for the category and language. Respect the service window, IST quiet
   hours and daily cap. Maintain a manual revocation channel if webhooks are offline.
4. Only for a separately authorized test, enable KAPSO_ENABLED=true temporarily
   in that process. The adapter verifies the [phone ID and sandbox mode](https://docs.kapso.ai/api/meta/whatsapp/phone-numbers/get-phone-number-details)
   before a [text submission](https://docs.kapso.ai/api/meta/whatsapp/messages/send-a-message).
   Disable immediately after the test. Missing configuration selects mock.
   Network errors never become mock successes.

## Verification

With an authenticated private session, POST /v1/notifications/sandbox with a
fresh event_id UUID, category (for example morning_summary) and confirm_sandbox
set to true. There is no free-form destination or body. The fixed English or
Hinglish DEMO text contains no signal. GET /v1/notifications/sandbox/{event_id}
returns the user's own status. A mock_sent response is simulated. An accepted
response awaits a signed delivered or read receipt. Reservations count against
the daily limit. Reuse the event ID for deduplication. Never resend an unknown
or stranded reserved event without reconciliation. Only bounded transient
retries are allowed. The journal stores scoped hashes, statuses and timestamps.

Outbound tests require no public hosting. Later, use a dedicated public HTTPS
URL ending in /v1/notifications/webhook/kapso for an unbuffered [Kapso v2 subscription](https://docs.kapso.ai/docs/platform/webhooks/message-events).
Select whatsapp.message.received, whatsapp.message.sent, whatsapp.message.delivered,
whatsapp.message.failed and whatsapp.message.read. Forward X-Webhook-Event unchanged.
The handler checks it against the signed message status and direction. Legacy
Meta forwarding remains supported. Disable temporary subscriptions before retiring a tunnel.
Preserve raw bytes and [X-Webhook-Signature](https://docs.kapso.ai/docs/platform/webhooks/security).
Invalid signatures are rejected. Signed STOP messages revoke the matched
verified user's consent. Check revocation and duplicate receipt handling before
considering any further use. Production delivery is unsupported.

## Local event rehearsal

Authenticated POST /v1/notifications/preview accepts kind (morning_summary, evening_summary, weekly_report, price, risk, change) and exchange. Stock events require an existing watchlist ISIN in isin. Price requires a positive level. Risk and change support horizon. Weekly reports compare the newest eligible archive observation with the most recent observation at least seven days earlier. Both daily reports describe completed sessions. Crossing, high-risk and changed-release messages require matching backend evidence.

The local route checks the saved verified recipient, consent, categories, quiet hours and cap. It returns a user-scoped idempotency key and localized preview only. No phone numbers leave the backend. Repeating a preview does not reserve a send or change the quota. Existing sandbox delivery reservations, signed receipts and retry paths remain separate and inactive. Never wire a preview directly to a sender.

## Local process rehearsal

Use authenticated `POST /v1/notifications/preview` to inspect a draft without reserving it. `POST /v1/notifications/process/mock` accepts the same request for a local PostgreSQL rehearsal. It uses the inactive mock only, even when Kapso credentials exist. Morning, evening and weekly summaries use archive breadth. Risk and forecast changes require eligible watchlist evidence. After composition the process locks the profile again, rechecks consent, recipient, language, category, cap and quiet hours, then records the unique reservation and mock outcome together. Existing transient retries are bounded. Rehearsals count against the local cap. No message text or phone is recorded in the event ledger. A mock result never verifies WhatsApp delivery. Existing signed receipt handling remains separate.
