from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.api.private import audit
from app.api.routes import reply
from app.db.store import connection

router = APIRouter(prefix="/v1/hooks")


class Event(BaseModel, extra="forbid"):
    event_id: UUID


@router.post("/morning-market-summary")
@router.post("/evening-market-summary")
@router.post("/watchlist-event")
@router.post("/forecast-update")
@router.post("/news-event")
@router.post("/prediction-evaluation-completed")
def receive(request: Request, event: Event):
    kind = request.url.path.rsplit("/", 1)[1]
    with connection() as db:
        uid = audit(db, request, kind)
        consent = db.execute(
            "select consent from marketprism.notification_preferences where user_id=%s for update",
            (uid,),
        ).fetchone()
        status = "dry_run" if consent and consent[0] else "blocked"
        inserted = db.execute(
            "insert into marketprism.delivery_events(user_id,event_id,kind,status,cost) values(%s,%s,%s,%s,0) on conflict do nothing returning status",
            (uid, event.event_id, kind, status),
        ).fetchone()
    if status == "blocked":
        raise HTTPException(403, "Consent required")
    return reply(
        request,
        event_id=event.event_id,
        event=kind,
        status=status if inserted else "duplicate",
        sent=False,
        spend_limit=0,
        cost=0,
    )
