"""Authenticated reads of frozen point-in-time predictions. No artifact loading."""

import re
from datetime import date, timedelta
from math import isclose, isfinite
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from app.adapters.exchanges import IST, identity, today
from app.db.store import connection
from app.models.bar import Exchange
from app.services.coverage import require
from app.services.forecast_view import build_forecast_card
from app.services.quant import VERSION
from app.services.releases import eligible

router = APIRouter(prefix="/v1")


class ForecastRequest(BaseModel, extra="forbid", str_strip_whitespace=True):
    exchange: Exchange = "NSE"
    symbol: str | None = Field(
        default=None, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9&._-]{0,39}$"
    )
    isin: str | None = Field(default=None, min_length=12, max_length=12)
    horizon: Literal["1D", "5D", "20D", "60D"]

    @model_validator(mode="after")
    def identifier(self):
        if (self.isin is None) == (self.symbol is None):
            raise ValueError("Supply exactly one identifier")
        if self.isin:
            self.isin = identity(self.isin)
        if self.symbol:
            self.symbol = self.symbol.upper()
        return self


def snapshot(db, query: ForecastRequest):
    # Pick the last release BEFORE joining the registry. A rollback to NULL
    # must never fall through to a previously promoted origin.
    return db.execute(
        """
        with instrument as (
            select %s::text as isin, %s::text as exchange, %s::text as symbol
        ), resolved as (
            select coalesce(i.isin,l.isin) as isin,i.exchange,i.symbol
            from instrument i left join marketprism_coverage.listings l
              on l.exchange=i.exchange and l.symbol=i.symbol
        )
        select r.isin,m.origin,m.created,m.report,m.dataset,m.artifact_sha,
               d.day,d.symbol,d.prices->>'close',d.received
        from resolved r
        join lateral (
            select series,horizon,version,origin from marketprism_quant.releases
            where series=r.exchange||':'||r.isin and horizon=%s and version=%s
            order by id desc limit 1
        ) active on true
        join marketprism_quant.registry m using(series,horizon,version,origin)
        left join lateral (
            select day,symbol,prices,received from marketprism_coverage.daily
            where exchange=r.exchange and isin=r.isin order by day desc limit 1
        ) d on true
    """,
        (query.isin, query.exchange, query.symbol, int(query.horizon[:-1]), VERSION),
    ).fetchone()


def withheld(query: ForecastRequest, reason, status="UNAVAILABLE", stamp=None):
    return dict(
        exchange=query.exchange,
        horizon=query.horizon,
        abstained=True,
        evidence="INSUFFICIENT_EVIDENCE",
        reason=reason,
        abstention_reasons=[reason],
        data_status=status,
        source_timestamp=stamp,
        model_version=VERSION,
    )


def render(query: ForecastRequest, row, as_of: date):
    if not row:
        return withheld(query, "no_active_promotion")
    isin, origin, created, report, dataset, artifact, day, symbol, close, received = row
    age = (as_of - origin).days
    if age < 0:
        return withheld(query, "future_observation")
    if age > 3 or day != origin:
        return withheld(query, "forecast_expired", "STALE", origin)
    if query.symbol and query.symbol != symbol:
        return withheld(query, "symbol_mismatch")
    if (
        not origin <= created.astimezone(IST).date() <= as_of
        or received > created
        or not all(re.fullmatch("[0-9a-f]{64}", v or "") for v in (dataset, artifact))
    ):
        return withheld(query, "unverified_snapshot")
    # Only the existing EOD worker emits implicit HISTORICAL status.
    source = query.exchange + " EOD + verified factors"
    status = report.get("data_status", "HISTORICAL")
    if status not in ("HISTORICAL", "DEMO", "RESEARCH_ONLY", "LIVE", "DELAYED"):
        return withheld(query, "unverified_status")
    if status == "LIVE":
        # An EOD row has no live entitlement. Retain the claim for diagnostics only.
        return dict(withheld(query, "unverified_source"), reported_data_status=status)
    if report.get("source") != source:
        return withheld(query, "unverified_source")
    if report.get("expires") != (origin + timedelta(days=3)).isoformat():
        return withheld(query, "invalid_expiry")
    if report.get("horizon") != int(query.horizon[:-1]) or not eligible(report, None):
        return withheld(query, "release_evidence_failed", status, origin)
    lo, hi = report["interval90"]
    price = float(close)
    p = report["probability_up"]
    if (
        not isfinite(price)
        or price <= 0
        or not -1 <= lo <= report["expected_return"] <= hi
        or not isfinite(hi)
        or lo >= hi
        or not isclose(report["downside"], max(0, -lo))
        or not isclose(report["confidence"], max(p, 1 - p))
    ):
        return withheld(query, "inconsistent_forecast")
    card = build_forecast_card(
        isin=identity(isin),
        exchange=query.exchange,
        horizon=query.horizon,
        reference_price=price,
        prediction_timestamp=origin,
        data_status=status,
        model_version=VERSION,
        model_report=report,
        freshness_days=age,
    )
    return dict(
        **card,
        evidence=report["evidence"],
        source=source,
        source_timestamp=origin,
        received_timestamp=received,
        generated_at=created,
        symbol=symbol,
        expected_return=report["expected_return"],
    )


@router.post("/forecast")
def forecast(request: Request, query: ForecastRequest):
    require(request)
    try:
        with connection() as db:
            db.execute("set transaction read only")
            row = snapshot(db, query)
        result = render(query, row, today())
    except (
        HTTPException,
        KeyError,
        TypeError,
        ValueError,
        OverflowError,
        AttributeError,
    ):
        result = withheld(query, "snapshot_unavailable")
    request.state.chat_status = result["data_status"]
    return result
