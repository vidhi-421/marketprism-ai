from typing import get_args

from app.config import EVENT, MAX_AGE, RECEIVED
from app.models.bar import Bar, Interval

ISIN = "INDEMO000001"
MASTER = {
    ISIN: dict(
        isin=ISIN,
        name="Synthetic Example",
        sector="IT",
        listings={"NSE": "DEMO", "BSE": "900000"},
    )
}
bars = {}


def insert(isin, exchange, interval, bar):
    key = isin, exchange, interval, bar.timestamp
    if key in bars:
        raise ValueError("Duplicate bar")
    bars[key] = bar


# One closing snapshot per interval, all ending at the same replay instant.
for venue, price in [("NSE", 100), ("BSE", 101)]:
    for index, period in enumerate(get_args(Interval), 1):
        insert(
            ISIN,
            venue,
            period,
            Bar(
                timestamp=EVENT,
                open=price - 1,
                high=price + index,
                low=price - index,
                close=price,
                volume=index * 100,
            ),
        )


def quality(bar, now=RECEIVED):
    if bar is None:
        return "missing"
    age = (now - bar.timestamp).total_seconds()
    if age < 0:
        return "future"
    if age > MAX_AGE:
        return "stale"
    return "ok"
