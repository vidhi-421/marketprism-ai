from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, PositiveFloat

from app.models.bar import Bar, Exchange
from app.services.research import Horizon

Status = Literal["DEMO", "LIVE", "DELAYED", "HISTORICAL", "UNAVAILABLE"]


class Scenario(BaseModel):
    price: PositiveFloat
    rupee_change: float
    percentage_change: float


class Forecast(BaseModel):
    current_price: PositiveFloat
    base: Scenario
    optimistic: Scenario
    pessimistic: Scenario
    probability_up: float = Field(ge=0, le=1)
    probability_down: float = Field(ge=0, le=1)
    forecast_range: tuple[PositiveFloat, PositiveFloat]
    risk_level: str
    risk_reason: str
    reliability_status: str
    method: str
    historical_performance: float | None
    rupee_change: float
    percentage_change: float


class Evidence(BaseModel):
    interval: Horizon
    bar: Bar


class Research(Forecast):
    request_id: str
    source: str
    source_timestamp: AwareDatetime
    received_timestamp: AwareDatetime
    data_status: Literal["DEMO"]
    source_status: Literal["DEMO"]
    model_version: str
    disclaimer: str
    security: dict
    exchange: Exchange
    horizon: Horizon
    evidence: Evidence
    explanation: str
    prediction_id: int | None
    feature_snapshot_id: str
    data_snapshot_id: str
