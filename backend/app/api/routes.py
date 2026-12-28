from datetime import UTC, date, datetime
from os import getenv
from typing import Literal, cast

from fastapi import APIRouter, HTTPException, Query, Request

from app.adapters.demo import quality
from app.adapters.exchanges import IST, identity
from app.adapters.provider import demo_mode
from app.config import DISCLAIMER, EVENT, RECEIVED, VERSION
from app.db import store
from app.models.bar import Exchange, Interval
from app.schemas import Forecast
from app.services import archive, coverage
from app.services.explanations import annotate
from app.services.gate import Checks, gate
from app.services.history import daily, indicators
from app.services.research import Horizon, Locale, baseline, explain

router = APIRouter()


def reply(request, **fields):
    demo = demo_mode()
    return dict(
        request_id=request.state.id,
        data_status="DEMO" if demo else "UNAVAILABLE",
        source_status="DEMO" if demo else "UNAVAILABLE",
        source=store.SOURCE if demo else "unverified provider",
        source_timestamp=EVENT if demo else None,
        received_timestamp=RECEIVED if demo else None,
        model_version=VERSION if demo else None,
        disclaimer=DISCLAIMER if demo else "No verified market data available.",
        **fields,
    )


@router.get("/health")
def health(request: Request):
    return reply(request, status="ok")


@router.get("/ready")
def ready(request: Request):
    database = store.health()
    if not demo_mode() and database != "connected":
        raise HTTPException(503, "Database unavailable")
    if demo_mode() and issues():
        raise HTTPException(503, "Incomplete demo fixtures")
    return reply(request, status="ready", database=database)


def lookup(security_id, master=None):
    MASTER = master if master is not None else store.snapshot()[0]
    if security_id not in MASTER:
        raise HTTPException(404, "Unknown ISIN")
    return MASTER[security_id]


@router.get("/v1/securities")
def securities(
    request: Request,
    sector: str | None = None,
    exchange: Exchange | None = None,
    industry: str | None = None,
    market_cap: str | None = None,
    index: str | None = None,
    liquidity: str | None = None,
    q: str | None = Query(None, max_length=100),
    source: coverage.Directory = "demo",
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
):
    filters = (exchange, q, sector, industry, market_cap, index, liquidity)
    if source == "archive" or not demo_mode():
        return coverage.directory(request, filters=filters, limit=limit, offset=offset)
    master, _ = store.snapshot()
    items = [i for i in master.values() if coverage.matches(i, *filters)]
    return reply(
        request,
        securities=items[offset : offset + limit],
        total=len(items),
        offset=offset,
        available=True,
        delay_seconds=None,
    )


@router.get("/v1/securities/{security_id}")
def security(request: Request, security_id: str, source: coverage.Directory = "demo"):
    if source == "archive" or not demo_mode():
        return coverage.directory(request, isin=security_id.upper())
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
    source: coverage.Feed = "demo",
    start: date | None = None,
    end: date | None = None,
):
    if source == "demo" and not demo_mode():
        source = "archive"
    if source != "demo":
        if interval != "1D":
            raise HTTPException(422, "Imported coverage supports daily bars")
        return coverage.market(
            request,
            security_id.upper(),
            exchange,
            source,
            start=start,
            end=end,
            limit=limit,
        )
    if start or end:
        raise HTTPException(422, "DEMO uses a frozen window")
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
    if not demo_mode():
        return coverage.summary(request)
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
    if not demo_mode():
        return analysis(request, security_id, exchange)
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


@router.get("/v1/securities/{security_id}/research")
@router.get("/v1/securities/{security_id}/forecast")
def report(
    request: Request,
    security_id: str,
    exchange: Exchange = "NSE",
    horizon: Horizon = "1D",
    locale: Locale = "english",
):
    if not demo_mode():
        return coverage.response(
            request,
            "UNAVAILABLE",
            "No legacy forecast available",
            None,
            None,
            abstained=True,
            evidence="INSUFFICIENT_EVIDENCE",
            reason="Use the authenticated POST /v1/forecast endpoint",
            horizon=horizon,
        )
    return reply(
        request, **publish(security_id, exchange, horizon, locale, store.snapshot())
    )


def publish(security_id, exchange, horizon, locale, snapshot):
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
    return dict(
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
    if not demo_mode():
        return coverage.summary(request)
    MASTER, data = store.snapshot()
    return reply(
        request,
        security_count=len(MASTER),
        listing_count=sum(len(s["listings"]) for s in MASTER.values()),
        sectors=sorted({cast(str, s["sector"]) for s in MASTER.values()}),
        issue_count=len(issues((MASTER, data))),
    )


@router.get("/v1/monitor/database")
def database_status(request: Request):
    return reply(
        request,
        database=store.health(),
        migrations="verified" if getenv("DATABASE_URL") else "not configured",
    )


@router.get("/v1/monitor/automation")
def automation_status(request: Request):
    if not demo_mode() or not getenv("DATABASE_URL"):
        return reply(request, status="disabled", delivery_enabled=False)
    with store.connection() as db:
        row = db.execute(
            "select finished_at,summary,finished_at<now()-interval '3 minutes' from marketprism.worker_runs order by finished_at desc limit 1"
        ).fetchone()
    if not row:
        return reply(request, status="not_started", delivery_enabled=False)
    return reply(
        request,
        status="stale" if row[2] else row[1]["status"],
        last_run=row[0],
        summary=row[1],
        delivery_enabled=False,
    )


@router.get("/v1/securities/{security_id}/quote")
def quote(request: Request, security_id: str, exchange: Exchange = "NSE"):
    return coverage.market(request, security_id.upper(), exchange, "upstox", quote=True)


@router.get("/v1/securities/{security_id}/analysis")
def analysis(
    request: Request,
    security_id: str,
    exchange: Exchange,
    source: Literal["archive"] = "archive",
    as_of: date | None = None,
    replay: bool = False,
) -> dict:
    coverage.require(request)
    try:
        isin = identity(security_id)
    except ValueError:
        raise HTTPException(422, "Invalid ISIN") from None
    now = datetime.now(UTC)
    today = now.astimezone(IST).date()
    cutoff = as_of or today
    if cutoff > today:
        raise HTTPException(422, "Future session")
    with coverage.connection() as db:
        records = archive.window(db, isin, exchange, cutoff)
    if not records:
        raise HTTPException(503, "No matching master and daily archive")
    try:
        days, rows = archive.validate(records)
    except ValueError:
        raise HTTPException(503, "Invalid exchange observation") from None
    result = coverage.response(
        request,
        "HISTORICAL",
        exchange + " UDiFF EOD",
        days[-1],
        records[0][2],
        isin=isin,
        exchange=exchange,
        symbol=records[0][3],
        interval="1D",
        adjusted=False,
        sample_size=len(rows),
        generated_at=now,
        model_version=archive.MODEL,
        as_of=cutoff,
        last_close=rows[-1].close,
        simulation=replay or as_of is not None,
    )
    result.update(archive.evaluate(days, rows, cutoff, replay=replay))
    result["reliability_status"] = (
        "ABSTAINED" if result["abstained"] else "RESEARCH_ONLY"
    )
    return (
        annotate(request, "stock", result) if not replay and as_of is None else result
    )
