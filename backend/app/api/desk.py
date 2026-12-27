"""Read-only research archive. All operations require private authentication."""

import hashlib
import json
import math
import os
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from psycopg.rows import dict_row

from app.adapters.exchanges import IST, today
from app.adapters.newsapi import headlines
from app.api.routes import analysis
from app.db.store import fingerprint
from app.models.bar import Exchange
from app.services import archive, coverage
from app.services.fundamentals_intel import analyze_news_batch

router = APIRouter(prefix="/v1/desk")


def envelope(request, source, exchange, stamp, received, **fields):
    result = coverage.response(
        request, "HISTORICAL", source, stamp, received, exchange=exchange, **fields
    )
    if not stamp:
        request.state.chat_status = "UNAVAILABLE"
        result.update(
            data_status="UNAVAILABLE",
            source_status="UNAVAILABLE",
            available=False,
            abstained=True,
            reason="no_verified_observations",
        )
    return result


@router.get("/{isin}/quote")
def archive_quote(
    request: Request, isin: str, exchange: Exchange, as_of: date | None = None
) -> dict:
    """Historical close only. No network fallback or quote entitlement implied."""
    coverage.require(request)
    now = datetime.now(UTC)
    last = now.astimezone(IST).date()
    day = as_of or last
    if day > last:
        raise HTTPException(422, "Future session")
    cutoff = min(now, datetime.combine(day, time.max, IST))
    source = exchange + " UDiFF EOD"
    with coverage.connection() as db:
        records = archive.window(
            db, isin.upper(), exchange, day, limit=1, known_by=cutoff
        )
    if not records:
        return coverage.response(
            request,
            "UNAVAILABLE",
            source,
            None,
            None,
            exchange=exchange,
            abstained=True,
            reason="no_verified_history",
            close=None,
        )
    try:
        dates, bars = archive.validate(records)
    except ValueError:
        raise HTTPException(503, "Invalid observation") from None
    stale = (day - dates[-1]).days > 3
    return coverage.response(
        request,
        "STALE" if stale else "HISTORICAL",
        source,
        dates[-1],
        records[0][2],
        isin=isin.upper(),
        exchange=exchange,
        symbol=records[0][3],
        close=None if stale else bars[-1].close,
        abstained=stale,
        reason="stale_archive" if stale else None,
        as_of=day,
    )


@router.get("/indices")
def indices(request: Request):
    """Optional licensed snapshots for the private research group only."""
    coverage.require(request)
    source = "Authorized index snapshot"

    def unavailable(reason):
        return coverage.response(
            request,
            "UNAVAILABLE",
            source,
            None,
            None,
            abstained=True,
            reason=reason,
            items=[],
        )

    if os.getenv("INDEX_SNAPSHOT_AUTHORIZED") != "true":
        return unavailable("index_rights_unconfirmed")
    try:
        with Path(os.environ["INDEX_SNAPSHOT_PATH"]).open("rb") as stream:
            raw = stream.read(16385)
        if (
            len(raw) > 16384
            or hashlib.sha256(raw).hexdigest() != os.environ["INDEX_SNAPSHOT_SHA256"]
        ):
            return unavailable("index_checksum_mismatch")
        rows = json.loads(raw)
        if not isinstance(rows, list) or not 1 <= len(rows) <= 4:
            raise ValueError
        seen = set()
        items = []
        now = datetime.now(UTC)
        for row in rows:
            if not isinstance(row, dict) or set(row) != {
                "name",
                "source",
                "source_timestamp",
                "received_timestamp",
                "close",
            }:
                raise ValueError
            name = row["name"]
            expected = "BSE" if name == "SENSEX" else "NSE"
            if (
                name not in ("NIFTY 50", "SENSEX", "BANK NIFTY", "INDIA VIX")
                or name in seen
                or row["source"] != expected
            ):
                raise ValueError
            seen.add(name)
            value = row["close"]
            stamp = datetime.fromisoformat(row["source_timestamp"])
            received = datetime.fromisoformat(row["received_timestamp"])
            if (
                type(value) not in (float, int)
                or not math.isfinite(value)
                or value <= 0
                or not stamp <= received <= now
            ):
                raise ValueError
            stale = now - stamp > timedelta(hours=24)
            items.append(
                dict(
                    name=name,
                    source=expected,
                    source_timestamp=stamp,
                    received_timestamp=received,
                    close=None if stale else value,
                    data_status="STALE" if stale else "HISTORICAL",
                    abstained=stale,
                    reason="stale_snapshot" if stale else None,
                )
            )
    except (OSError, TypeError, ValueError, KeyError, OverflowError, RecursionError):
        return unavailable("invalid_index_snapshot")
    stale_all = all(i["abstained"] for i in items)
    return coverage.response(
        request,
        "UNAVAILABLE" if stale_all else "HISTORICAL",
        source,
        max(i["source_timestamp"] for i in items),
        max(i["received_timestamp"] for i in items),
        abstained=stale_all,
        reason="stale_snapshot" if stale_all else None,
        items=items,
    )


