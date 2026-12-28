import json
from hashlib import sha256
from os import getenv
from secrets import compare_digest
from threading import Lock
from time import monotonic
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, StrictBool

from app.adapters.provider import demo_mode
from app.api.routes import lookup, reply
from app.db.store import connection

router = APIRouter(prefix="/v1/private")
counts = {}
lock = Lock()


def private_users(setting="PRIVATE_USERS"):
    try:
        users = json.loads(getenv(setting, "{}"))
        if not isinstance(users, dict) or not 1 <= len(users) <= 3:
            raise ValueError
        identities = {str(UUID(uid)) for uid in users}
        if (
            len(identities) != len(users)
            or any(
                not isinstance(v, str)
                or len(v) != 64
                or not all(c in "0123456789abcdef" for c in v)
                for v in users.values()
            )
            or len(set(users.values())) != len(users)
        ):
            raise ValueError
    except (ValueError, TypeError):
        raise HTTPException(503, "Private access not configured") from None
    return users


def authenticate(header, setting="PRIVATE_USERS"):
    users = private_users(setting)
    scheme, _, token = header.partition(" ")
    digest = sha256(token.encode()).hexdigest()
    if scheme.lower() == "bearer" and len(token) >= 32:
        for uid, expected in users.items():
            if compare_digest(digest, expected):
                return str(UUID(uid))
    raise HTTPException(401, "Authentication required")


def throttle(uid, limit=60):
    with lock:
        now = monotonic()
        recent = [t for t in counts.get(uid, []) if now - t < 60]
        if len(recent) >= limit:
            raise HTTPException(429, "Rate limit exceeded")
        counts[uid] = recent + [now]


def identify(request):
    path = request.url.path
    if path == "/v1/notifications/webhook/kapso" and request.method == "POST":
        # Only this signed receiver uses provider authentication instead of Bearer.
        return
    if path.startswith("/v1/hooks/"):
        request.state.uid = authenticate(
            request.headers.get("authorization", ""), "HOOK_USERS"
        )
        throttle("hook:" + request.state.uid, 10)
        return
    if path in ("/health", "/ready"):
        return
    if not (
        not demo_mode()
        or getenv("PRIVATE_USERS")
        or getenv("APP_ENV", "development") != "development"
        or path.startswith(("/v1/private", "/v1/hooks"))
        or (path.startswith("/v1/notifications") and not path.endswith("/webhook/mock"))
    ):
        return
    request.state.uid = authenticate(request.headers.get("authorization", ""))
    throttle(request.state.uid)


def audit(db, request, action):
    uid = request.state.uid
    db.execute("select set_config('marketprism.uid',%s,true)", (uid,))
    db.execute(
        "insert into marketprism.audit_events(request_id,details) values(%s,%s)",
        (request.state.id, Jsonb(dict(user_id=uid, action=action))),
    )
    return uid


def revoke_notifications(db, uid):
    # The profile migration is optional. Opt-out always covers the base hooks.
    db.execute(
        "update marketprism.notification_preferences set consent=false where user_id=%s",
        (uid,),
    )
    if db.execute("select to_regclass('marketprism.notification_profiles')").fetchone()[
        0
    ]:
        db.execute(
            "update marketprism.notification_profiles set consent=false,updated_at=now() where user_id=%s",
            (uid,),
        )


class Consent(BaseModel, extra="forbid"):
    consent: StrictBool


@router.get("/watchlist")
def watchlist(request: Request):
    with connection() as db:
        uid = audit(db, request, "watchlist.read")
        query = (
            "select isin from marketprism.watchlists where user_id=%s order by isin"
            if demo_mode()
            else """select distinct w.isin from marketprism.watchlists w join marketprism_coverage.listings l using(isin) where w.user_id=%s and l.received<=now() and l.as_of<=current_date order by w.isin"""
        )
        return reply(
            request,
            items=[
                r[0]
                for r in db.execute(
                    query,
                    (uid,),
                )
            ],
        )


@router.put("/watchlist/{isin}")
@router.delete("/watchlist/{isin}")
def change(request: Request, isin: str):
    if demo_mode():
        lookup(isin)
    with connection() as db:
        uid = audit(db, request, "watchlist." + request.method)
        if request.method == "PUT":
            if (
                not demo_mode()
                and not db.execute(
                    "select 1 from marketprism_coverage.listings where isin=%s and received<=now() and as_of<=current_date",
                    (isin,),
                ).fetchone()
            ):
                raise HTTPException(404, "No verified listing")
            db.execute(
                "insert into marketprism.watchlists values(%s,%s) on conflict do nothing",
                (uid, isin),
            )
        else:
            db.execute(
                "delete from marketprism.watchlists where user_id=%s and isin=%s",
                (uid, isin),
            )
    return reply(request, isin=isin, watching=request.method == "PUT")


@router.put("/notifications")
def preference(request: Request, value: Consent):
    with connection() as db:
        uid = audit(db, request, "notifications." + str(value.consent))
        db.execute(
            "insert into marketprism.notification_preferences(user_id,consent) values(%s,%s) on conflict(user_id) do update set consent=excluded.consent",
            (uid, value.consent),
        )
        if not value.consent:
            revoke_notifications(db, uid)
    return reply(request, consent=value.consent)
