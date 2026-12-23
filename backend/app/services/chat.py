"""Produce only template explanations from validated NSE fields."""

import math
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.adapters.nse_chat import SYMBOL

IST = ZoneInfo("Asia/Kolkata")


def number(row, key, positive=False):
    v = row[key]
    if type(v) not in (int, float) or not math.isfinite(v) or (positive and v <= 0):
        raise ValueError
    return v


def ticker(row):
    s = row["symbol"]
    if not re.fullmatch(SYMBOL, s):
        raise ValueError
    return s


def render(name, args, data, received, hinglish):
    now = received.astimezone(IST)
    today = now.date()

    def say(en, hi):
        return hi if hinglish else en

    def day(key):
        d = date.fromisoformat(data[key])
        if d > today:
            raise ValueError
        return d

    def current(stamp, fmt):
        dt = datetime.strptime(stamp, fmt).replace(tzinfo=IST)
        if dt > now or dt.date() != today:
            raise ValueError
        if (now.hour, now.minute) < (15, 40) and now - dt > timedelta(minutes=10):
            raise ValueError
        return dt

    if (
        "symbol" in args
        and name != "cm_get_stock_quote"
        and ticker(data) != args["symbol"]
    ):
        raise ValueError
    if name == "cm_get_market_wrap":
        stamp = current(data["nseTimestamp"], "%d-%b-%Y %H:%M:%S")
        b = data["benchmark"]
        if b["name"].lower() != "nifty 50":
            raise ValueError
        price = number(b, "last", True)
        change = number(b, "percChange")
        return stamp, say(
            f"Nifty 50 was at {price:,}, a change of {change:+}%.",
            f"Nifty 50 ka level {price:,} tha, badlav {change:+}% tha.",
        )
    if name == "cm_get_stock_quote":
        stock = data["stock"]
        s = ticker(stock)
        if s != args["symbol"]:
            raise ValueError
        stamp = current(stock["latestTimestamp"], "%Y-%m-%d %H:%M:%S")
        price = number(stock, "lastTradedPrice", True)
        volume = number(stock, "volume", True)
        return stamp, say(
            f"{s} last traded at ₹{price:,}. Volume was {volume:,} shares.",
            f"{s} ka last price ₹{price:,} tha. Volume {volume:,} shares tha.",
        )
    if name == "get_corporate_actions":
        actions = data["actions"]
        if (
            not actions
            or len(actions) != data["count"]
            or data["from"] != args["fromDate"]
            or data["to"] != args["toDate"]
        ):
            raise ValueError
        rows = []
        for a in actions:
            ex = date.fromisoformat(a["exDate"])
            kind = a["actionType"]
            if not data["from"] <= ex.isoformat() <= data["to"] or not re.fullmatch(
                "[A-Z_ -]{2,35}", kind
            ):
                raise ValueError
            rows.append((ex, kind))
        rows.sort(reverse=True)
        return rows[0][0], args["symbol"] + say(
            " recent actions by ex-date: ", " ke recent actions, ex-date ke hisaab se: "
        ) + ", ".join(f"{k} ({d})" for d, k in rows[:5])
    if name in ("get_stock_history", "compare_stocks"):
        start, end = day("from_date"), day("to_date")
        if start >= end or end > date.fromisoformat(
            args.get("endDate", today.isoformat())
        ):
            raise ValueError
        if name == "compare_stocks":
            rows = data["stocks"]
            if sorted(ticker(r) for r in rows) != sorted(args["symbols"]):
                raise ValueError
            values = [
                (
                    ticker(r),
                    number(r, "start_price", True),
                    number(r, "end_price", True),
                )
                for r in rows
            ]
        else:
            b = data["summary"]
            values = [
                (
                    ticker(data),
                    number(b, "first_close", True),
                    number(b, "last_close", True),
                )
            ]
        extra = ""
        if name == "get_stock_history":
            last = data["data"][-1]
            if (
                ticker(last) != ticker(data)
                or last["date"] != end.isoformat()
                or number(last, "close", True) != values[0][2]
            ):
                raise ValueError
            extra = (
                say(". Last session turnover: ", ". Last session ka turnover: ")
                + f"₹{number(last, 'totalTradedValue', True):,.2f}"
            )
        return end, f"{start} – {end}" + say(
            " price change: ", " mein price badlav: "
        ) + ", ".join(
            f"{s} ₹{a:,} → ₹{b:,} ({(b / a - 1) * 100:+.2f}%)" for s, a, b in values
        ) + extra
    if name not in ("get_top_movers", "get_top_by_volume"):
        raise ValueError
    stamp = day("date")
    rows = data["stocks"]
    if (
        stamp.isoformat() != args["date"]
        or not 1 <= len(rows) <= 5
        or len(rows) != data["count"]
        or len({ticker(r) for r in rows}) != len(rows)
    ):
        raise ValueError
    if name == "get_top_by_volume":
        if data["sort_by"] != "traded_value":
            raise ValueError
        return stamp, say("Highest turnover: ", "Sabse zyada turnover: ") + ", ".join(
            f"{ticker(r)} ₹{number(r, 'traded_value', True):,.2f}" for r in rows
        )
    gain = args["direction"] == "gain"
    if data["direction"] != ("gainers" if gain else "losers") or any(
        (1 if gain else -1) * number(r, "pct_change") <= 0 for r in rows
    ):
        raise ValueError
    return stamp, (
        say("Gainers: ", "Badhne wale: ") if gain else say("Losers: ", "Girne wale: ")
    ) + ", ".join(f"{ticker(r)} {number(r, 'pct_change'):+}%" for r in rows)
