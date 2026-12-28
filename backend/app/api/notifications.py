"""User-isolated mock notification preferences and signed webhook verification."""

from __future__ import annotations

from os import getenv
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StrictBool, field_validator
from starlette.concurrency import run_in_threadpool

from app.adapters import kapso
from app.api.private import audit, revoke_notifications
from app.api.process_preview import preview, process_mock
from app.api.routes import reply
from app.db.store import connection
from app.services import sandbox
from app.services.coverage import require
from app.services.notifications import (
    CATEGORIES,
    HHMM,
    verify_webhook_signature,
)

router = APIRouter(prefix="/v1/notifications")
router.add_api_route("/preview", preview, methods=["POST"])
router.add_api_route("/process/mock", process_mock, methods=["POST"])


class PreferenceUpdate(BaseModel, extra="forbid"):
    consent: StrictBool = False
    language: Literal["english", "hinglish"] = "english"
    categories: list[str] = Field(default_factory=list)
    preferred_time_ist: str = "09:00"
    quiet_start_ist: str = "22:00"
    quiet_end_ist: str = "07:00"
    daily_cap: int = Field(default=5, ge=0, le=20)

    @field_validator("preferred_time_ist", "quiet_start_ist", "quiet_end_ist")
    @classmethod
    def check_hhmm(cls, value: str) -> str:
        if not HHMM.fullmatch(value):
            raise ValueError("Use HH:MM 24h format")
        return value

    @field_validator("categories")
    @classmethod
    def check_cats(cls, value: list[str]) -> list[str]:
        invalid = [c for c in value if c not in CATEGORIES]
        if invalid:
            raise ValueError(f"Unsupported category: {invalid[0]}")
        return sorted(set(value))


@router.get("/preferences")
def get_preferences(request: Request):
    uid = getattr(request.state, "uid", None)
    if not uid:
        raise HTTPException(401, "Authentication required")
    if not getenv("DATABASE_URL"):
        return reply(
            request,
            delivery_enabled=False,
            whatsapp_enabled=False,
            mode="mock_inactive",
            consent=False,
            language="english",
            categories=[],
            preferred_time_ist="09:00",
            quiet_start_ist="22:00",
            quiet_end_ist="07:00",
            daily_cap=5,
            spend_limit_inr=0.0,
        )
    with connection() as db:
        audit(db, request, "notifications.profile.read")
        installed = db.execute(
            "select to_regclass('marketprism.notification_profiles')"
        ).fetchone()
        if not installed or not installed[0]:
            return reply(
                request,
                delivery_enabled=False,
                whatsapp_enabled=False,
                mode="migration_pending",
                consent=False,
                language="english",
                categories=[],
                preferred_time_ist="09:00",
                quiet_start_ist="22:00",
                quiet_end_ist="07:00",
                daily_cap=5,
                spend_limit_inr=0.0,
            )
        row = db.execute(
            """select consent,language,categories,preferred_time_ist,quiet_start_ist,quiet_end_ist,daily_cap,spend_limit_inr
            from marketprism.notification_profiles where user_id=%s""",
            (uid,),
        ).fetchone()
    if not row:
        return reply(
            request,
            delivery_enabled=False,
            whatsapp_enabled=False,
            mode="mock_inactive",
            consent=False,
            language="english",
            categories=[],
            preferred_time_ist="09:00",
            quiet_start_ist="22:00",
            quiet_end_ist="07:00",
            daily_cap=5,
            spend_limit_inr=0.0,
        )
    return reply(
        request,
        delivery_enabled=False,
        whatsapp_enabled=False,
        mode="mock_inactive",
        consent=row[0],
        language=row[1],
        categories=row[2],
        preferred_time_ist=row[3],
        quiet_start_ist=row[4],
        quiet_end_ist=row[5],
        daily_cap=row[6],
        spend_limit_inr=float(row[7]),
    )


