"""Read-only analytics transport. Credentials never go to the asset host."""

import gzip
import json
import math
from datetime import UTC, datetime
from os import getenv
from threading import Lock
from time import monotonic, sleep
from urllib.parse import quote

import httpx

from app.adapters.exchanges import IST, Listing, Prices, identity

BASE = "https://api.upstox.com"
ASSETS = "https://assets.upstox.com/market-quote/instruments/exchange/"


def instruments(venue, stream=None):
    if venue not in ("NSE", "BSE"):
        raise ValueError
    if stream is None:
        with httpx.Client(timeout=20, trust_env=False) as client:
            response = client.get(ASSETS + venue + ".json.gz")
            response.raise_for_status()
            raw = gzip.decompress(response.content)
    else:
        raw = gzip.decompress(stream.read())
    for item in json.loads(raw):
        if item.get("segment") != venue + "_EQ" or not (
            item.get("isin") or ""
        ).startswith("INE"):
            continue
        if venue == "NSE" and item.get("instrument_type") != "EQ":
            continue
        yield Listing(
            isin=item["isin"],
            exchange=venue,
            symbol=item["trading_symbol"],
            name=item["name"],
            code=str(item["exchange_token"]),
            instrument_key=item["instrument_key"],
        )


def timestamp(value):
    if isinstance(value, str) and not value.isdigit():
        ts = datetime.fromisoformat(value)
        if ts.tzinfo is None:
            raise ValueError
        return ts
    return datetime.fromtimestamp(int(value) / 1000, UTC)


_lock = Lock()
_next = 0.0


def _request(client, path, params, token):
    global _next
    for attempt in range(2):
        with _lock:
            delay = _next - monotonic()
            if delay > 1:
                raise ValueError("Provider cooldown")
            if delay > 0:
                sleep(delay)
            _next = monotonic() + 0.5
        try:
            response = client.get(
                BASE + path,
                params=params,
                headers={
                    "Authorization": "Bearer " + token,
                    "Accept": "application/json",
                },
            )
        except (httpx.TimeoutException, httpx.NetworkError):
            if attempt:
                raise
            continue
        if response.status_code == 429:
            with _lock:
                retry = response.headers.get("retry-after", "")
                _next = max(
                    _next,
                    monotonic()
                    + max(
                        60, int(retry) if retry.isdecimal() and len(retry) <= 7 else 60
                    ),
                )
        if response.status_code in (500, 502, 503, 504) and not attempt:
            continue
        response.raise_for_status()
        return response.json()
    raise ValueError("Provider unavailable")


def read(venue, isin, key, start=None, end=None):
    token = getenv("UPSTOX_ANALYTICS_TOKEN")
    if (
        not token
        or venue not in ("NSE", "BSE")
        or key != venue + "_EQ|" + identity(isin)
    ):
        raise ValueError
    if bool(start) != bool(end):
        raise ValueError
    if start:
        if not end or not 0 <= (end - start).days <= 365:
            raise ValueError
        path = f"/v3/historical-candle/{quote(key, safe='')}/days/1/{end}/{start}"
        params = {}
    else:
        path = "/v2/market-quote/quotes"
        params = {"instrument_key": key}
    with httpx.Client(timeout=8, trust_env=False, follow_redirects=False) as client:
        body = _request(client, path, params, token)
    received = datetime.now(UTC)
    if body["status"] != "success":
        raise ValueError
    if start and end:
        rows = {}
        for ts, o, h, low, c, v, *_ in body["data"]["candles"]:
            stamp = timestamp(ts)
            day = stamp.astimezone(IST).date()
            if (
                day in rows
                or not start <= day <= end
                or day >= received.astimezone(IST).date()
            ):
                raise ValueError
            rows[day] = dict(
                timestamp=stamp,
                **Prices(open=o, high=h, low=low, close=c, volume=v).model_dump(),
            )
        if not rows:
            raise ValueError
        return dict(
            candles=[rows[k] for k in sorted(rows)],
            source_timestamp=rows[max(rows)]["timestamp"],
            received_timestamp=received,
            data_status="HISTORICAL",
        )
    (row,) = body["data"].values()
    if row["instrument_token"] != key:
        raise ValueError
    price = row["last_price"]
    stamp = timestamp(row["timestamp"])
    trade = timestamp(row["last_trade_time"])
    age = (received - trade).total_seconds()
    if (
        type(price) not in (float, int)
        or not math.isfinite(price)
        or price <= 0
        or not trade <= stamp <= received
        or not 0 <= age <= 300
    ):
        raise ValueError
    return dict(
        price=price,
        source_timestamp=trade,
        feed_timestamp=stamp,
        received_timestamp=received,
        age_seconds=round(age, 1),
        data_status="DELAYED",
    )
