"""Growth NAV metrics and hypothetical contributions on observed dates only."""

from bisect import bisect_right
from datetime import timedelta
from math import ceil, log, sqrt
from statistics import stdev


def metrics(rows, monthly, goal, *, lump_sum=None):
    if len(rows) < 2 or any(
        not 0 < (b[0] - a[0]).days <= 7 for a, b in zip(rows, rows[1:])
    ):
        raise ValueError("Missing or unordered NAV observations")
    days = [d for d, _ in rows]
    nav = [r["nav"] for _, r in rows]
    index = [r["benchmark"] for _, r in rows]
    elapsed = (days[-1] - days[0]).days

    def cagr(v):
        return (v[-1] / v[0]) ** (365.25 / elapsed) - 1 if elapsed >= 365 else None

    peak = nav[0]
    drawdown = 0.0
    rolling = []
    units = 0.0
    month = None
    count = 0
    hit = None
    lump_units = (lump_sum / nav[0]) if lump_sum and lump_sum > 0 else None
    lump_hit = None
    for i, (d, v) in enumerate(zip(days, nav)):
        peak = max(peak, v)
        drawdown = min(drawdown, v / peak - 1)
        j = bisect_right(days, d - timedelta(days=365)) - 1
        if j >= 0:
            rolling.append(v / nav[j] - 1)
        if month != (d.year, d.month):
            month = (d.year, d.month)
            count += 1
            units += monthly / v
        if goal and units * v >= goal and hit is None:
            hit = d
        if goal and lump_units and lump_units * v >= goal and lump_hit is None:
            lump_hit = d
    returns = [log(b / a) for a, b in zip(nav, nav[1:])]
    result = dict(
        data_status="HISTORICAL",
        source=rows[-1][1]["source"],
        source_timestamp=days[-1],
        start=days[0],
        n=len(nav),
        cagr=cagr(nav),
        benchmark_cagr=cagr(index) if all(index) else None,
        rolling_1y=dict(
            n=len(rolling),
            minimum=min(rolling),
            maximum=max(rolling),
            latest=rolling[-1],
        )
        if rolling
        else None,
        volatility=stdev(returns) * sqrt(252) if len(returns) >= 20 else None,
        maximum_drawdown=drawdown,
        hypothetical_sip=dict(
            contributions=count,
            paid=round(count * monthly, 2),
            ending_value=round(units * nav[-1], 2),
            goal_first_reached=hit,
            months_without_growth=ceil(goal / monthly) if goal else None,
        ),
    )
    if lump_sum is not None and lump_units is not None:
        ending = round(lump_units * nav[-1], 2)
        result["hypothetical_lump_sum"] = dict(
            paid=round(lump_sum, 2),
            ending_value=ending,
            absolute_return=(ending / lump_sum - 1.0) if lump_sum > 0 else None,
            goal_first_reached=lump_hit,
        )
    return result