@router.get("/filters")
def categories(request: Request, exchange: Exchange | None = None):
    coverage.require(request)
    with coverage.connection() as db:
        records = db.execute(
            """select distinct l.exchange,coalesce(t.sector,l.sector),
        coalesce(t.industry,l.industry),t.market_cap,t.liquidity,least(l.as_of,t.as_of),
        greatest(l.received,t.received)
        from marketprism_coverage.listings l left join marketprism_coverage.tags t using(isin)
        where %s::text is null or l.exchange=%s""",
            (exchange, exchange),
        ).fetchall()
    values = {
        k: sorted({row[i] for row in records if row[i]})
        for i, k in enumerate(
            ["exchange", "sector", "industry", "market_cap", "liquidity"]
        )
    }
    return envelope(
        request,
        "Imported security master and classifications",
        exchange,
        min((r[5] for r in records), default=None),
        max((r[6] for r in records), default=None),
        filters=values,
    )


@router.get("/scanner")
def scanner(
    request: Request,
    exchange: Exchange | None = None,
    sector: str | None = None,
    industry: str | None = None,
    market_cap: str | None = None,
    liquidity: str | None = None,
    q: str | None = Query(None, max_length=100),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    coverage.require(request)
    current = today()
    with coverage.connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """select l.isin,l.exchange,l.symbol,l.name,l.code,
           coalesce(t.sector,l.sector) sector,coalesce(t.industry,l.industry) industry,
           t.market_cap,t.liquidity,s.summary,s.day,s.received,s.calculated
           from marketprism_coverage.listings l
           left join marketprism_coverage.tags t using(isin)
           left join lateral (select day,received,calculated,summary
             from marketprism_coverage.scans z where z.isin=l.isin and z.exchange=l.exchange
             and z.model=%s order by day desc,received desc limit 1) s
           on not exists (select 1 from (
             select day,received from marketprism_coverage.daily d
             where d.isin=l.isin and d.exchange=l.exchange order by day desc limit 300
           ) recent where recent.day>s.day or recent.received>s.received)
           where (%s::text is null or l.exchange=%s)
           order by l.isin,l.exchange desc""",
            (archive.MODEL, exchange, exchange),
        )
        companies: dict[str, dict] = {}
        for item in cur:
            ex = item["exchange"]
            company = companies.setdefault(item["isin"], dict(listings={}, venues={}))
            company["listings"][ex] = item["symbol"]
            company["venues"][ex] = item
    ranked = []
    for isin, company in companies.items():
        if not coverage.matches(
            dict(**company, isin=isin, name=""), None, q, None, None, None, None, None
        ):
            continue
        choices = []
        for ex, row in company["venues"].items():
            tags = {
                k: row[k] for k in ("sector", "industry", "market_cap", "liquidity")
            }
            if not coverage.matches(
                dict(**tags, **company, isin=isin, name=row["name"]),
                None,
                None,
                sector,
                industry,
                market_cap,
                None,
                liquidity,
            ):
                continue
            day = row["day"]
            if (
                not day
                or not 0 <= (current - day).days <= 3
                or row["summary"]["abstained"]
            ):
                continue
            item = dict(
                **row["summary"],
                **tags,
                isin=isin,
                name=row["name"],
                exchange=ex,
                listings=company["listings"],
                symbol=row["symbol"],
                source=ex + " UDiFF EOD",
                source_timestamp=day,
                received_timestamp=row["received"],
                generated_at=row["calculated"],
                data_status="HISTORICAL",
                uncertainty=round(1 - row["summary"]["confidence"], 4),
            )
            choices.append(item)
        if choices:
            ranked.append(
                max(choices, key=lambda x: (x["source_timestamp"], x["confidence"]))
            )
    ranked.sort(key=lambda x: (-x["confidence"], x["isin"]))
    return envelope(
        request,
        "Exchange EOD scans",
        exchange,
        min((x["source_timestamp"] for x in ranked), default=None),
        max((x["received_timestamp"] for x in ranked), default=None),
        results=ranked[offset : offset + limit],
        total=len(ranked),
        offset=offset,
    )


@router.get("/{isin}/backtest")
def backtest(request: Request, isin: str, exchange: Exchange, as_of: date):
    return analysis(request, isin, exchange, as_of=as_of, replay=True)


@router.get("/{isin}/alert")
def alert(
    request: Request,
    isin: str,
    exchange: Exchange,
    level: float = Query(gt=0, allow_inf_nan=False),
):
    coverage.require(request)
    day = today()
    with coverage.connection() as db:
        records = archive.window(db, isin.upper(), exchange, day, 2)
    if len(records) != 2:
        raise HTTPException(503, "Need two verified closes")
    try:
        dates, rows = archive.validate(records)
    except ValueError:
        raise HTTPException(503, "Invalid observations") from None
    result = envelope(
        request,
        exchange + " UDiFF EOD",
        exchange,
        dates[-1],
        records[0][2],
        isin=isin.upper(),
        level=level,
        delivery_enabled=False,
        sent=False,
        crossing=None,
    )
    a, b = rows
    if (
        (day - dates[-1]).days > 3
        or (dates[-1] - dates[0]).days > 5
        or not min(a.volume, b.volume)
        or abs(b.close / a.close - 1) > 0.30
    ):
        result.update(abstained=True, reason="stale_or_discontinuous")
    else:
        result["crossing"] = (
            "above"
            if a.close < level <= b.close
            else "below"
            if a.close > level >= b.close
            else None
        )
        result["idempotency_key"] = fingerprint(
            [isin.upper(), exchange, str(dates[-1]), level]
        )
    return result