@router.put("/preferences")
def update_preferences(request: Request, body: PreferenceUpdate):
    uid = getattr(request.state, "uid", None)
    if not uid:
        raise HTTPException(401, "Authentication required")
    with connection() as db:
        audit(db, request, "notifications.profile.update")
        if not body.consent:
            revoke_notifications(db, uid)
        db.execute(
            """insert into marketprism.notification_profiles
            (user_id,consent,language,categories,preferred_time_ist,quiet_start_ist,quiet_end_ist,daily_cap,spend_limit_inr,updated_at)
            values(%s,%s,%s,%s,%s,%s,%s,%s,0,now())
            on conflict(user_id) do update set
              consent=excluded.consent,
              language=excluded.language,
              categories=excluded.categories,
              preferred_time_ist=excluded.preferred_time_ist,
              quiet_start_ist=excluded.quiet_start_ist,
              quiet_end_ist=excluded.quiet_end_ist,
              daily_cap=excluded.daily_cap,
              spend_limit_inr=0,
              updated_at=now()""",
            (
                uid,
                body.consent,
                body.language,
                Jsonb(body.categories),
                body.preferred_time_ist,
                body.quiet_start_ist,
                body.quiet_end_ist,
                body.daily_cap,
            ),
        )
    return reply(
        request,
        delivery_enabled=False,
        whatsapp_enabled=False,
        mode="mock_inactive",
        spend_limit_inr=0.0,
        **body.model_dump(),
    )


@router.post("/unsubscribe")
def unsubscribe(request: Request):
    uid = getattr(request.state, "uid", None)
    if not uid:
        raise HTTPException(401, "Authentication required")
    with connection() as db:
        audit(db, request, "notifications.unsubscribe")
        revoke_notifications(db, uid)
    return reply(
        request,
        consent=False,
        delivery_enabled=False,
        whatsapp_enabled=False,
    )


@router.post("/webhook/mock")
async def mock_webhook(request: Request):
    secret = getenv("WHATSAPP_VERIFY_TOKEN")
    if not secret:
        raise HTTPException(503, "Webhook signing secret not configured")
    raw = await webhook_bytes(request)
    sig = request.headers.get("x-hub-signature-256") or request.headers.get(
        "x-kapso-signature"
    )
    if not verify_webhook_signature(bytes(raw), sig, secret):
        raise HTTPException(401, "Invalid webhook signature")
    return reply(
        request,
        verified=True,
        delivery_enabled=False,
        whatsapp_enabled=False,
        mode="mock_receipt_verified",
    )


async def webhook_bytes(request: Request):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 65536:
            raise HTTPException(413, "Webhook too large")
        raw.extend(chunk)
    return bytes(raw)


class SandboxTest(BaseModel, extra="forbid"):
    event_id: UUID
    category: Literal[
        "morning_summary",
        "evening_summary",
        "news",
        "weekly_report",
        "monthly_summary",
        "forecast_revision",
    ]
    confirm_sandbox: StrictBool = False


@router.post("/sandbox")
def sandbox_test(request: Request, body: SandboxTest):
    require(request)
    if not body.confirm_sandbox:
        raise HTTPException(403, "Explicit sandbox confirmation required")
    return sandbox.dispatch(request.state.uid, str(body.event_id), body.category)


@router.get("/sandbox/{event_id}")
def sandbox_status(request: Request, event_id: UUID):
    require(request)
    return sandbox.status(request.state.uid, str(event_id))


@router.post("/webhook/kapso")
async def kapso_webhook(request: Request):
    if not kapso.configured() or not getenv("KAPSO_WEBHOOK_SECRET"):
        raise HTTPException(503, "Kapso sandbox webhook disabled")
    try:
        events = kapso.normalize(
            await webhook_bytes(request),
            request.headers.get("x-webhook-signature"),
            request.headers.get("x-webhook-event"),
        )
    except PermissionError:
        raise HTTPException(401, "Invalid webhook signature") from None
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise HTTPException(400, "Invalid webhook payload") from None
    await run_in_threadpool(sandbox.receive, events)
    return {"verified": True}
