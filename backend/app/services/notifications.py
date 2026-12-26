"""Multi-user notification policy, webhook verification, and shared-research fan-out."""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
from collections import Counter
from datetime import UTC, datetime, time
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, StrictBool, field_validator, model_validator

from app.adapters.whatsapp import CATEGORY_TEMPLATES, WhatsAppTransport

IST = ZoneInfo("Asia/Kolkata")
HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
E164 = re.compile(r"^\+[1-9]\d{7,14}$")
CATEGORIES = frozenset(CATEGORY_TEMPLATES)


class NotificationPreference(BaseModel, extra="forbid"):
    user_id: str = Field(min_length=1, max_length=64, pattern=r"^[^:]+$")
    phone_e164: str | None = None
    phone_verified: StrictBool = False
    consent: StrictBool = False
    language: Literal["english", "hinglish"] = "english"
    categories: list[str] = Field(default_factory=list)
    watchlist_isins: list[str] = Field(default_factory=list)
    preferred_time_ist: str = "09:00"
    quiet_start_ist: str = "22:00"
    quiet_end_ist: str = "07:00"
    daily_cap: int = Field(default=5, ge=0, le=20)
    spend_limit_inr: float = Field(default=0.0, ge=0.0, le=0.0)

    @field_validator("phone_e164")
    @classmethod
    def check_phone(cls, value: str | None) -> str | None:
        if value is not None and not E164.fullmatch(value):
            raise ValueError("Phone must be valid E.164 format")
        return value

    @field_validator("preferred_time_ist", "quiet_start_ist", "quiet_end_ist")
    @classmethod
    def check_time(cls, value: str) -> str:
        if not HHMM.fullmatch(value):
            raise ValueError("Time must use HH:MM 24h format")
        return value

    @field_validator("categories")
    @classmethod
    def check_categories(cls, value: list[str]) -> list[str]:
        invalid = [c for c in value if c not in CATEGORIES]
        if invalid:
            raise ValueError(f"Unsupported notification category: {invalid[0]}")
        return sorted(set(value))


class SharedEvent(BaseModel, extra="forbid"):
    event_id: str = Field(min_length=1, max_length=120)
    category: str
    template: str
    isin: str | None = None
    english_body: str = Field(min_length=3, max_length=800)
    hinglish_body: str = Field(min_length=3, max_length=800)
    estimated_cost_inr: float = Field(default=0.0, ge=0.0)

    @field_validator("category")
    @classmethod
    def check_cat(cls, value: str) -> str:
        if value not in CATEGORIES:
            raise ValueError("Unsupported event category")
        return value

    @model_validator(mode="after")
    def check_scope(self):
        if self.template != CATEGORY_TEMPLATES[self.category]:
            raise ValueError("Template outside consent category")
        return self


def _parse_hhmm(value: str) -> time:
    h, m = map(int, value.split(":"))
    return time(h, m)


def is_quiet_hour(now_ist: datetime, start_hhmm: str, end_hhmm: str) -> bool:
    """Support both same-day and overnight quiet windows in Asia/Kolkata."""
    if now_ist.utcoffset() is None:
        raise ValueError("Timezone-aware timestamp required")
    local_t = now_ist.astimezone(IST).time()
    start_t = _parse_hhmm(start_hhmm)
    end_t = _parse_hhmm(end_hhmm)
    if start_t == end_t:
        return False
    if start_t < end_t:
        return start_t <= local_t < end_t
    return local_t >= start_t or local_t < end_t


def verify_webhook_signature(
    payload: bytes, signature_header: str | None, secret: str | None
) -> bool:
    """Constant-time HMAC-SHA256 verification (supports sha256=<hex> or raw <hex>)."""
    if not secret or not signature_header:
        return False
    provided = signature_header.strip()
    if provided.lower().startswith("sha256="):
        provided = provided[7:]
    if not re.fullmatch("[0-9a-fA-F]{64}", provided):
        return False
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, provided.lower())


def revoke_consent(pref: NotificationPreference) -> NotificationPreference:
    """Revoke consent immediately without deleting audit history."""
    return pref.model_copy(update={"consent": False})