@router.get("/{isin}/disclosures")
def disclosures(
    request: Request,
    isin: str,
    exchange: Exchange,
    kind: Literal["news", "action", "fundamentals"],
    since: datetime | None = None,
):
    coverage.require(request)
    if since and not since.tzinfo:
        raise HTTPException(422, "Timezone required")
    now = datetime.now(UTC)
    with coverage.connection() as db:
        rows = db.execute(
            """select reference,published,received,payload from marketprism_coverage.disclosures
          where isin=%s and exchange=%s and kind=%s and published<=%s and received<=%s
          and (%s::timestamptz is null or published>%s)
          order by published desc,reference limit 50""",
            (isin.upper(), exchange, kind, now, now, since, since),
        ).fetchall()
    source = exchange + " issuer disclosures"
    items = []
    for ref, stamp, received, payload in rows:
        if kind == "fundamentals":
            payload["net_margin_percent"] = round(
                100 * payload["net_income_inr"] / payload["revenue_inr"], 4
            )
        items.append(
            dict(
                **payload,
                reference=ref,
                source_timestamp=stamp,
                received_timestamp=received,
                exchange=exchange,
                source=source,
                data_status="HISTORICAL",
            )
        )
    result = envelope(
        request,
        source,
        exchange,
        rows[0][1] if rows else None,
        rows[0][2] if rows else None,
        isin=isin.upper(),
        kind=kind,
        items=items,
    )
    if rows and now - rows[0][1] > timedelta(days=150 if kind == "fundamentals" else 7):
        result.update(abstained=True, reason="stale_disclosure")
    return result


@router.get("/{isin}/news")
def news(
    request: Request,
    isin: str,
    exchange: Exchange,
    forecast_as_of: datetime | None = None,
):
    """Private explanatory context. Replays use only previously received records."""
    coverage.require(request)
    now = datetime.now(UTC)
    if forecast_as_of is not None and (
        forecast_as_of.utcoffset() is None or forecast_as_of > now
    ):
        raise HTTPException(422, "Expected a timezone-aware cutoff no later than now")
    cutoff = (forecast_as_of or now).astimezone(UTC)
    if cutoff.year < 1900:
        raise HTTPException(422, "Invalid cutoff")
    with coverage.connection() as db:
        listing = db.execute(
            """select symbol,name from marketprism_coverage.listings
            where isin=%s and exchange=%s and source=%s and received<=%s""",
            (isin.upper(), exchange, exchange + " security master", cutoff),
        ).fetchone()
        if not listing:
            raise HTTPException(404, "No verified listing at cutoff")
        symbol, name = listing
        records = db.execute(
            """select published,received,payload->>'headline'
            from marketprism_coverage.disclosures where isin=%s and exchange=%s
            and kind='news' and published between %s and %s and received<=%s
            order by published desc,reference limit 50""",
            (isin.upper(), exchange, cutoff - timedelta(days=7), cutoff, cutoff),
        ).fetchall()
    items = [
        dict(
            headline=title,
            published_at=published,
            received_at=received,
            source=exchange + " issuer disclosures",
            source_tier="exchange_filing",
        )
        for published, received, title in records
        if isinstance(title, str)
    ]
    provider = "archive_only"
    if (
        forecast_as_of is None
        and isinstance(name, str)
        and 2 <= len(name) <= 120
        and name.isprintable()
        and '"' not in name
    ):
        extra, provider = headlines.fetch(name)
        items.extend(extra)
        cutoff = datetime.now(UTC)
    result = analyze_news_batch(items, as_of=cutoff, symbol=symbol)
    selected = result["items"]
    selected.sort(key=lambda a: a["published_at"], reverse=True)
    source = " + ".join(
        filter(
            None,
            [
                exchange + " issuer disclosures"
                if any(a["source_tier"] == "exchange_filing" for a in selected)
                else "",
                "NewsAPI"
                if any(a["source_tier"] == "unverified" for a in selected)
                else "",
            ],
        )
    )
    result.pop("disclaimer")
    return coverage.response(
        request,
        "HISTORICAL" if selected else "UNAVAILABLE",
        source or "No eligible news",
        selected[0]["published_at"] if selected else None,
        max((i["received_at"] for i in selected), default=None),
        abstained=not selected,
        reason=None if selected else "no_eligible_news",
        exchange=exchange,
        isin=isin.upper(),
        forecast_as_of=cutoff,
        provider_status=provider,
        **result,
    )
