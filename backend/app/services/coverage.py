from os import getenv
from typing import Literal

import httpx
from fastapi import HTTPException
from psycopg.rows import dict_row

from app.adapters import upstox
from app.adapters.exchanges import Prices, today
from app.db.store import connection

Directory = Literal["demo", "archive"]
Feed = Literal["demo", "archive", "upstox"]


def require(request):
    if not getattr(request.state, "uid", None):
        raise HTTPException(401, "Private coverage requires authentication")


def response(request, status, source, stamp, received, *, abstained=False, **fields):
    request.state.chat_status = status
    return dict(
        request_id=request.state.id,
        data_status=status,
        source_status=status,
        source=source,
        source_timestamp=stamp,
        received_timestamp=received,
        available=status != "UNAVAILABLE",
        abstained=abstained,
        delay_seconds=fields.get("age_seconds"),
        disclaimer="Private research only. Historical or delayed data. No guaranteed returns.",
        **fields,
    )


def matches(item, exchange, q, sector, industry, market_cap, index, liquidity):
    if exchange and exchange not in item["listings"]:
        return False
    for key, value in (
        ("sector", sector),
        ("industry", industry),
        ("market_cap", market_cap),
        ("liquidity", liquidity),
    ):
        if value and (item.get(key) or "").casefold() != value.strip().casefold():
            return False
    if index and index.strip().casefold() not in [
        v.casefold() for v in item.get("indices") or []
    ]:
        return False
    fields = [item["isin"], item["name"], *item["listings"].values()]
    for listing in item.get("venues", {}).values():
        fields.extend([listing["name"], listing["code"]])
    return not q or any(q.strip().casefold() in v.casefold() for v in fields if v)


def summary(request):
    """Freshness of matched archive observations, never worker replay counts."""
    require(request)
    with connection() as db:
        companies, listings, sectors, missing, stamp, received = db.execute(
            """
            select count(distinct l.isin),count(*),array_remove(array_agg(distinct l.sector),null),
                   count(*) filter(where b.day is null),max(b.day), max(b.received)
            from marketprism_coverage.listings l
            left join lateral (select d.day,d.received from marketprism_coverage.daily d
               where d.isin=l.isin and d.exchange=l.exchange and d.symbol=l.symbol
               and d.day<=%s and d.received<=now() order by d.day desc limit 1) b on true
            where l.as_of<=%s and l.received<=now()
        """,
            (today(), today()),
        ).fetchone()
    state = (
        "UNAVAILABLE"
        if not stamp
        else ("STALE" if (today() - stamp).days > 3 else "HISTORICAL")
    )
    result = response(
        request,
        state,
        "Imported exchange archive",
        stamp,
        received,
        security_count=companies,
        listing_count=listings,
        sectors=sectors or [],
        issue_count=missing,
        clock=str(stamp) if stamp else "No verified observations",
        provider_connected=False,
        abstained=state != "HISTORICAL" or missing > 0,
    )
    result["status"] = state.lower()
    return result