def fan_out_event(
    event: SharedEvent,
    subscribers: list[NotificationPreference],
    transport: WhatsAppTransport,
    seen_keys: set[str],
    *,
    now: datetime | None = None,
    global_spend_limit_inr: float = 0.0,
    global_spent_inr: float = 0.0,
    max_retries: int = 2,
) -> list[dict]:
    """Deliver one shared research event to eligible subscribers via mock transport."""
    clock = now or datetime.now(UTC)
    if clock.utcoffset() is None:
        raise ValueError("Timezone-aware timestamp required")
    if transport.live_enabled is not False:
        raise ValueError("Only inactive mock transport is supported")
    if type(max_retries) is not int or not 0 <= max_retries <= 3:
        raise ValueError("Invalid retry bound")
    outcomes: list[dict] = []
    attempts = 0
    spent = global_spent_inr
    for sub in subscribers:
        key = f"{sub.user_id}:{event.event_id}"
        if key.startswith("quota:"):
            key = ":" + key
        if key in seen_keys:
            outcomes.append(dict(user_id=sub.user_id, status="duplicate"))
            continue
        if not sub.consent:
            outcomes.append(dict(user_id=sub.user_id, status="blocked_no_consent"))
            continue
        if not sub.phone_verified or not sub.phone_e164:
            outcomes.append(
                dict(user_id=sub.user_id, status="blocked_unverified_phone")
            )
            continue
        if event.category not in sub.categories:
            outcomes.append(dict(user_id=sub.user_id, status="skipped_category"))
            continue
        if (
            event.category == "watchlist"
            and (not event.isin or event.isin not in sub.watchlist_isins)
        ) or (
            event.isin and sub.watchlist_isins and event.isin not in sub.watchlist_isins
        ):
            outcomes.append(dict(user_id=sub.user_id, status="skipped_watchlist"))
            continue
        if is_quiet_hour(clock, sub.quiet_start_ist, sub.quiet_end_ist):
            outcomes.append(dict(user_id=sub.user_id, status="deferred_quiet_hours"))
            continue
        if (
            event.estimated_cost_inr > sub.spend_limit_inr
            or spent + event.estimated_cost_inr > global_spend_limit_inr
        ):
            outcomes.append(dict(user_id=sub.user_id, status="blocked_spend_limit"))
            continue
        quota = (
            f"quota:{clock.astimezone(IST).date()}:{len(sub.user_id)}:{sub.user_id}:"
        )
        if sum(k.startswith(quota) for k in seen_keys) >= sub.daily_cap:
            outcomes.append(dict(user_id=sub.user_id, status="blocked_daily_cap"))
            continue
        body = event.hinglish_body if sub.language == "hinglish" else event.english_body
        receipt = None
        last_err = None
        for _ in range(1 + max_retries):
            try:
                attempts += 1
                response = transport.send_template(
                    user_id=sub.user_id,
                    phone_e164=sub.phone_e164,
                    template=event.template,
                    language=sub.language,
                    body=body,
                    idempotency_key=key,
                )
            except (TimeoutError, ConnectionError):
                last_err = "mock_transport_failed"
                continue
            except Exception:
                last_err = "mock_transport_failed"
                break
            if (
                not isinstance(response, dict)
                or response.get("status") != "mock_sent"
                or response.get("live_delivered") is not False
                or response.get("cost_inr") != 0
                or response.get("user_id") != sub.user_id
                or response.get("idempotency_key") != key
                or not isinstance(response.get("receipt_id"), str)
                or not re.fullmatch(r"mock-[0-9a-f-]{36}", response["receipt_id"])
            ):
                last_err = "invalid_mock_receipt"
                break
            receipt = response
            break
        if receipt is not None:
            seen_keys.add(key)
            seen_keys.add(quota + event.event_id)
            spent += event.estimated_cost_inr
            outcomes.append(
                dict(
                    user_id=sub.user_id,
                    status=receipt["status"],
                    receipt_id=receipt["receipt_id"],
                    language=sub.language,
                    live_delivered=False,
                    cost_inr=0.0,
                )
            )
        else:
            outcomes.append(dict(user_id=sub.user_id, status="failed", error=last_err))
    logging.getLogger(__name__).info(
        "notification preview category=%s attempts=%d outcomes=%s delivery_enabled=false",
        event.category,
        attempts,
        dict(Counter(o["status"] for o in outcomes)),
    )
    return outcomes
