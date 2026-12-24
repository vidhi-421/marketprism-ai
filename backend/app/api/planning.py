"""Authenticated read-only planning. Keep profile data out of storage and logs."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from app.adapters import funds
from app.api.chat import audit
from app.api.risk import read_guidance
from app.models.bar import Exchange
from app.services import coverage
from app.services.explanations import annotate
from app.services.planning import DISCLAIMER, RULES, Profile, assess, fit
from app.services.risk import Horizon

router = APIRouter(prefix="/v1")


def recorded(request, action, data):
    status = data["data_status"]
    request.state.chat_status = status
    audit({"request_id": request.state.id, "action": action, "data_status": status})
    if action == "planning.assessment":
        annotate(request, "readiness", data)
    elif action.startswith("funds."):
        annotate(request, "funds", data)
    return {**data, "request_id": request.state.id, "disclaimer": DISCLAIMER}


@router.get("/planning/profile")
def profile(request: Request):
    coverage.require(request)
    return recorded(
        request,
        "planning.profile",
        dict(
            data_status="SESSION_ONLY",
            profile=None,
            stored=False,
            fields=list(Profile.model_fields),
            rules=RULES,
        ),
    )


@router.post("/planning/assessment")
def assessment(request: Request, body: Profile):
    coverage.require(request)
    return recorded(
        request, "planning.assessment", dict(data_status="HYPOTHETICAL", **assess(body))
    )


@router.get("/planning/compare/{symbol}")
def compare(request: Request, symbol: str, exchange: Exchange, horizon: Horizon = "1D"):
    coverage.require(request)
    empty = dict(
        source="Imported coverage",
        source_timestamp=None,
        data_status="UNAVAILABLE",
        abstained=True,
        exchange=exchange,
        suitability=fit(None),
        reason="No unique verified listing",
    )
    try:
        with coverage.connection() as db:
            results = db.execute(
                """select isin,symbol,name from marketprism_coverage.listings
                where exchange=%s and (isin=%s or upper(symbol)=%s or code=%s) limit 2""",
                (exchange, symbol.upper(), symbol.upper(), symbol),
            ).fetchall()
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        results = []
    if len(results) != 1:
        return recorded(request, "planning.compare", empty)
    isin, ticker, name = results[0]
    risk = read_guidance(request, isin, exchange, horizon)
    level = {"Low risk": 2, "Medium risk": 4, "High risk": 6}.get(risk.risk_level)
    return recorded(
        request,
        "planning.compare",
        dict(
            data_status=risk.data_status,
            source=risk.source,
            source_timestamp=risk.source_timestamp,
            exchange=exchange,
            symbol=ticker,
            name=name,
            isin=isin,
            abstained=risk.abstained,
            suitability=fit(None if risk.abstained else level),
            risk=risk,
        ),
    )


class Selection(BaseModel, extra="forbid"):
    scheme_ids: list[funds.SchemeID] = Field(min_length=2, max_length=4)

    @model_validator(mode="after")
    def distinct(self):
        if len(set(self.scheme_ids)) != len(self.scheme_ids):
            raise ValueError("Use distinct scheme IDs")
        return self


@router.get("/mutual-funds")
def directory(request: Request):
    coverage.require(request)
    return recorded(request, "funds.list", funds.read())


@router.get("/mutual-funds/{scheme_id}")
def scheme(request: Request, scheme_id: funds.SchemeID):
    coverage.require(request)
    return recorded(request, "funds.detail", funds.read([scheme_id]))


@router.post("/mutual-funds/compare")
def compare_funds(request: Request, body: Selection):
    coverage.require(request)
    return recorded(request, "funds.compare", funds.read(body.scheme_ids))
