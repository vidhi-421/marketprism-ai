import re
from datetime import UTC
from time import sleep

from fastapi import HTTPException

from app.adapters.demo import ISIN
from app.models.bar import Bar


def valid_isin(value):
    if not re.fullmatch("[A-Z]{2}[0-9A-Z]{9}[0-9]", value):
        return False
    digits = "".join(str(int(c, 36)) for c in value)
    total = sum(
        sum(map(int, str(int(c) * (1 + i % 2)))) for i, c in enumerate(reversed(digits))
    )
    return total % 10 == 0


def utc(time):
    if time.utcoffset() is None:
        raise HTTPException(503, "Ambiguous timestamp")
    return time.astimezone(UTC)


def retrieve(fetch, wait=sleep):
    for attempt in range(4):
        try:
            return fetch()
        except (TimeoutError, ConnectionError, OSError):
            if attempt == 3:
                raise HTTPException(503, "Provider unavailable")
            wait(0.25 * 2**attempt)
        except ValueError:
            raise HTTPException(503, "Invalid provider data")


def ingest(cache, quotes, expected, now, max_age):
    # Expected closes come from the provider's trading calendar.
    pending = {}
    times = set()
    streams = set()
    for q in quotes:
        time = utc(q.bar.timestamp)
        if not valid_isin(q.isin) and not (q.data_status == "DEMO" and q.isin == ISIN):
            raise HTTPException(503, "Invalid ISIN")
        if q.data_status == "UNAVAILABLE" or not time == utc(q.source_timestamp) <= utc(
            q.received_timestamp
        ) <= utc(now):
            raise HTTPException(503, "Invalid provenance")
        stream = (q.source, q.data_status, q.isin, q.exchange, q.interval)
        streams.add(stream)
        key = (*stream, time)
        bar = q.bar.model_copy(update={"timestamp": time})
        if key in pending or cache.get(key, bar) != bar:
            raise HTTPException(503, "Duplicate or conflicting candle")
        pending[key] = bar
        times.add(time)
    if not times or len(streams) != 1 or times != {utc(t) for t in expected}:
        raise HTTPException(503, "Incomplete candle series")
    if (utc(now) - max(times)).total_seconds() > max_age:
        raise HTTPException(503, "Stale series")
    cache.update(pending)


def adjusted(quote, action, as_of):
    b = quote.bar
    if action.isin != quote.isin or action.data_status != quote.data_status:
        raise HTTPException(503, "Action mismatch")
    if not (
        b.timestamp < action.effective <= as_of and action.received_timestamp <= as_of
    ):
        return b
    f = action.share_factor
    return Bar(
        timestamp=b.timestamp,
        volume=round(b.volume * f),
        **{k: getattr(b, k) / f for k in ("open", "high", "low", "close")},
    )
