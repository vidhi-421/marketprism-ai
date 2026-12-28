"""Authenticated local notification rehearsal. No network or delivery reservation."""

from datetime import datetime
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from app.adapters.exchanges import IST
from app.adapters.whatsapp import CATEGORY_TEMPLATES, MockWhatsAppTransport
from app.api import analyzer, desk, desk_chat, private
from app.db.store import connection
from app.models.bar import Exchange
from app.services import sandbox
from app.services.coverage import require
from app.services.notifications import SharedEvent, blocked_reason, fan_out_event
from app.services.quant import digest


class Preview(BaseModel, extra="forbid"):
    kind: Literal[
        "morning_summary", "evening_summary", "weekly_report", "price", "risk", "change"
    ]
    exchange: Exchange = "NSE"
    isin: str | None = Field(default=None, pattern=r"^IN[A-Z0-9]{9}[0-9]$")
    horizon: desk_chat.Horizon = "5D"
    level: float | None = Field(default=None, gt=0, allow_inf_nan=False)


def breadth(venue, weekly, now):
    day = now.date()
    with connection() as db:
        db.execute("set transaction isolation level repeatable read read only")
        dates = [
            r[0]
            for r in db.execute(
                """select distinct day from marketprism_coverage.daily where exchange=%s and received<=%s and day<=%s order by day desc limit 12""",
                (venue, now, day),
            )
        ]
        if len(dates) < 2 or (day - dates[0]).days > 3:
            return None
        current = dates[0]
        prior = next(
            (d for d in dates[1:] if not weekly or (current - d).days >= 7), None
        )
        if not prior or (current - prior).days > (10 if weekly else 5):
            return None
        summary, moves = analyzer.period_moves(db, venue, current, prior, now, day)
        return summary if moves else None


def compose(request, spec: Preview, now, hi):
    venue = spec.exchange
    kind = spec.kind
    label = kind
    isin = spec.isin
    if kind in ("price", "change", "risk"):
        if not isin:
            raise HTTPException(422, "Stock required")
        label = "forecast_revision" if kind == "change" else "watchlist"
        if kind == "price":
            if spec.level is None:
                raise HTTPException(422, "Level required")
            data = desk.alert(request, isin, venue, spec.level)
            if data["abstained"] or not data["crossing"]:
                return None
            above = data["crossing"] == "above"
            body = (
                (
                    f"INR {spec.level} ke "
                    + ("upar" if above else "neeche")
                    + " close hua."
                )
                if hi
                else f"Close crossed {data['crossing']} INR {spec.level}."
            )
        else:
            ctx = desk_chat.Context(symbol=isin, exchange=venue, horizon=spec.horizon)
            data: dict = dict(
                intent=kind,
                exchange=venue,
                horizon=spec.horizon,
                symbols=[isin],
                source=venue + " archive",
            )
            if (
                desk_chat.resolve(request, data, None, hi, ctx, "")
                or data.get("isin") != isin
            ):
                return None
            if kind == "risk" and data["risks"].get("level") != "High risk":
                return None
            body = data["answer"]
        if data["data_status"] != "HISTORICAL":
            return None
        stamp = data["source_timestamp"]
        source = data["source"]
    else:
        if isin or spec.level is not None:
            raise HTTPException(422, "Market scope required")
        summary = breadth(venue, kind == "weekly_report", now)
        if not summary:
            return None
        stamp = summary["day"]
        source = venue + " UDiFF EOD"
        a, d, u, x = (
            summary[k] for k in ("advances", "declines", "unchanged", "excluded")
        )
        body = f"{summary['prior']} → {stamp} · " + (
            f"{a} badhe, {d} gire, {u} same, {x} bahar."
            if hi
            else f"{a} advanced, {d} declined, {u} unchanged, {x} excluded."
        )
    key = digest(
        [
            kind,
            venue,
            isin,
            stamp,
            spec.level if kind == "price" else None,
            spec.horizon if kind in ("risk", "change") else None,
        ]
    )
    body = f"HISTORICAL · {source} · {stamp} · {isin or venue} · {body}"
    return (
        key,
        label,
        body[:740] + (" Band karne ke liye STOP." if hi else " Reply STOP to opt out."),
    )


def preview(request: Request, spec: Preview):
    return _process(request, spec, record=False)


def process_mock(request: Request, spec: Preview):
    """Local rehearsal only. Never select a configured external transport."""
    return _process(request, spec, record=True)


def _process(request, spec, *, record):
    require(request)
    sandbox._require_local()
    uid = request.state.uid
    now = datetime.now(IST)
    flags = dict(
        delivery_enabled=False,
        whatsapp_enabled=False,
        sent=False,
        mode="mock" if record else "preview",
    )
    with connection() as db:
        sandbox._scope(db, uid)
        pref = sandbox._profile(db, uid)
        if not pref.consent or not pref.phone_verified or not pref.phone_e164:
            return dict(**flags, status="blocked_recipient")
        used = sandbox._used(db, uid, "", now.date())
    hi = pref.language == "hinglish"
    if spec.isin:
        watch = private.watchlist(request)["items"]
        if not isinstance(watch, list):
            return dict(**flags, status="skipped_watchlist")
        pref.watchlist_isins = watch
        if spec.isin not in pref.watchlist_isins:
            return dict(**flags, status="skipped_watchlist")
    result = compose(request, spec, now, hi)
    if not result:
        return dict(**flags, status="no_eligible_event")
    key, label, body = result
    event = SharedEvent(
        event_id=key,
        category=label,
        template=CATEGORY_TEMPLATES[label],
        isin=spec.isin,
        english_body=body if not hi else "Unavailable",
        hinglish_body=body if hi else "Unavailable",
    )
    reason = blocked_reason(pref, event, now, used)
    if reason:
        return dict(**flags, status=reason)
    if record:
        return dict(**flags, **_record_mock(request, event, pref))
    return dict(
        **flags,
        status="preview_only",
        template=event.template,
        language=pref.language,
        category=label,
        body=body,
        idempotency_key=digest([uid, key]),
    )


def _record_mock(request, event, original):
    # Composition can take time. Lock and recheck consent, scope and cap before
    # committing the mock result. No external side effects within this transaction.
    uid = request.state.uid
    key = digest([uid, event.event_id])
    with connection() as db:
        sandbox._scope(db, uid)
        current = sandbox._profile(db, uid)
        if (current.language, current.phone_e164) != (
            original.language,
            original.phone_e164,
        ):
            return dict(status="recipient_changed")
        if event.isin:
            current.watchlist_isins = private.watchlist(request)["items"]
            if event.isin not in current.watchlist_isins:
                return dict(status="skipped_watchlist")
        now = datetime.now(IST)
        reason = blocked_reason(
            current, event, now, sandbox._used(db, uid, key, now.date())
        )
        if reason:
            return dict(status=reason)
        if not sandbox._record(db, uid, key, "reserved"):
            return dict(status="duplicate", idempotency_key=key)
        result = fan_out_event(
            event, [current], MockWhatsAppTransport(), set(), now=now
        )[0]
        state = "mock_sent" if result["status"] == "mock_sent" else "failed"
        sandbox._record(db, uid, key, state)
        return dict(
            status=state,
            idempotency_key=key,
            template=event.template,
            language=current.language,
        )
