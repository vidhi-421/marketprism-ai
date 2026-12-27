"""Validated observation windows shared by scheduled scans and the private API."""

from datetime import UTC, datetime

from app.adapters.exchanges import IST, Prices
from app.services.technical import analyze

MODEL = "eod-momentum-v1"


def window(db, isin, exchange, cutoff, limit=300, *, known_by=None):
    return db.execute(
        """select d.day,d.prices,d.received,d.symbol
           from marketprism_coverage.daily d
           join marketprism_coverage.listings l using(isin,exchange)
           where d.isin=%s and d.exchange=%s and l.source=%s and d.day<=%s
           and (%s::timestamptz is null or (d.received<=%s::timestamptz and l.received<=%s::timestamptz and l.as_of<=%s))
           order by d.day desc limit %s""",
        (
            isin,
            exchange,
            exchange + " security master",
            cutoff,
            known_by,
            known_by,
            known_by,
            cutoff,
            limit,
        ),
    ).fetchall()


def validate(records):
    now = datetime.now(UTC)
    days = []
    rows = []
    for day, prices, received, symbol in reversed(records):
        if (
            not symbol.strip()
            or received > now
            or received.astimezone(IST).date() < day
        ):
            raise ValueError("Invalid receipt")
        days.append(day)
        rows.append(Prices.model_validate(prices, strict=True))
    return days, rows


def evaluate(days, rows, cutoff, *, replay=False):
    try:
        return analyze(rows, days, cutoff, replay=replay)
    except ValueError as exc:
        return dict(abstained=True, reason=str(exc), forecasts={}, available=False)
    except ArithmeticError:
        return dict(
            abstained=True,
            reason="Invalid indicator range",
            forecasts={},
            available=False,
        )
