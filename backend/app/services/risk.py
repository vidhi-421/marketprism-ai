"""Educational research only. All rates are unit fractions, amounts are INR."""

from datetime import date, datetime
from decimal import ROUND_DOWN, Decimal
from math import isfinite
from statistics import fmean
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.bar import Exchange
from app.services.explanations import Note
from app.services.technical import MIN_CONFIDENCE

Horizon = Literal["1D", "5D", "20D"]
Fraction = Literal["quarter", "half"]
CAP = 0.05
MIN_SAMPLE = 30
SHORT_HISTORY = "Kelly sizing unavailable: insufficient verified historical outcomes."
DISCLAIMER = "Educational risk guidance only. Not personalised investment advice."


class Scenario(BaseModel, extra="forbid", allow_inf_nan=False):
    exchange: Exchange
    horizon: Horizon = "1D"
    as_of: date | None = None
    capital: float = Field(strict=True, ge=0.01, le=1e13)
    allocation: float | None = Field(default=None, strict=True, ge=0.01)
    sector_exposure: float | None = Field(default=None, strict=True, ge=0, le=1)
    fraction: Fraction = "quarter"
    loss_budget: float = Field(default=0.01, strict=True, gt=0, le=1)

    @model_validator(mode="after")
    def check_amounts(self):
        if (self.allocation or 0) / self.capital + (self.sector_exposure or 0) > 1:
            raise ValueError("Scenario exceeds capital")
        return self


class Evidence(BaseModel, allow_inf_nan=False):
    outcomes: int = Field(ge=MIN_SAMPLE)
    win_probability: float = Field(gt=0, lt=1)
    average_win: float = Field(gt=0)
    average_loss: float = Field(gt=0, lt=1)


class Sizing(BaseModel):
    fraction: Fraction
    allocation_min: float = 0
    allocation_max: float
    allocation_max_inr: float | None
    hard_cap: float = CAP
    loss_budget: float
    maximum_acceptable_loss_inr: float | None


class Impact(BaseModel):
    decline: float
    loss_inr: float
    portfolio_loss: float


class Simulation(BaseModel):
    hypothetical: Literal[True] = True
    declines: list[Impact]
    stress: list[Impact]
    at_stop: Impact | None
    sector_after: float | None
    concentration_warning: bool | None


class Guidance(BaseModel, allow_inf_nan=False):
    explanation: Note | None = Field(default=None, exclude_if=lambda v: v is None)
    request_id: str
    isin: str
    exchange: Exchange
    horizon: Horizon
    as_of: date | None = None
    source: str
    source_timestamp: date | None = None
    received_timestamp: datetime | None = None
    data_status: Literal["HISTORICAL", "DEMO", "UNAVAILABLE"]
    freshness_days: int | None = None
    model_version: str | None = None
    direction: Literal["up", "down"] | None = None
    confidence: float | None = None
    outcomes: int = 0
    evidence: Evidence | None = None
    abstained: bool = True
    reason: str | None = None
    risk_level: Literal[
        "Low risk", "Medium risk", "High risk", "Insufficient evidence"
    ] = "Insufficient evidence"
    stop_loss_reference: float | None = None
    estimated_downside: float | None = None
    reward_per_risk: float | None = None
    kelly: Sizing | None = None
    kelly_message: str | None = SHORT_HISTORY
    scenario: Simulation | None = None
    english: str = "Evidence is insufficient. No allocation range is available."
    hinglish: str = "Kaafi verified data nahi hai. Allocation range uplabdh nahi hai."
    disclaimer: str = DISCLAIMER


def fractional_kelly(
    evidence: Evidence, fraction: Fraction, downside: float, loss_budget: float
) -> float:
    if not 0 < downside < 1 or not 0 < loss_budget <= 1:
        raise ValueError("Invalid downside or loss budget")
    p = evidence.win_probability
    full = p / evidence.average_loss - (1 - p) / evidence.average_win
    multiple = {"quarter": 0.25, "half": 0.5}[fraction]
    return max(0, min(CAP, full * multiple, loss_budget / downside))


def capped_amount(capital: float, fraction: float) -> float:
    """A displayed ceiling must never round above the actual limit."""
    amount = Decimal(str(capital)) * Decimal(str(fraction))
    return float(amount.quantize(Decimal("0.01"), rounding=ROUND_DOWN))


def simulate(inputs: Scenario, downside: float | None) -> Simulation | None:
    amount = inputs.allocation
    if amount is None:
        return None
    return simulate_amount(inputs.capital, amount, inputs.sector_exposure, downside)


