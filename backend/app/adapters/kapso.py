"""Kapso WhatsApp sandbox. No provider calls on import or credential detection."""

import hashlib
import json
import re
from os import getenv
from time import sleep

import httpx

from app.adapters.whatsapp import MockWhatsAppTransport
from app.services.notifications import E164, verify_webhook_signature


def configured():
    return (
        getenv("APP_ENV", "development") == "development"
        and getenv("WHATSAPP_PROVIDER") == "kapso"
        and getenv("KAPSO_ENABLED", "false") == "true"
        and getenv("KAPSO_MODE", "sandbox") == "sandbox"
        and bool(getenv("KAPSO_API_KEY"))
        and bool(re.fullmatch("[0-9]{1,32}", getenv("KAPSO_PHONE_NUMBER_ID", "")))
    )


def provider():
    return KapsoSandbox() if configured() else MockWhatsAppTransport()


def fingerprint(value: str):
    return hashlib.sha256(value.encode()).hexdigest()


class KapsoSandbox:
    """Called only by the consent-checked local dispatcher."""

    def _request(self, method, phone_id, body=None, key=None):
        headers = {"X-API-Key": getenv("KAPSO_API_KEY", "")}
        if key:
            headers["X-Idempotency-Key"] = key
        endpoint = "https://api.kapso.ai/meta/whatsapp/v24.0/" + phone_id
        if method == "GET":
            endpoint += "?fields=id,account_mode"
        else:
            endpoint += "/messages"
        # Use the low-level transport to avoid HTTP client URL logging, redirects
        # and proxy discovery. A timeout after submission cannot safely be retried.
        req = httpx.Request(
            method,
            endpoint,
            json=body,
            headers=headers,
            extensions={
                "timeout": dict.fromkeys(("connect", "read", "write", "pool"), 3.0)
            },
        )
        with httpx.HTTPTransport(trust_env=False, retries=0) as transport:
            response = transport.handle_request(req)
            try:
                if not response.is_success:
                    return response.status_code, {}
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > 65536:
                        raise ValueError("Oversized provider response")
                return response.status_code, json.loads(data)
            finally:
                response.close()

    def _attempt(self, method, *args):
        for attempt in range(3):
            try:
                status, body = self._request(method, *args)
                if status != 429 and not (method == "GET" and 500 <= status < 600):
                    return status, body
            except (httpx.ConnectError, httpx.ConnectTimeout):
                pass
            if attempt < 2:
                sleep(0.25 * (2**attempt))
        return 429, {}

    def send(self, *, recipient: str, body: str, key: str, consented: bool):
        if not configured() or consented is not True or not E164.fullmatch(recipient):
            return "blocked", None
        number = getenv("KAPSO_PHONE_NUMBER_ID", "")
        submitted = False
        try:
            code, info = self._attempt("GET", number)
            if (
                code != 200
                or str(info.get("id")) != number
                or info.get("account_mode") != "SANDBOX"
            ):
                return "failed", None
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": recipient[1:],
                "type": "text",
                "text": {"body": body, "preview_url": False},
            }
            submitted = True
            code, result = self._attempt("POST", number, payload, key)
            if 400 <= code < 500 and code != 408:
                return "failed", None
            if not 200 <= code < 300:
                return "unknown", None
            (message,) = result["messages"]
            mid = message["id"]
            if not isinstance(mid, str) or not mid.strip() or len(mid) > 512:
                return "unknown", None
            return "accepted", fingerprint(mid)
        except Exception:
            # Never expose HTTP exceptions, response bodies, phone IDs or headers.
            return ("unknown" if submitted else "failed"), None


def _native_event(payload, event):
    # Match the unsigned event header to the signed state and direction.
    message = payload["message"]
    meta = message["kapso"]
    state = meta["status"]
    inbound = state == "received"
    if (
        state not in ("received", "sent", "delivered", "failed", "read")
        or event != "whatsapp.message." + state
        or meta["direction"] != ("inbound" if inbound else "outbound")
        or payload["phone_number_id"] != getenv("KAPSO_PHONE_NUMBER_ID")
    ):
        raise ValueError("Unexpected notification")
    sender = message["from" if inbound else "to"]
    mid = message["id"]
    if (
        not isinstance(mid, str)
        or not mid.strip()
        or len(mid) > 512
        or not E164.fullmatch("+" + sender)
    ):
        raise ValueError("Invalid message")
    if inbound and message["type"] == "text":
        if message["text"]["body"].strip().casefold() in (
            "stop",
            "unsubscribe",
            "band karo",
        ):
            state = "revoked"
    return [("+" + sender, fingerprint(mid), state)]


def normalize(raw: bytes, signature: str | None, event: str | None = None):
    """Verify native v2 and forwarded Meta events before parsing any untrusted content."""
    secret = getenv("KAPSO_WEBHOOK_SECRET")
    if not verify_webhook_signature(raw, signature, secret):
        raise PermissionError("Invalid signature")
    payload = json.loads(raw)
    if "message" in payload:
        return _native_event(payload, event)
    if payload["object"] != "whatsapp_business_account":
        raise ValueError("Invalid object")
    events = []
    for entry in payload["entry"]:
        for change in entry["changes"]:
            if change["field"] != "messages":
                continue
            value = change["value"]
            if value["metadata"]["phone_number_id"] != getenv("KAPSO_PHONE_NUMBER_ID"):
                raise ValueError("Wrong number")
            for kind in ("messages", "statuses"):
                for item in value.get(kind, []):
                    mid = item["id"]
                    inbound = kind == "messages"
                    sender = item["from" if inbound else "recipient_id"]
                    if (
                        not isinstance(mid, str)
                        or not 1 <= len(mid) <= 512
                        or not E164.fullmatch("+" + sender)
                    ):
                        raise ValueError("Invalid message")
                    if inbound:
                        text = (
                            item.get("text", {}).get("body", "")
                            if item["type"] == "text"
                            else ""
                        )
                        state = (
                            "revoked"
                            if text.strip().casefold()
                            in {"stop", "unsubscribe", "band karo"}
                            else "received"
                        )
                    else:
                        state = item["status"]
                        if state not in ("sent", "delivered", "read", "failed"):
                            raise ValueError("Unsupported status")
                    events.append(("+" + sender, fingerprint(mid), state))
                    if len(events) > 32:
                        raise ValueError("Batch too large")
    return events
