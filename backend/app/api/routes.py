from fastapi import APIRouter, HTTPException, Request

from app.adapters.demo import MASTER, bars, quality
from app.config import EVENT, RECEIVED, VERSION
from app.models.bar import Exchange, Interval
from app.services.research import Horizon, Locale, baseline, explain

router = APIRouter()


def reply(request, **fields):
    return dict(
        request_id=request.state.id,
        data_status="DEMO",
        source_status="DEMO",
        source="local synthetic fixture",
        source_timestamp=EVENT,
        received_timestamp=RECEIVED,
        model_version=VERSION,
        disclaimer="Illustrative demo only. No guaranteed returns. Not investment advice.",
        **fields,
    )


@router.get("/health")
def health(request: Request):
    return reply(request, status="ok")


@router.get("/ready")
def ready(request: Request):
    if issues():
        raise HTTPException(503, "Incomplete demo fixtures")
    return reply(request, status="ready")


def lookup(security_id):
    if security_id not in MASTER:
        raise HTTPException(404, "Unknown ISIN")
    return MASTER[security_id]


@router.get("/v1/securities")
def securities(
    request: Request, sector: str | None = None, exchange: Exchange | None = None
):
    return reply(
        request,
        securities=[
            s
            for s in MASTER.values()
            if (not sector or s["sector"] == sector)
            and (not exchange or exchange in s["listings"])
        ],
    )


@router.get("/v1/securities/{security_id}")
def security(request: Request, security_id: str):
    return reply(request, security=lookup(security_id))


def verified(security_id, exchange, interval):
    lookup(security_id)
    bar = bars.get((security_id, exchange, interval, EVENT))
    state = quality(bar)
    if state != "ok":
        raise HTTPException(503, state)
    return bar


@router.get("/v1/securities/{security_id}/candles")
def candles(
    request: Request,
    security_id: str,
    interval: Interval = "1D",
    exchange: Exchange = "NSE",
):
    return reply(
        request,
        isin=security_id,
        exchange=exchange,
        interval=interval,
        adjusted=False,
        candles=[verified(security_id, exchange, interval)],
    )


def issues():
    from typing import get_args

    return [
        {"isin": isin, "exchange": venue, "interval": period, "reason": reason}
        for isin, item in MASTER.items()
        for venue in item["listings"]
        for period in get_args(Interval)
        if (reason := quality(bars.get((isin, venue, period, EVENT)))) != "ok"
    ]


@router.get("/v1/reliability/status")
def reliability(request: Request):
    failures = issues()
    return reply(
        request,
        issues=failures,
        abstained=bool(failures),
        status="degraded" if failures else "ok",
        clock="frozen demo replay",
        provider_connected=False,
    )


@router.get("/v1/accuracy")
def accuracy(request: Request):
    return reply(
        request,
        abstained=True,
        reason="No evaluated outcomes",
        sample_size=0,
        accuracy=None,
    )


@router.get("/v1/securities/{security_id}/research")
@router.get("/v1/securities/{security_id}/forecast")
def report(
    request: Request,
    security_id: str,
    exchange: Exchange = "NSE",
    horizon: Horizon = "1D",
    locale: Locale = "english",
):
    bar = verified(security_id, exchange, horizon)
    values = baseline(bar)
    return reply(
        request,
        security=lookup(security_id),
        exchange=exchange,
        horizon=horizon,
        evidence=dict(interval=horizon, bar=bar),
        explanation=explain(values, locale),
        **values,
    )
