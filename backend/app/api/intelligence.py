"""Private reads only. Neither route loads ML artifacts or triggers training."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.adapters.exchanges import identity, today
from app.adapters.funds import SchemeID, read
from app.db.store import connection
from app.models.bar import Exchange
from app.services.coverage import require
from app.services.nav import metrics
from app.services.quant import VERSION
from app.services.releases import research_view

router = APIRouter(prefix="/v1")


def unavailable(request, reason):
    request.state.chat_status = "UNAVAILABLE"
    return dict(
        abstained=True,
        data_status="UNAVAILABLE",
        evidence="INSUFFICIENT_EVIDENCE",
        reason=reason,
    )


@router.get("/securities/{isin}/models")
def models(request: Request, isin: str, exchange: Exchange):
    require(request)
    try:
        series = exchange + ":" + identity(isin)
        with connection() as db:
            approved = {}
            installed = db.execute(
                "select to_regclass('marketprism_quant.releases')"
            ).fetchone()
            if installed and installed[0]:
                approved = dict(
                    db.execute(
                        "select distinct on(horizon) horizon,origin from marketprism_quant.releases where series=%s and version=%s order by horizon,id desc",
                        (series, VERSION),
                    ).fetchall()
                )
            records = db.execute(
                """select origin,horizon,dataset,report from marketprism_quant.registry
            where series=%s and version=%s and origin=(select max(day) from marketprism_coverage.daily where isin=%s and exchange=%s)
            order by horizon""",
                (series, VERSION, identity(isin), exchange),
            ).fetchall()
    except (HTTPException, ValueError):
        return unavailable(request, "Model archive unavailable")
    if not records or not 0 <= (today() - records[0][0]).days <= 3:
        return unavailable(request, "Missing or expired model run")
    records = [
        (day, h, key, research_view(r, approved.get(h) == day))
        for day, h, key, r in records
    ]
    request.state.chat_status = "HISTORICAL"
    return dict(
        data_status="HISTORICAL",
        source=records[0][3]["source"],
        source_timestamp=records[0][0],
        exchange=exchange,
        version=VERSION,
        dataset=records[0][2],
        abstained=all(r["abstained"] for _, _, _, r in records),
        models={f"{h}D": r for _, h, _, r in records},
    )


class Simulation(BaseModel, extra="forbid", allow_inf_nan=False):
    monthly: float = Field(gt=0, le=1e10, strict=True)
    goal: float | None = Field(default=None, gt=0, le=1e12, strict=True)
    lump_sum: float | None = Field(default=None, gt=0, le=1e12, strict=True)


@router.post("/mutual-funds/{scheme_id}/history")
def history(request: Request, scheme_id: SchemeID, scenario: Simulation):
    require(request)
    try:
        scheme: dict = read([scheme_id])
        if scheme["abstained"] or scheme["schemes"][0]["option"] != "growth":
            return unavailable(request, "Verified growth plan required")
        with connection() as db:
            rows = db.execute(
                "select day,payload from marketprism_quant.observations where series=%s order by day",
                ("NAV:" + scheme_id,),
            ).fetchall()
        if not rows or not 0 <= (today() - rows[-1][0]).days <= 7:
            return unavailable(request, "Missing or stale NAV")
        result = metrics(
            rows, scenario.monthly, scenario.goal, lump_sum=scenario.lump_sum
        )
    except (ValueError, ArithmeticError, HTTPException):
        return unavailable(request, "Insufficient verified NAV history")
    request.state.chat_status = "HISTORICAL"
    return dict(abstained=False, **result)
