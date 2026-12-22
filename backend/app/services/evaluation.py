from math import sqrt
from statistics import mean

from app.services.history import comparison


def split(rows):
    n = len(rows)
    if n < 30 or any(a.timestamp >= b.timestamp for a, b in zip(rows, rows[1:])):
        raise ValueError("Need ordered history")
    return rows[: 3 * n // 5], rows[3 * n // 5 : 4 * n // 5], rows[4 * n // 5 :]


def score(samples):
    errors = [s["point"] - s["actual"] for s in samples]
    calls = [s for s in samples if s["point"] != s["current"]]
    bins = []
    for i in range(10):
        group = [s for s in samples if min(int(10 * s["p"]), 9) == i]
        if group:
            bins.append(
                dict(
                    count=len(group),
                    predicted=mean(s["p"] for s in group),
                    observed=mean(s["actual"] > s["current"] for s in group),
                )
            )
    return dict(
        count=len(samples),
        mae=mean(map(abs, errors)),
        rmse=sqrt(mean(e**2 for e in errors)),
        directional_accuracy=mean(
            (s["point"] - s["current"]) * (s["actual"] - s["current"]) > 0
            for s in calls
        )
        if calls
        else None,
        coverage=mean(s["low"] <= s["actual"] <= s["high"] for s in samples),
        calibration=bins,
        brier=mean((s["p"] - int(s["actual"] > s["current"])) ** 2 for s in samples),
    )


def walk(rows, market, sector, sector_name, horizon=1, phase="test"):
    """Horizon counts observed sessions. Benchmarks are lagged, never future returns."""
    comparison(rows, market, sector)
    train, validation, test = split(rows)
    if phase not in ("validation", "test") or not 1 <= horizon <= len(test):
        raise ValueError("Invalid evaluation window")
    start, end = (
        (len(train), len(train) + len(validation))
        if phase == "validation"
        else (len(train) + len(validation), len(rows))
    )
    groups = {name: [] for name in ("naive-v1", "sma5-v1", "market-sector-v1")}
    for target in range(start + horizon - 1, end):
        i = target - horizon
        price = rows[i].close
        prices = [b.close for b in rows[: i + 1]]
        returns = [b / a - 1 for a, b in zip(prices, prices[horizon:])]
        radius = price * mean(map(abs, returns))
        drift = mean(b[i].close / b[i - horizon].close - 1 for b in (market, sector))
        for name, point in zip(groups, [price, mean(prices[-5:]), price * (1 + drift)]):
            p = mean(r > 0 for r in returns)
            groups[name].append(
                dict(
                    point=point,
                    current=price,
                    actual=rows[target].close,
                    low=point - radius,
                    high=point + radius,
                    p=p,
                )
            )
    baseline = score(groups["naive-v1"])["mae"]
    result = []
    for name, samples in groups.items():
        metrics = score(samples)
        result.append(
            dict(
                model_version=name,
                horizon=horizon,
                sector=sector_name,
                phase=phase,
                mae_delta=metrics["mae"] - baseline,
                **metrics,
            )
        )
    return result
