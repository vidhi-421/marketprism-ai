"""Daily pattern geometry. Multiple patterns may describe one bar."""

from app.adapters.exchanges import Prices


def detect(rows: list[Prices], volume_ratio: float):
    bar = rows[-1]
    span = bar.high - bar.low
    if not span:
        return []
    bottom, top = sorted((bar.open, bar.close))
    body = (top - bottom) / span
    lower = (bottom - bar.low) / span
    upper = (bar.high - top) / span
    results = []

    def add(name, direction, strength):
        # Shape quality and volume evidence, not outcome probabilities.
        strength = min(1.0, max(0.0, strength))
        results.append(
            dict(
                name=name,
                direction=direction,
                strength=round(strength, 4),
                confidence=round(0.8 * strength + 0.2 * min(1, volume_ratio / 1.5), 4),
            )
        )

    if body <= 0.1:
        add("Doji", "neutral", 1 - body)
    if body >= 0.9:
        add("Marubozu", "bullish" if bar.close > bar.open else "bearish", body)
    if max(upper, lower) >= 0.6 and min(upper, lower) <= 0.15 and body <= 0.3:
        add("Pin Bar", "bullish" if lower > upper else "bearish", max(upper, lower))
        if len(rows) >= 5 and body > 0.1:
            move = rows[-2].close - rows[-5].close
            if move < 0 and lower >= 2 * body:
                add("Hammer", "bullish", lower)
            if upper >= 2 * body and move:
                if move < 0:
                    add("Inverted Hammer", "bullish", upper)
                else:
                    add("Shooting Star", "bearish", upper)
    if len(rows) < 2:
        return results
    prev = rows[-2]
    lo, hi = sorted((prev.open, prev.close))
    if bar.low > prev.low and bar.high < prev.high:
        add("Inside Bar", "neutral", 1 - span / (prev.high - prev.low))
    if (prev.close - prev.open) * (bar.close - bar.open) < 0:
        bullish = bar.close > bar.open
        if bottom <= lo and top >= hi and top - bottom > hi - lo:
            add(
                "Bullish Engulfing" if bullish else "Bearish Engulfing",
                "bullish" if bullish else "bearish",
                body,
            )
        if bottom > lo and top < hi:
            add(
                "Harami",
                "bullish" if bullish else "bearish",
                1 - (top - bottom) / (hi - lo),
            )
    if len(rows) >= 3:
        first = rows[-3]
        start, end = sorted((first.open, first.close))
        size = end - start
        if (
            size > 0
            and size >= 0.5 * (first.high - first.low)
            and hi - lo <= 0.3 * size
            and body >= 0.5
        ):
            mid = (start + end) / 2
            if (
                first.close < first.open
                and hi <= start
                and bar.close > max(mid, bar.open)
            ):
                add("Morning Star", "bullish", (bar.close - start) / size)
            if (
                first.close > first.open
                and lo >= end
                and bar.close < min(mid, bar.open)
            ):
                add("Evening Star", "bearish", (end - bar.close) / size)
    return results
