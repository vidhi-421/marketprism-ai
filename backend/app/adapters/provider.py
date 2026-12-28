from datetime import datetime
from os import getenv
from typing import Literal, Protocol

from fastapi import HTTPException
from pydantic import AwareDatetime, BaseModel, PositiveFloat

from app.adapters.demo import MASTER, bars
from app.config import EVENT, RECEIVED
from app.models.bar import Bar, Exchange, Interval
from app.schemas import Status
from app.services.history import daily


class Source(BaseModel):
    source: str
    source_timestamp: AwareDatetime
    received_timestamp: AwareDatetime
    data_status: Status
    disclaimer: str


class Listing(Source):
    isin: str
    exchange: Exchange
    symbol: str
    name: str
    sector: str


class Announcement(Source):
    isin: str
    url: str
    headline: str


class Action(Source):
    isin: str
    kind: Literal["split", "bonus"]
    effective: AwareDatetime
    share_factor: PositiveFloat


class Quote(Source):
    isin: str
    exchange: Exchange
    interval: Interval
    bar: Bar


class Provider(Protocol):
    def history(
        self,
        isin: str,
        exchange: Exchange,
        interval: Interval,
        start: datetime,
        end: datetime,
    ) -> list[Quote]: ...
    def listings(self, since: datetime) -> list[Listing]: ...
    def announcements(self, since: datetime) -> list[Announcement]: ...
    def actions(self, since: datetime) -> list[Action]: ...


class AuthorizedProvider(Provider, Protocol):
    license_reference: str

    def entitled(self, dataset: str) -> bool: ...


class HistoricalBackfillProvider(AuthorizedProvider, Protocol):
    """Read-only backfill interface ready for final-stage authorized provider (e.g. Upstox)."""

    max_days_per_request: int
    requests_per_second: float

    def fetch_daily_chunk(
        self,
        isin: str,
        exchange: Exchange,
        start: datetime,
        end: datetime,
    ) -> list[Quote]: ...

    def fetch_corporate_actions(
        self,
        isin: str,
        exchange: Exchange,
        start: datetime,
        end: datetime,
    ) -> list[Action]: ...


class Replay:
    def metadata(self, time):
        return dict(
            source="local synthetic fixture",
            source_timestamp=time,
            received_timestamp=time + (RECEIVED - EVENT),
            data_status="DEMO",
            disclaimer="Synthetic research fixture only.",
        )

    def history(self, isin, exchange, interval, start, end):
        latest = bars.get((isin, exchange, interval, EVENT))
        if not latest:
            return []
        return [
            Quote(
                **self.metadata(b.timestamp),
                isin=isin,
                exchange=exchange,
                interval=interval,
                bar=b,
            )
            for b in (daily(latest) if interval == "1D" else [latest])
            if start <= b.timestamp <= end
        ]

    def listings(self, since):
        return [
            Listing(
                **self.metadata(EVENT),
                isin=i,
                exchange=e,
                symbol=s,
                name=m["name"],
                sector=m["sector"],
            )
            for i, m in MASTER.items()
            for e, s in m["listings"].items()
            if since <= EVENT
        ]

    def announcements(self, since):
        return []

    def actions(self, since):
        return []


def demo_mode():
    return (
        getenv("MARKETPRISM_TEST_FIXTURES") == "true"
        and getenv("APP_ENV", "development") == "development"
        and not getenv("RENDER_EXTERNAL_HOSTNAME")
        and not getenv("SUPABASE_URL")
        and getenv("MARKET_DATA_PROVIDER", "").strip().lower() in ("", "demo")
    )


def configured() -> Provider:
    if demo_mode():
        return Replay()
    if not all(
        getenv(name, "").strip() for name in ("MARKET_DATA_API_KEY", "DATABASE_URL")
    ):
        raise HTTPException(503, "Live provider configuration incomplete")
    # No external implementation has been approved for this deployment.
    raise HTTPException(503, "Provider and permissions not verified")
