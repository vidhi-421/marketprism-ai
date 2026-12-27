"""Local, explicit self-tests. No scheduler or workflow calls this service."""

import logging
from datetime import datetime, time, timedelta
from uuid import UUID

from fastapi import HTTPException

from app.adapters import kapso
from app.adapters.whatsapp import CATEGORY_TEMPLATES, MockWhatsAppTransport
from app.api.private import private_users, revoke_notifications
from app.db.store import connection, local_demo
from app.services.notifications import (
    IST,
    NotificationPreference,
    SharedEvent,
    blocked_reason,
    fan_out_event,
)

LOG = logging.getLogger(__name__)


def _require_local():
    if not local_demo():
        raise HTTPException(403, "Sandbox requires local development PostgreSQL")


def _scope(db, uid):
    db.execute("set local role marketprism_sandbox")
    db.execute("select set_config('marketprism.uid',%s,true)", (uid,))


def _profile(db, uid):
    row = db.execute(
        """select consent,phone_verified,phone_e164,language,categories,
        quiet_start_ist,quiet_end_ist,daily_cap from marketprism.notification_profiles
        where user_id=%s for update""",
        (uid,),
    ).fetchone()
    if not row:
        return NotificationPreference(user_id=uid)
    return NotificationPreference(
        user_id=uid,
        consent=row[0],
        phone_verified=row[1],
        phone_e164=row[2],
        language=row[3],
        categories=row[4],
        quiet_start_ist=row[5],
        quiet_end_ist=row[6],
        daily_cap=row[7],
    )


def _record(db, uid, key, state, mid=None):
    return (
        db.execute(
            """insert into marketprism.kapso_events(user_id,event_key,status,message_key)
        values(%s,%s,%s,%s) on conflict do nothing returning status""",
            (uid, key, state, mid),
        ).fetchone()
        is not None
    )


def _used(db, uid, key, day):
    start = datetime.combine(day, time.min, tzinfo=IST)
    return db.execute(
        """select count(*) from marketprism.kapso_events
        where user_id=%s and status='reserved' and event_key<>%s
        and created_at >= %s and created_at < %s""",
        (uid, key, start, start + timedelta(days=1)),
    ).fetchone()[0]


def _result(state, mode):
    LOG.info("notification mode=%s status=%s", mode, state)
    return dict(
        mode=mode,
        status=state,
        delivered=state in ("read", "delivered"),
        sandbox=True,
        production_enabled=False,
    )


def dispatch(uid, event_id, category):
    transport = kapso.provider()
    mock = isinstance(transport, MockWhatsAppTransport)
    mode = "mock" if mock else "kapso"
    if not local_demo():
        if mock:
            return _result("KAPSO_LIVE_BLOCKED", mode)
        raise HTTPException(403, "Local sandbox only")
    key = kapso.fingerprint(uid + ":" + event_id)
    topic = category.replace("_", " ")
    event = SharedEvent(
        category=category,
        event_id=event_id,
        template=CATEGORY_TEMPLATES[category],
        english_body=f"MarketPrism DEMO: {topic} notification test. No market signal. Reply STOP to opt out.",
        hinglish_body=f"MarketPrism DEMO: {topic} ka test hai. Koi market signal nahi. Band karne ke liye STOP bhejein.",
    )
    # Lock the same profile that opt-out updates. Commit the unique reservation
    # before network I/O so a lost acknowledgement cannot lead to a second send.
    with connection() as db:
        _scope(db, uid)
        pref = _profile(db, uid)
        if db.execute(
            "select 1 from marketprism.kapso_events where user_id=%s and event_key=%s",
            (uid, key),
        ).fetchone():
            return _result("duplicate", mode)
        now = datetime.now(IST)
        reason = blocked_reason(pref, event, now, _used(db, uid, key, now.date()))
        if reason:
            return _result(reason, mode)
        if not _record(db, uid, key, "reserved"):
            return _result("duplicate", mode)

    with connection() as db:
        _scope(db, uid)
        current = _profile(db, uid)
        clock = datetime.now(IST)
        reason = blocked_reason(
            current, event, clock, _used(db, uid, key, clock.date())
        )
        mid = None
        if (
            reason
            or now.date() != clock.date()
            or current.phone_e164 != pref.phone_e164
            or not current.phone_e164
        ):
            state = "cancelled"
        elif isinstance(transport, MockWhatsAppTransport):
            state = fan_out_event(event, [current], transport, set(), now=clock)[0][
                "status"
            ]
        else:
            body = (
                event.hinglish_body
                if current.language == "hinglish"
                else event.english_body
            )
            state, mid = transport.send(
                recipient=current.phone_e164,
                body=body,
                key=key,
                consented=current.consent,
            )
            if state == "blocked":
                state = "cancelled"
        _record(db, uid, key, state, mid)
    return _result(state, mode)


def latest_confirmation(uid):
    """Return only a recorded terminal webhook receipt for this private user."""
    _require_local()
    with connection() as db:
        _scope(db, uid)
        return db.execute(
            """select e.status,e.created_at from marketprism.kapso_events e
            join marketprism.kapso_events a using(user_id,event_key,message_key)
            where e.user_id=%s and e.status in ('delivered','read') and a.status='accepted'
            order by e.created_at desc limit 1""",
            (uid,),
        ).fetchone()


def status(uid, event_id):
    _require_local()
    with connection() as db:
        _scope(db, uid)
        states = {
            r[0]
            for r in db.execute(
                "select status from marketprism.kapso_events where user_id=%s and event_key=%s",
                (uid, kapso.fingerprint(uid + ":" + event_id)),
            )
        }
    if not states:
        raise HTTPException(404, "Unknown sandbox event")
    # A late sent callback must not replace a terminal receipt.
    state = next(
        s
        for s in (
            "read",
            "delivered",
            "failed",
            "sent",
            "accepted",
            "unknown",
            "cancelled",
            "mock_sent",
            "reserved",
        )
        if s in states
    )
    return _result(state, "mock" if state == "mock_sent" else "kapso")


def receive(events):
    _require_local()
    # Only the existing (at most three) private profiles are eligible. Never
    # accept a tenant ID from a webhook or search outside the scoped RLS policy.
    users = sorted(str(UUID(uid)) for uid in private_users())
    with connection() as db:
        numbers = {}
        for uid in users:
            _scope(db, uid)
            profile = _profile(db, uid)
            if profile.phone_verified and profile.phone_e164:
                numbers.setdefault(profile.phone_e164, []).append(uid)
        for sender, mid, state in events:
            matches = numbers.get(sender, [])
            if len(matches) != 1:
                continue
            uid = matches[0]
            _scope(db, uid)
            if state in ("received", "revoked"):
                if _record(db, uid, "in:" + mid, state) and state == "revoked":
                    revoke_notifications(db, uid)
            else:
                row = db.execute(
                    """select event_key from marketprism.kapso_events
                    where user_id=%s and message_key=%s and status='accepted'""",
                    (uid, mid),
                ).fetchone()
                if not row:
                    continue
                _record(db, uid, row[0], state, mid)
            LOG.info("kapso webhook status=%s", state)
