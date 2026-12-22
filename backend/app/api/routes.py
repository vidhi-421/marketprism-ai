from os import getenv

from fastapi import APIRouter, HTTPException, Query, Request

from app.adapters.demo import quality
from app.config import DISCLAIMER, EVENT, RECEIVED, VERSION
from app.db import store
from app.models.bar import Exchange, Interval
from app.schemas import Forecast, Research
from app.services.gate import Checks, gate
from app.services.history import daily, indicators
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
        disclaimer=DISCLAIMER,
        **fields,
    )


@router.get("/health")
def health(request: Request):
    return reply(request, status="ok")


@router.get("/ready")
def ready(request: Request):
    database = store.health()
    if issues():
        raise HTTPException(503, "Incomplete demo fixtures")
    return reply(request, status="ready", database=database)


def lookup(security_id, master=None):
    MASTER = master if master is not None else store.snapshot()[0]
    if security_id not in MASTER:
        raise HTTPException(404, "Unknown ISIN")
    return MASTER[security_id]


@router.get("/v1/securities")
def securities(
    request: Request, sector: str | None = None, exchange: Exchange | None = None
):
    MASTER, _ = store.snapshot()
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


def verified(security_id, exchange, interval, snapshot):
    master, bars = snapshot
    lookup(security_id, master)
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
    limit: int = Query(1, ge=1, le=60),
):
    return reply(
        request,
        isin=security_id,
        exchange=exchange,
        interval=interval,
        adjusted=False,
        candles=history(security_id, exchange, interval, limit),
    )


def issues(snapshot=None):
    from typing import get_args

    MASTER, bars = snapshot or store.snapshot()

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
def accuracy(request: Request, horizon: Horizon = "1D"):
    return reply(request, horizon=horizon, **store.metrics(horizon))


def history(isin, exchange, period, limit):
    snapshot = store.snapshot()
    last = verified(isin, exchange, period, snapshot)
    if period != "1D" or limit == 1:
        return [last]
    rows = daily(last)[-limit:]
    if getenv("DATABASE_URL"):
        _, data = snapshot
        actual = [data.get((isin, exchange, period, b.timestamp)) for b in rows]
        if actual != rows:
            raise HTTPException(503, "Incomplete or conflicting history")
        return actual
    return rows


@router.get("/v1/securities/{security_id}/indicators")
def technical(request: Request, security_id: str, exchange: Exchange = "NSE"):
    rows = history(security_id, exchange, "1D", 60)
    try:
        values = indicators(rows)
    except ValueError as exc:
        raise HTTPException(503, str(exc))
    return reply(
        request,
        isin=security_id,
        exchange=exchange,
        interval="1D",
        sample_size=len(rows),
        indicators=values,
    )


@router.get("/v1/securities/{security_id}/research", response_model=Research)
@router.get("/v1/securities/{security_id}/forecast", response_model=Research)
def report(
    request: Request,
    security_id: str,
    exchange: Exchange = "NSE",
    horizon: Horizon = "1D",
    locale: Locale = "english",
):
    snapshot = store.snapshot()
    try:
        bar = verified(security_id, exchange, horizon, snapshot)
    except HTTPException as exc:
        if exc.detail in ("missing", "future", "stale"):
            store.record(security_id, exchange, horizon, exc.detail, {})
        raise
    rows = [bar]
    if horizon == "1D":
        rows = daily(bar)
        if getenv("DATABASE_URL"):
            rows = [
                snapshot[1].get((security_id, exchange, horizon, b.timestamp))
                for b in rows
            ]
    state, reason = gate(rows, Checks(True, True, None, 0, demo=True))
    if state != "DEMO":
        store.record(security_id, exchange, horizon, state, {"reason": reason})
        raise HTTPException(503, reason, headers={"X-Reliability": state})
    values = Forecast.model_validate(baseline(bar)).model_dump(mode="json")
    values["reliability_status"] = state
    data = dict(
        isin=security_id,
        exchange=exchange,
        horizon=horizon,
        source=store.SOURCE,
        bar=bar.model_dump(mode="json"),
    )
    features = dict(close=bar.close, high=bar.high, low=bar.low)
    ids = dict(
        data_snapshot_id=store.fingerprint(data),
        feature_snapshot_id=store.fingerprint(features),
    )
    payload = dict(
        **values,
        **ids,
        data=data,
        features=features,
        disclaimer=DISCLAIMER,
        data_status="DEMO",
        generated_at=RECEIVED.isoformat(),
    )
    prediction_id = store.record(security_id, exchange, horizon, "issued", payload)
    return reply(
        request,
        security=lookup(security_id, snapshot[0]),
        exchange=exchange,
        horizon=horizon,
        prediction_id=prediction_id,
        **ids,
        evidence=dict(interval=horizon, bar=bar),
        explanation=explain(values, locale),
        **values,
    )


@router.get("/v1/market/overview")
def overview(request: Request):
    MASTER, data = store.snapshot()
    return reply(
        request,
        security_count=len(MASTER),
        listing_count=sum(len(s["listings"]) for s in MASTER.values()),
        sectors=sorted({s["sector"] for s in MASTER.values()}),
        issue_count=len(issues((MASTER, data))),
    )
