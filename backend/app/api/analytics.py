"""Read-only Phase 3 quantitative analytics, target-arrival, and forecast-card routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.adapters.exchanges import IST, identity
from app.adapters.provider import demo_mode
from app.api.routes import history, reply
from app.db.store import connection
from app.models.bar import Exchange
from app.services import archive, coverage
from app.services.analytics import compute_quant_suite, target_arrival_analysis
from app.services.forecast_view import build_forecast_card
from app.services.quant import VERSION
from app.services.releases import research_view

router = APIRouter(prefix="/v1/securities")
CardHorizon = Literal["1D", "5D", "20D", "60D"]


class TargetArrivalRequest(BaseModel, extra="forbid", allow_inf_nan=False):
    exchange: Exchange = "NSE"
    source: Literal["demo", "archive"] = "demo"
    target_price: float = Field(gt=0, le=1e9, strict=True)
    horizon_days: int = Field(default=20, ge=1, le=252, strict=True)
    seed: int = Field(default=421, ge=0, le=1_000_000, strict=True)


def _load_bars(request: Request, isin: str, exchange: Exchange, source: str):
    if source == "demo" and demo_mode():
        bars = history(isin, exchange, "1D", 60)
        last = bars[-1] if bars else None
        if last is None:
            raise HTTPException(503, "Missing demo observation")
        return "DEMO", last.timestamp, bars
    coverage.require(request)
    try:
        clean_isin = identity(isin)
    except ValueError:
        raise HTTPException(422, "Invalid ISIN") from None
    today = datetime.now(UTC).astimezone(IST).date()
    with coverage.connection() as db:
        records = archive.window(db, clean_isin, exchange, today)
    if not records:
        raise HTTPException(503, "No matching master and daily archive")
    try:
        days, rows = archive.validate(records)
    except ValueError:
        raise HTTPException(503, "Invalid exchange observation") from None
    if not 0 <= (today - days[-1]).days <= 3:
        raise HTTPException(503, "Expired or future archive observation")
    return "HISTORICAL", days[-1], rows


def _safe_fields(payload: dict) -> dict:
    return {k: v for k, v in payload.items() if k not in {"disclaimer", "data_status"}}


@router.get("/{security_id}/quant-analytics")
def quant_analytics(
    request: Request,
    security_id: str,
    exchange: Exchange = "NSE",
    source: Literal["demo", "archive"] = "demo",
):
    status, stamp, bars = _load_bars(request, security_id, exchange, source)
    suite = compute_quant_suite(bars)
    if status == "DEMO":
        return reply(
            request,
            isin=security_id,
            exchange=exchange,
            **_safe_fields(suite),
        )
    return coverage.response(
        request,
        status,
        exchange + " UDiFF EOD",
        stamp,
        datetime.now(UTC),
        isin=security_id.upper(),
        exchange=exchange,
        **_safe_fields(suite),
    )


@router.post("/{security_id}/target-arrival")
def target_arrival(request: Request, security_id: str, body: TargetArrivalRequest):
    status, stamp, bars = _load_bars(request, security_id, body.exchange, body.source)
    analysis = target_arrival_analysis(
        bars, body.target_price, body.horizon_days, seed=body.seed
    )
    if status == "DEMO":
        return reply(
            request,
            isin=security_id,
            exchange=body.exchange,
            **_safe_fields(analysis),
        )
    return coverage.response(
        request,
        status,
        body.exchange + " UDiFF EOD",
        stamp,
        datetime.now(UTC),
        isin=security_id.upper(),
        exchange=body.exchange,
        **_safe_fields(analysis),
    )


@router.get("/{security_id}/forecast-card")
def forecast_card(
    request: Request,
    security_id: str,
    exchange: Exchange = "NSE",
    horizon: CardHorizon = "1D",
    source: Literal["demo", "archive"] = "demo",
):
    if source == "demo" and demo_mode():
        bars = history(security_id, exchange, "1D", 60)
        last = bars[-1] if bars else None
        if last is None:
            raise HTTPException(503, "Missing demo observation")
        card = build_forecast_card(
            isin=security_id,
            exchange=exchange,
            horizon=horizon,
            reference_price=last.close,
            prediction_timestamp=last.timestamp,
            data_status="DEMO",
            model_version="demo-persistence-v3",
            technical_forecast=dict(
                abstained=True, reason="demo_only_no_trained_model"
            ),
            freshness_days=0,
        )
        return reply(
            request,
            **_safe_fields({k: v for k, v in card.items() if k != "model_version"}),
        )

    coverage.require(request)
    try:
        clean_isin = identity(security_id)
    except ValueError:
        raise HTTPException(422, "Invalid ISIN") from None
    today = datetime.now(UTC).astimezone(IST).date()
    h_int = int(horizon[:-1])
    with coverage.connection() as db:
        records = archive.window(db, clean_isin, exchange, today)
    if not records:
        return coverage.response(
            request,
            "UNAVAILABLE",
            exchange + " UDiFF EOD",
            None,
            None,
            **_safe_fields(
                build_forecast_card(
                    isin=clean_isin,
                    exchange=exchange,
                    horizon=horizon,
                    reference_price=None,
                    prediction_timestamp=None,
                    data_status="UNAVAILABLE",
                )
            ),
        )
    try:
        days, rows = archive.validate(records)
    except ValueError:
        raise HTTPException(503, "Invalid exchange observation") from None
    freshness = (today - days[-1]).days
    if not 0 <= freshness <= 3:
        return coverage.response(
            request,
            "STALE" if freshness > 3 else "UNAVAILABLE",
            exchange + " UDiFF EOD",
            days[-1],
            datetime.now(UTC),
            **_safe_fields(
                build_forecast_card(
                    isin=clean_isin,
                    exchange=exchange,
                    horizon=horizon,
                    reference_price=None,
                    prediction_timestamp=days[-1],
                    data_status="UNAVAILABLE",
                    freshness_days=freshness,
                )
            ),
        )
    model_report = None
    dataset_version = None
    model_version = None
    series = f"{exchange}:{clean_isin}"
    try:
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
            row = db.execute(
                """select origin,dataset,report from marketprism_quant.registry
                where series=%s and version=%s and horizon=%s and origin=%s""",
                (series, VERSION, h_int, days[-1]),
            ).fetchone()
            if row:
                origin, dataset_version, raw = row
                model_report = research_view(raw, approved.get(h_int) == origin)
                model_version = VERSION
    except HTTPException:
        model_report = None

    tech = None
    if model_report is None and h_int in (1, 5, 20):
        ev = archive.evaluate(days, rows, today)
        forecasts = ev.get("forecasts")
        if isinstance(forecasts, dict):
            tech = forecasts.get(horizon)

    card = build_forecast_card(
        isin=clean_isin,
        exchange=exchange,
        horizon=horizon,
        reference_price=rows[-1].close,
        prediction_timestamp=days[-1],
        data_status="HISTORICAL",
        model_version=model_version or archive.MODEL,
        dataset_version=dataset_version,
        model_report=model_report,
        technical_forecast=tech,
        freshness_days=freshness,
    )
    return coverage.response(
        request,
        "HISTORICAL",
        exchange + " UDiFF EOD",
        days[-1],
        datetime.now(UTC),
        **_safe_fields(card),
    )
