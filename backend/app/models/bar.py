from typing import Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    NonNegativeInt,
    PositiveFloat,
    model_validator,
)

Exchange = Literal["NSE", "BSE"]
Interval = Literal["1m", "5m", "15m", "30m", "1H", "1D", "1W", "1M"]


class Bar(BaseModel, frozen=True, allow_inf_nan=False):
    timestamp: AwareDatetime
    open: PositiveFloat
    low: PositiveFloat
    high: PositiveFloat
    close: PositiveFloat
    volume: NonNegativeInt

    @model_validator(mode="after")
    def validate_prices(self):
        if not (
            self.low <= self.open <= self.high and self.low <= self.close <= self.high
        ):
            raise ValueError("Invalid OHLC")
        return self
