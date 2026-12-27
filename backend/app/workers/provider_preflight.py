"""Explicit vendor connectivity check. No storage, jobs or order routes."""

import argparse
import os
from datetime import timedelta

import httpx

from app.adapters import upstox
from app.adapters.exchanges import identity, today


def check(venue, isin):
    if not os.getenv("UPSTOX_ANALYTICS_TOKEN", "").strip():
        return "TOKEN_MISSING"
    step = "INSTRUMENTS"
    try:
        target = identity(isin)
        keys = {
            item.instrument_key
            for item in upstox.instruments(venue)
            if item.isin == target
        }
        if keys != {venue + "_EQ|" + target}:
            return "INSTRUMENT_MISMATCH"
        key = keys.pop()
        step = "QUOTE"
        quote = upstox.read(venue, target, key)
        age = quote.get("age_seconds")
        if (
            quote["data_status"] != "DELAYED"
            or not isinstance(age, (float, int))
            or not 0 <= age <= 300
        ):
            return "QUOTE_STALE"
        step = "CANDLES"
        end = today() - timedelta(days=1)
        data = upstox.read(venue, target, key, end - timedelta(days=14), end)
        if data["data_status"] != "HISTORICAL" or not data["candles"]:
            return "HISTORY_UNAVAILABLE"
        return "PASS"
    except httpx.HTTPStatusError as error:
        return f"{step}_HTTP_{error.response.status_code}"
    except httpx.TimeoutException:
        return step + "_TIMEOUT"
    except Exception:
        return step + "_STALE_OR_UNVERIFIED"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved-read-only", action="store_true", required=True)
    parser.add_argument("--isin", default="INE002A01018")
    args = parser.parse_args()
    for venue in ("NSE", "BSE"):
        result = check(venue, args.isin)
        print(venue, result)
        if result != "PASS":
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
