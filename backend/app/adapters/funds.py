"""Only an explicitly enabled, verified operator snapshot may serve fund evidence."""

from datetime import UTC, datetime, timedelta
from os import getenv
from typing import Annotated, Literal, Protocol

from fastapi import HTTPException
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.db.store import connection
from app.services.planning import Amount, Percent, fit

UNAVAILABLE = "Mutual-fund data unavailable: connect an authorised source or import a verified file."
LEVELS = ("low", "low_to_moderate", "moderate", "moderately_high", "high", "very_high")
SchemeID = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,50}$")]
Text = Annotated[str, Field(min_length=1, max_length=180)]
Return = Annotated[float, Field(strict=True, ge=-100)]


class Scheme(BaseModel, extra="forbid", allow_inf_nan=False, str_strip_whitespace=True):
    scheme_id: SchemeID
    scheme_name: Text
    amc: Text
    plan: Literal["direct", "regular"]
    option: Literal["growth", "IDCW"]
    category: Literal["equity", "debt", "hybrid"]
    riskometer: Literal[
        "low", "low_to_moderate", "moderate", "moderately_high", "high", "very_high"
    ]
    expense_ratio_percent: Percent
    aum_inr: float = Field(gt=0, strict=True)
    exit_load: Text
    minimum_sip_inr: Amount | None
    minimum_lump_sum_inr: Amount | None
    return_1y_percent: Return | None
    return_3y_percent: Return | None
    return_5y_percent: Return | None
    holdings: dict[Text, Percent]
    sector_exposure: dict[Text, Percent]
    source: Text
    source_timestamp: AwareDatetime

    @model_validator(mode="after")
    def validate_weights(self):
        if self.source_timestamp > datetime.now(UTC) or any(
            sum(d.values()) > 100.000001 for d in (self.holdings, self.sector_exposure)
        ):
            raise ValueError("Invalid weights or future source")
        return self

    def fresh(self):
        return (
            timedelta(0)
            <= datetime.now(UTC) - self.source_timestamp
            <= timedelta(days=45)
        )


class Provider(Protocol):
    def fetch(self, ids: list[str] | None) -> list[Scheme]: ...


class VerifiedImport:
    def fetch(self, ids):
        with connection() as db:
            records = db.execute(
                """select payload,scheme_id,source_timestamp from marketprism_funds.schemes
                where %s::text[] is null or scheme_id=any(%s::text[]) order by scheme_id""",
                (ids, ids),
            ).fetchall()
        funds = []
        for payload, key, stamp in records:
            scheme = Scheme.model_validate(payload)
            if key != scheme.scheme_id or stamp != scheme.source_timestamp:
                raise ValueError("Scheme mismatch")
            funds.append(scheme)
        return funds


def provider() -> Provider | None:
    return VerifiedImport() if getenv("FUND_PROVIDER") == "verified-import" else None


def read(ids: list[str] | None = None):
    unavailable: dict = dict(
        data_status="UNAVAILABLE",
        source=None,
        source_timestamp=None,
        abstained=True,
        message=UNAVAILABLE,
        schemes=[],
    )
    source = provider()
    if source is None:
        return unavailable
    try:
        records = source.fetch(ids)
    except (HTTPException, ValueError):
        return unavailable
    items = [s for s in records if s.fresh()]
    if not items or ids and {s.scheme_id for s in items} != set(ids):
        return unavailable
    return dict(
        data_status="HISTORICAL",
        abstained=False,
        source="Verified fund import",
        source_timestamp=min(s.source_timestamp for s in items),
        schemes=[
            dict(
                **s.model_dump(),
                data_status="HISTORICAL",
                suitability=fit(LEVELS.index(s.riskometer) + 1),
            )
            for s in items
        ],
    )
