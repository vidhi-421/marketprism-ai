"""Private historical comparisons and operator-authorized derivatives evidence."""

import hashlib
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import AwareDatetime, BaseModel, Field

from app.adapters.exchanges import IST, Prices
from app.models.bar import Exchange
from app.services import coverage

router = APIRouter(prefix="/v1/desk")


class Contract(BaseModel, extra="forbid", allow_inf_nan=False, strict=True):
    strike: float = Field(gt=0, le=1e10)
    side: Literal["CE", "PE"]
    oi: int = Field(ge=0, le=10**15)
    iv: float | None = Field(default=None, ge=0)
    delta: float | None = Field(default=None, ge=-1, le=1)
    gamma: float | None = Field(default=None, ge=0)
    theta: float | None = None
    vega: float | None = Field(default=None, ge=0)
    rho: float | None = None


class Chain(BaseModel, extra="forbid", strict=True):
    isin: str
    exchange: Exchange
    source: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 .()-]{1,63}$")
    expiry: date
    observed: AwareDatetime
    received: AwareDatetime
    contracts: list[Contract] = Field(min_length=2, max_length=2000)


def chain_summary(raw, isin, venue, now):
    chain = Chain.model_validate_json(raw)
    if (
        (chain.isin, chain.exchange) != (isin, venue)
        or not chain.observed <= chain.received <= now
        or chain.expiry < now.astimezone(IST).date()
    ):
        raise ValueError
    if now - chain.observed > timedelta(minutes=15):
        return dict(
            data_status="STALE",
            abstained=True,
            source=chain.source,
            source_timestamp=chain.observed,
            reason="snapshot_expired",
        )
    sides = {"CE": set(), "PE": set()}
    totals = {"CE": 0, "PE": 0}
    for leg in chain.contracts:
        if leg.strike in sides[leg.side] or (
            leg.delta is not None
            and (leg.delta < 0 if leg.side == "CE" else leg.delta > 0)
        ):
            raise ValueError
        sides[leg.side].add(leg.strike)
        totals[leg.side] += leg.oi
    if sides["CE"] != sides["PE"]:
        raise ValueError
    return dict(
        source=chain.source,
        source_timestamp=chain.observed,
        received_timestamp=chain.received,
        data_status="HISTORICAL",
        expiry=chain.expiry,
        call_oi=totals["CE"],
        put_oi=totals["PE"],
        pcr=totals["PE"] / totals["CE"] if totals["CE"] else None,
        abstained=False,
        contracts=sorted(chain.contracts, key=lambda x: (x.strike, x.side)),
    )


@router.get("/{isin}/options")
def options(request: Request, isin: str, exchange: Exchange):
    coverage.require(request)
    try:
        if os.getenv("OPTION_CHAIN_AUTHORIZED") != "true":
            raise ValueError
        with Path(os.environ["OPTION_CHAIN_PATH"]).open("rb") as file:
            raw = file.read(1048577)
        if (
            len(raw) > 1048576
            or hashlib.sha256(raw).hexdigest() != os.environ["OPTION_CHAIN_SHA256"]
        ):
            raise ValueError
        return chain_summary(raw, isin.upper(), exchange, datetime.now(UTC))
    except (OSError, KeyError, ValueError, OverflowError):
        return dict(
            data_status="UNAVAILABLE", abstained=True, reason="no_verified_chain"
        )


def movements(records, day, prior):
    moves = []
    for isin, symbol, current, previous in records:
        try:
            a, b = (
                Prices.model_validate(current, strict=True),
                Prices.model_validate(previous, strict=True),
            )
        except ValueError:
            continue
        change = a.close / b.close - 1
        if not a.volume or not b.volume or abs(change) > 0.30 + 1e-12:
            continue
        moves.append(
            dict(
                isin=isin,
                symbol=symbol,
                change=change,
                volume_ratio=a.volume / b.volume,
            )
        )
    moves.sort(key=lambda m: (-m["change"], m["symbol"]))
    up = [m for m in moves if m["change"] > 0]
    down = [m for m in reversed(moves) if m["change"] < 0]
    return dict(
        day=day,
        prior=prior,
        advances=len(up),
        declines=len(down),
        unchanged=len(moves) - len(up) - len(down),
        excluded=len(records) - len(moves),
        gainers=up[:5],
        losers=down[:5],
    ), moves


