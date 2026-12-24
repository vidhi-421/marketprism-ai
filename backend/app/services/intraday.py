"""One authorized instrument per batch. Explicit exchange calendar, minute-open times."""

from datetime import datetime, timedelta

import numpy as np

from app.adapters.exchanges import IST
from app.models.bar import Bar
from app.services.quant import experiment

MINUTE = timedelta(minutes=1)


def sessions(bars, calendar, minutes, as_of):
    """Calendar maps Indian session dates to (local open, exclusive close) times."""
    if minutes not in (1, 5, 15, 30) or as_of.utcoffset() is None or not calendar:
        raise ValueError("Invalid interval, clock or calendar")
    clock = as_of.astimezone(IST)
    iterator = iter(bars)
    groups = []
    stale = False
    stamp = None
    for day, (start, stop) in sorted(calendar.items()):
        opening = datetime.combine(day, start, IST)
        closing = datetime.combine(day, stop, IST)
        if closing <= opening or any(t.second or t.microsecond for t in (start, stop)):
            raise ValueError("Invalid session")
        end = min(clock, closing)
        count = int((end - opening) // MINUTE)
        if count <= 0:
            continue
        group = []
        bucket = []
        for i in range(count):
            bar = next(iterator, None)
            if bar is None:
                if closing <= clock:
                    raise ValueError("Incomplete historical session")
                stale = True
                break
            if bar.timestamp.astimezone(IST) != opening + i * MINUTE:
                raise ValueError("Missing, duplicate or out-of-session minute")
            bucket.append(bar)
            if len(bucket) == minutes:
                stamp = opening + (i + 1) * MINUTE
                group.append(
                    Bar(
                        timestamp=stamp,
                        open=bucket[0].open,
                        close=bar.close,
                        high=max(b.high for b in bucket),
                        low=min(b.low for b in bucket),
                        volume=sum(b.volume for b in bucket),
                    )
                )
                bucket = []
        if group:
            groups.append(group)
    if next(iterator, None) is not None or not groups or stamp is None:
        raise ValueError("Unexpected or insufficient bars")
    stale = stale or (clock.date() - stamp.date()).days > 3
    return dict(
        groups=groups,
        minutes=minutes,
        source_timestamp=stamp,
        stale=stale,
        data_status="HISTORICAL",
        abstained=stale,
    )


def samples(batch, h):
    if h not in (1, 5, 20, 60) or batch["stale"]:
        raise ValueError("Stale data or unsupported horizon")
    x = []
    prices = []
    labels = []
    for group in batch["groups"]:
        for i in range(9, len(group) - h):
            window = group[i - 9 : i + 1]
            p = group[i].close
            volume = sum(b.volume for b in window)
            if not volume:
                continue
            x.append(
                [
                    p / window[-2].close - 1,
                    p / window[0].close - 1,
                    (max(b.high for b in window) - min(b.low for b in window)) / p,
                    10 * window[-1].volume / volume,
                ]
            )
            prices.append(p)
            labels.append(group[i + h].close / p - 1)
    return np.array(x), np.array(prices), np.array(labels)


def evaluate(batch, h):
    x, prices, y = samples(batch, h)
    report, _ = experiment(
        x, prices, ["return_1", "momentum9", "range10", "volume_ratio"], h, targets=y
    )
    return dict(
        report,
        version="intraday-eval-v1",
        minutes=batch["minutes"],
        source_timestamp=batch["source_timestamp"],
        data_status="HISTORICAL",
    )