def directory(request, *, isin=None, filters=(), offset=0, limit=100):
    require(request)
    with connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """select l.isin,l.exchange,l.symbol,l.code,l.name,l.source,l.as_of,l.received,l.industry as listing_industry,l.sector as listing_sector,i.instrument_key,i.trading_symbol,i.as_of as instrument_date,i.received as instrument_received,t.industry,t.sector,t.market_cap,t.indices,t.liquidity,t.source as tag_source,
   t.as_of as tag_date,t.received as tag_received,b.day
   from marketprism_coverage.listings l left join marketprism_coverage.tags t using(isin)
   left join marketprism_coverage.instruments i on i.isin=l.isin and i.exchange=l.exchange and (l.code is null or l.code=i.exchange_token)
   left join lateral (select day from marketprism_coverage.daily d
   where d.isin=l.isin and d.exchange=l.exchange and d.received<=now() and d.day<=current_date order by day desc limit 1) b on true
   where l.received<=now() and l.as_of<=current_date and (%s::text is null or l.isin=%s)
   order by l.isin,l.exchange desc""",
            (isin, isin),
        )
        companies = {}
        for r in cur:
            company = companies.setdefault(
                r["isin"],
                dict(
                    isin=r["isin"],
                    name=r["name"],
                    listings={},
                    venues={},
                    **{
                        k: r[k]
                        for k in (
                            "sector",
                            "industry",
                            "market_cap",
                            "indices",
                            "liquidity",
                        )
                    },
                    classification=dict(
                        source=r["tag_source"],
                        source_timestamp=r["tag_date"],
                        received_timestamp=r["tag_received"],
                    )
                    if r["tag_source"]
                    else None,
                ),
            )
            for field in ("industry", "sector"):
                if not company[field] and r["listing_" + field]:
                    company[field] = r["listing_" + field]
                    company.setdefault("listing_classifications", {})[field] = dict(
                        source=r["source"],
                        source_timestamp=r["as_of"],
                        received_timestamp=r["received"],
                    )
            ex = r["exchange"]
            company["listings"][ex] = r["symbol"]
            company["venues"][ex] = dict(
                name=r["name"],
                symbol=r["symbol"],
                code=r["code"],
                instrument_key=r["instrument_key"],
                instrument_source="Upstox instruments" if r["instrument_key"] else None,
                instrument_symbol=r["trading_symbol"],
                instrument_as_of=r["instrument_date"],
                instrument_received=r["instrument_received"],
                source=r["source"],
                source_timestamp=r["as_of"],
                received_timestamp=r["received"],
                eod_available=r["day"] is not None,
                latest_eod=r["day"],
            )
    if not companies:
        raise HTTPException(404 if isin else 503, "No verified listing")
    selected = [s for s in companies.values() if not filters or matches(s, *filters)]
    items = selected[offset : offset + limit]
    venues = [v for i in (items or companies.values()) for v in i["venues"].values()]
    result: dict = (
        dict(security=items[0])
        if isin
        else dict(securities=items, total=len(selected), offset=offset)
    )
    return response(
        request,
        "HISTORICAL",
        "Imported security master",
        min(v["source_timestamp"] for v in venues),
        max(v["received_timestamp"] for v in venues),
        **result,
    )


def market(
    request, isin, exchange, source, *, quote=False, start=None, end=None, limit=60
):
    require(request)
    if source == "archive" and (end or start or today()) > today():
        raise HTTPException(422, "Future observation")
    if start and end and start > end:
        raise HTTPException(422, "Invalid date range")
    with connection() as db:
        record = db.execute(
            "select l.symbol,i.instrument_key from marketprism_coverage.listings l left join marketprism_coverage.instruments i on i.isin=l.isin and i.exchange=l.exchange and (l.code is null or l.code=i.exchange_token) where l.isin=%s and l.exchange=%s",
            (isin, exchange),
        ).fetchone()
        if not record:
            raise HTTPException(404, "No listing for exchange")
        symbol, key = record
        meta = dict(isin=isin, symbol=symbol, exchange=exchange, instrument_key=key)
        if source == "archive":
            rows = db.execute(
                """select day,prices,received,symbol from marketprism_coverage.daily where isin=%s and exchange=%s
    and received<=now() and day between coalesce(%s::date,'-infinity'::date) and coalesce(%s::date,current_date)
    order by day desc limit %s""",
                (isin, exchange, start, end, limit),
            ).fetchall()
            if not rows:
                raise HTTPException(503, "No EOD observations")
            candles = [
                dict(
                    timestamp=d,
                    symbol=s,
                    received_timestamp=r,
                    **Prices.model_validate(p).model_dump(),
                )
                for d, p, r, s in reversed(rows)
            ]
            return response(
                request,
                "HISTORICAL",
                exchange + " UDiFF EOD",
                rows[0][0],
                rows[0][2],
                **meta,
                candles=candles,
                interval="1D",
                adjusted=False,
            )
    if not key or not getenv("UPSTOX_ANALYTICS_TOKEN"):
        raise HTTPException(503, "Analytics coverage unavailable")
    if not quote and (
        not start or not end or end >= today() or not 0 <= (end - start).days <= 365
    ):
        raise HTTPException(422, "Specify a completed daily range of up to one year")
    try:
        payload: dict = upstox.read(exchange, isin, key, start, end)
    except (
        httpx.HTTPError,
        ValueError,
        TypeError,
        IndexError,
        KeyError,
        AttributeError,
        OverflowError,
        OSError,
    ):
        raise HTTPException(
            503, "Missing, stale or unverified analytics data"
        ) from None
    if not quote:
        payload["candles"] = payload["candles"][-limit:]
        meta["interval"] = "1D"
    return response(
        request,
        payload.pop("data_status"),
        "Upstox Analytics",
        payload.pop("source_timestamp"),
        payload.pop("received_timestamp"),
        **meta,
        **payload,
    )