def period_moves(db, exchange, latest, prior, now, today):
    records = db.execute(
        """select l.isin,l.symbol,a.prices,b.prices
      from marketprism_coverage.listings l
      left join marketprism_coverage.daily a on a.exchange=l.exchange and a.isin=l.isin and a.day=%s and a.received<=%s and a.symbol=l.symbol
      left join marketprism_coverage.daily b on b.exchange=l.exchange and b.isin=l.isin and b.day=%s and b.received<=%s and b.symbol=l.symbol
      where l.exchange=%s and l.source=%s and l.as_of<=%s and l.received<=%s""",
        (
            latest,
            now,
            prior,
            now,
            exchange,
            exchange + " security master",
            today,
            now,
        ),
    ).fetchall()
    return movements(records, latest, prior)


@router.get("/{isin}/pulse")
def pulse(request: Request, isin: str, exchange: Exchange):
    coverage.require(request)
    now = datetime.now(UTC)
    today = now.astimezone(IST).date()
    source = exchange + " UDiFF EOD"
    with coverage.connection() as db:
        db.execute("set transaction isolation level repeatable read read only")
        days = [
            r[0]
            for r in db.execute(
                """select distinct day from marketprism_coverage.daily
        where exchange=%s and day<=%s and received<=%s order by day desc limit 2""",
                (exchange, today, now),
            )
        ]
        if len(days) < 2 or (days[0] - days[1]).days > 5 or (today - days[0]).days > 3:
            stale = bool(days and (today - days[0]).days > 3)
            return coverage.response(
                request,
                "STALE" if stale else "UNAVAILABLE",
                source,
                days[0] if days else None,
                None,
                abstained=True,
                reason="no_recent_session_pair",
            )
        latest, prior = days
        summary, moves = period_moves(db, exchange, latest, prior, now, today)
        selected = next((m for m in moves if m["isin"] == isin.upper()), None)
        sectors = dict(
            db.execute(
                """select l.isin,coalesce(t.sector,l.sector) from marketprism_coverage.listings l
            left join marketprism_coverage.tags t on t.isin=l.isin and t.received<=%s and t.as_of<=%s
            where l.exchange=%s and l.received<=%s and l.as_of<=%s""",
                (now, today, exchange, now, today),
            ).fetchall()
        )
        sector = sectors.get(isin.upper()) if selected else None
        peers = [
            m["change"] for m in moves if sector and sectors.get(m["isin"]) == sector
        ]
        events = db.execute(
            """select kind,reference,published,received,payload from marketprism_coverage.disclosures
          where exchange=%s and isin=%s and published<=received and received<=%s and
          (published>=%s or (kind='action' and payload->>'effective'>=%s))
          order by published desc,reference limit 100""",
            (exchange, isin.upper(), now, now - timedelta(days=90), str(today)),
        ).fetchall()
    notices = []
    calendar = []
    for kind, ref, pub, received, payload in events:
        stamp = pub.astimezone(IST).date()
        title = payload.get("headline") or (
            "Results filed for " + str(payload.get("period_end"))
            if kind == "fundamentals"
            else None
        )
        if not title:
            continue
        item = dict(
            kind=kind, title=title, reference=ref, published=pub, received=received
        )
        if stamp == latest and received.astimezone(IST).date() == latest:
            notices.append(item)
        if kind in ("action", "fundamentals"):
            calendar.append(dict(item, day=payload.get("effective") or str(stamp)))
    return dict(
        data_status="HISTORICAL" if moves else "UNAVAILABLE",
        abstained=not moves,
        source=source,
        source_timestamp=latest,
        exchange=exchange,
        summary=summary,
        selected=selected,
        sector=dict(name=sector, count=len(peers), change=sum(peers) / len(peers))
        if len(peers) >= 2
        else None,
        notices=notices,
        calendar=sorted(calendar, key=lambda x: x["day"], reverse=True),
    )
