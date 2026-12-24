"""Private read-only risk views. No scenario fields are written or logged."""

from datetime import date

from fastapi import APIRouter, HTTPException, Request

from app.adapters import demo
from app.api.routes import analysis
from app.models.bar import Exchange
from app.services import coverage
from app.services.risk import Guidance, Horizon, Scenario, guidance

router = APIRouter()
PATH = "/v1/securities/{isin}/risk-guidance"


def calculate(
    request: Request,
    isin: str,
    exchange: Exchange,
    horizon: Horizon,
    as_of: date | None,
    inputs: Scenario | None,
):
    result = Guidance(
        request_id=request.state.id,
        isin=isin.upper(),
        exchange=exchange,
        horizon=horizon,
        as_of=as_of,
        source="Imported coverage",
        data_status="UNAVAILABLE",
    )
    data = {}
    if isin.upper() == demo.ISIN:
        result.data_status = "DEMO"
        result.source = "Synthetic directory"
    else:
        coverage.require(request)
        try:
            data = analysis(request, isin, exchange, as_of=as_of, replay=True)
        except HTTPException as exc:
            if exc.status_code != 503:
                raise
        if data:
            result.data_status = data["data_status"]
            result.source = data["source"]
            result.source_timestamp = data["source_timestamp"]
            result.received_timestamp = data["received_timestamp"]
            result.model_version = data["model_version"]
            result.freshness_days = (data["as_of"] - data["source_timestamp"]).days
    request.state.chat_status = result.data_status
    return guidance(result, data, inputs)


@router.get(PATH)
def read_guidance(
    request: Request,
    isin: str,
    exchange: Exchange,
    horizon: Horizon = "1D",
    as_of: date | None = None,
) -> Guidance:
    return calculate(request, isin, exchange, horizon, as_of, None)


@router.post(PATH)
def simulate_guidance(request: Request, isin: str, inputs: Scenario) -> Guidance:
    return calculate(
        request, isin, inputs.exchange, inputs.horizon, inputs.as_of, inputs
    )
