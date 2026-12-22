from typing import Literal

Locale = Literal["english", "hinglish"]
Horizon = Literal["5m", "15m", "1D", "1W"]


def baseline(bar):
    price = bar.close

    def scenario(value):
        return dict(
            price=value,
            rupee_change=round(value - price, 2),
            percentage_change=round(100 * (value - price) / price, 4),
        )

    return dict(
        current_price=price,
        base=scenario(price),
        optimistic=scenario(bar.high),
        pessimistic=scenario(bar.low),
        forecast_range=[bar.low, bar.high],
        rupee_change=0,
        percentage_change=0,
        probability_up=0.5,
        probability_down=0.5,
        risk_level="unknown",
        risk_reason="Only one demo candle",
        method="Demo persistence baseline using previous extremes and assumed equal odds. No ML or calibration.",
        reliability_status="illustrative",
        historical_performance=None,
    )


def explain(values, locale):
    price = values["current_price"]
    low, high = values["forecast_range"]
    if locale == "hinglish":
        return f"Demo close ₹{price:g} hai. Pichhli candle ka ₹{low:g} se ₹{high:g} range sirf example hai. Risk ka estimate nahi hai."
    return f"Demo close is ₹{price:g}. The previous candle's ₹{low:g} to ₹{high:g} range illustrates possible scenarios. Risk is unknown."