def simulate_amount(
    capital: float, amount: float, sector: float | None, downside: float | None
) -> Simulation:

    def impact(move: float):
        loss = amount * move
        return Impact(
            decline=move, loss_inr=round(loss, 2), portfolio_loss=loss / capital
        )

    after = sector + amount / capital if sector is not None else None
    return Simulation(
        declines=[impact(move) for move in (0.01, 0.03, 0.05, 0.10)],
        stress=[impact(move) for move in (0.15, 0.20, 0.30, 0.50)],
        at_stop=impact(downside) if downside else None,
        sector_after=after,
        concentration_warning=after > 0.25 if after is not None else None,
    )


def guidance(result: Guidance, data: dict, inputs: Scenario | None) -> Guidance:
    if inputs:
        result.scenario = simulate(inputs, None)
    forecast = data.get("forecasts", {}).get(result.horizon)
    if (
        result.data_status != "HISTORICAL"
        or result.source_timestamp is None
        or not result.received_timestamp
    ):
        result.reason = "unverified_data"
        return result
    if result.freshness_days is None or not 0 <= result.freshness_days <= 3:
        result.reason = "stale_archive"
        return result
    if not forecast or data.get("abstained") or forecast["abstained"]:
        result.reason = (
            data.get("reason")
            or (forecast or {}).get("reason")
            or "unavailable_forecast"
        )
        return result
    score = forecast.get("confidence")
    direction = forecast.get("direction")
    if (
        score is None
        or not MIN_CONFIDENCE <= score <= 1
        or direction not in ("up", "down")
    ):
        result.reason = "low_confidence"
        return result
    result.confidence = score
    result.direction = direction
    # Count non-flat close-to-close changes, never directional hit scores.
    changes = []
    origins = set()
    previous_target = None
    for row in sorted(forecast["history"], key=lambda r: r["origin"]):
        if row["direction"] != direction:
            continue
        origin = row["origin"]
        a, b = row["origin_close"], row["observed_close"]
        if (
            origin in origins
            or not origin < row["target"] <= result.source_timestamp
            or not (0 < a and 0 < b and isfinite(a) and isfinite(b) and isfinite(b / a))
        ):
            result.reason = "invalid_history"
            return result
        origins.add(origin)
        if previous_target and origin < previous_target:
            continue
        previous_target = row["target"]
        if a != b:
            changes.append((b - a) / a)
    result.outcomes = len(changes)
    gains = [r for r in changes if r > 0]
    losses = [-r for r in changes if r < 0]
    if len(changes) < MIN_SAMPLE or not gains or not losses:
        result.reason = (
            "insufficient_outcomes"
            if len(changes) < MIN_SAMPLE
            else "missing_gain_or_loss"
        )
        return result
    close = data["last_close"]
    distance = 2 * data["indicators"]["atr14"]
    if not 0 < distance < close or not isfinite(close):
        result.reason = "invalid_volatility"
        return result
    downside = distance / close
    evidence = Evidence(
        outcomes=len(changes),
        win_probability=len(gains) / len(changes),
        average_win=fmean(gains),
        average_loss=fmean(losses),
    )
    result.evidence = evidence
    result.stop_loss_reference = close - distance
    result.estimated_downside = downside
    result.reward_per_risk = evidence.average_win / downside
    result.risk_level = (
        "High risk"
        if downside >= 0.08
        else "Medium risk"
        if downside >= 0.04
        else "Low risk"
    )
    result.abstained = False
    result.kelly_message = None
    budget = inputs.loss_budget if inputs else 0.01
    fraction = inputs.fraction if inputs else "quarter"
    upper = fractional_kelly(evidence, fraction, downside, budget)
    result.kelly = Sizing(
        fraction=fraction,
        allocation_max=upper,
        loss_budget=budget,
        allocation_max_inr=capped_amount(inputs.capital, upper) if inputs else None,
        maximum_acceptable_loss_inr=capped_amount(inputs.capital, budget)
        if inputs
        else None,
    )
    if inputs:
        result.scenario = simulate(inputs, downside)
    result.english = f"Two ATRs below the close implies {downside:.2%} downside. The risk band measures this distance. Losses can exceed the reference."
    result.hinglish = f"Close se do ATR neeche {downside:.2%} ka downside hai. Risk level isi doori par hai. Nuksaan isse zyada bhi ho sakta hai."
    return result
