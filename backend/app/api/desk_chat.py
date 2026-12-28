"""Read-only answers. Caller context selects records and never supplies evidence."""

import re
from datetime import UTC, date, datetime, time
from typing import Literal

from pydantic import BaseModel, Field

from app.adapters import demo
from app.adapters.exchanges import IST
from app.adapters.provider import demo_mode
from app.api import desk, forecast, intelligence, routes
from app.api.analyzer import pulse as desk_pulse
from app.db.store import connection
from app.models.bar import Exchange
from app.services import archive, briefing, sandbox
from app.services.analytics import arithmetic_returns, var_and_es
from app.services.risk import Guidance, guidance

INDEXES = {
    "bank nifty": "BANK NIFTY",
    "nifty bank": "BANK NIFTY",
    "nifty": "NIFTY 50",
    "nifty 50": "NIFTY 50",
    "sensex": "SENSEX",
    "india vix": "INDIA VIX",
}
Horizon = Literal["1D", "5D", "20D", "60D"]
Intent = Literal[
    "forecast",
    "change",
    "risk",
    "news",
    "trend",
    "index",
    "help",
    "quote",
    "receipt",
    "comparison",
    "fundamentals",
    "document",
    "sector",
    "benchmark",
]


class Context(BaseModel, extra="forbid"):
    exchange: Exchange = "NSE"
    horizon: Horizon = "5D"
    previous: Intent | None = None
    peer: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9&.-]{1,40}$")
    detail: Literal["beginner", "advanced"] = "beginner"
    as_of: date | None = None
    symbol: str | None = Field(
        default=None,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9&._-]{0,39}$|^(NIFTY 50|BANK NIFTY|INDIA VIX)$",
    )


def parse(q, ctx):
    s = q.lower().strip(" ?!.")
    benchmark = re.fullmatch(
        r"(?:kaggle benchmark|benchmark|model accuracy|accuracy kitni hai)(?: (1|5|20|60)d)?",
        s,
    )
    if benchmark:
        return (
            "benchmark",
            "",
            "NSE",
            (benchmark[1] + "D" if benchmark[1] else ctx.horizon),
        )
    match = re.fullmatch(
        r"(?:compare )?([a-z0-9&.-]+) (?:vs|versus|and) ([a-z0-9&.-]+)", s
    )
    if match:
        ctx.peer = match[2].upper()
        return "comparison", match[1].upper(), ctx.exchange, ctx.horizon
    if s in ("sector", "sector performance", "sector trend", "sector analysis"):
        return "sector", (ctx.symbol or "").upper(), ctx.exchange, ctx.horizon
    if s.startswith("document "):
        return "document", (ctx.symbol or "").upper(), ctx.exchange, ctx.horizon
    if s in ("fundamentals", "net margin", "earnings", "financial ratios"):
        return "fundamentals", (ctx.symbol or "").upper(), ctx.exchange, ctx.horizon
    periods = set(re.findall(r"\b(\d+)[ -]*(?:d|days?|din)\b", s))
    venues = set(re.findall(r"\b(nse|bse)\b", s))
    if len(periods) > 1 or periods - {"1", "5", "20", "60"} or len(venues) > 1:
        raise ValueError
    horizon = next(iter(periods)) + "D" if periods else ctx.horizon
    venue = next(iter(venues)).upper() if venues else ctx.exchange
    if re.fullmatch(
        r"(?:my |latest )?(?:whatsapp|sandbox) (?:delivery |message )?(?:receipt|status)",
        s,
    ):
        return "receipt", None, None, None
    if re.search(r"\b(change[ds]?|badla|badli|kyun|kyu|why)\b", s):
        intent = "change"
    elif re.search(r"\b(news|sentiment|headlines?|khabar)\b", s):
        intent = "news"
    elif re.search(
        r"\b(risk|downside|loss|nuksaan|drawdown|var|shortfall|volatility)\b", s
    ):
        intent = "risk"
    elif re.search(r"\b(price|close|quote)\b", s) and not periods:
        intent = "quote"
    elif re.search(r"\b(trend|rsi|macd|atr|indicator[s]?)\b", s):
        intent = "trend"
    elif periods or re.search(
        r"\b(forecast|prediction|outlook|estimate|future|confidence)\b", s
    ):
        intent = "forecast"
    elif re.search(r"\b(simple|explain|samjhao|again|dobara|hinglish|english)\b", s):
        intent = ctx.previous or "help"
    else:
        intent = "help"
    index = re.findall(
        r"\b(bank nifty|nifty bank|nifty 50|nifty|sensex|india vix)\b", s
    )
    if len(index) > 1 or (index and re.search(r"\b(vs|and|aur|compare)\b", s)):
        raise ValueError
    if index:
        symbol = INDEXES[index[0]]
        intent = "index"
    else:
        # A named security takes precedence over the selected card. No fuzzy matches.
        rest = re.sub(r"\b\d+[ -]*(?:d|days?|din)\b", " ", s)
        words = re.findall(r"[a-z0-9][a-z0-9&._-]*", rest)
        skip = set(
            (
                "nse bse is the a an for about of at in on with and or to please show tell me my this that stock share company selected current what how much does it look like today latest give market historical daily data simple language explain again forecast prediction previous predictions outlook estimate future confidence change changed changes why did trend news headlines headline sentiment risk downside loss drawdown var expected shortfall volatility price close rsi macd atr indicators indicator quote closing last ka ki ke ko kya aaj ab hai hain kaisa kaisi kitna kitni batao mujhe mein me samjhao yeh iss iska uska badla badli kyun kyu khabar nuksaan aur dobara english hinglish"
            ).split()
        )
        names = [w.upper() for w in words if w not in skip]
        if len(names) > 1:
            raise ValueError
        symbol = names[0] if names else (ctx.symbol or "").upper()
        if symbol in INDEXES.values():
            intent = "index"
        elif intent == "index":
            intent = "trend"
    if intent == "index":
        expected = "BSE" if symbol == "SENSEX" else "NSE"
        if venues and venue != expected:
            raise ValueError
        venue = expected
    return intent, symbol, venue, horizon


def listing(symbol, venue, cutoff):
    with connection() as db:
        rows = db.execute(
            """select isin,symbol from marketprism_coverage.listings
            where exchange=%s and source=%s and received<=%s and as_of<=%s
            and (symbol=%s or code=%s or isin=%s) limit 2""",
            (
                venue,
                venue + " security master",
                cutoff,
                cutoff.astimezone(IST).date(),
                symbol,
                symbol,
                symbol,
            ),
        ).fetchall()
    return rows[0] if len(rows) == 1 else None


def history(isin, venue, day, cutoff):
    with connection() as db:
        records = archive.window(db, isin, venue, day, known_by=cutoff)
    if not records:
        return None
    dates, rows = archive.validate(records)
    return dates, rows, records[0][2]


def previous_origin(isin, venue, horizon, version, origin):
    with connection() as db:
        releases = db.execute(
            """select origin,action from marketprism_quant.releases
        where series=%s and horizon=%s and version=%s order by id desc limit 2""",
            (venue + ":" + isin, int(horizon[:-1]), version),
        ).fetchall()
    if (
        len(releases) != 2
        or releases[0][0] != origin
        or not releases[1][0]
        or releases[1][0] == origin
    ):
        return None
    return releases[1][0], releases[0][1]


def resolve(
    request, out: dict, as_of: date | None, hi: bool, ctx: Context, question: str
):
    intent = out["intent"]
    venue, h = out["exchange"], out["horizon"]
    symbol = next(iter(out["symbols"]), None)
    now = datetime.now(UTC)
    today = now.astimezone(IST).date()
    day = as_of or today
    if day > today:
        return "future_cutoff"
    cutoff = min(now, datetime.combine(day, time.max, IST))

    def text(en, hinglish):
        return hinglish if hi else en

    def parsed(value):
        if isinstance(value, str):
            return datetime.fromisoformat(value)
        return value

    def cite(row):
        out.update(
            data_status=row["data_status"],
            source=row.get("source") or out["source"],
            source_timestamp=parsed(row.get("source_timestamp")),
            received_timestamp=parsed(row.get("received_timestamp")),
        )

    if intent == "benchmark":
        if as_of or not getattr(request.state, "uid", None):
            return "private_current_benchmark_required"
        report: dict = intelligence.kaggle_status(request)
        item = report.get("horizons", {}).get(h, {})
        metrics = item.get("holdout", {}).get("validation_selected")
        if (
            not metrics
            or report["data_status"] != "RESEARCH_ONLY"
            or report["promoted"] is not False
            or not item["abstained"]
        ):
            return "no_verified_benchmark"
        out.update(
            data_status="RESEARCH_ONLY",
            source="Kaggle · " + report["slug"],
            source_timestamp=date.fromisoformat(report["source_timestamp"]),
            received_timestamp=parsed(report["received_timestamp"]),
            model_version=report["model_version"],
            symbols=[],
            evidence={"selected_holdout": metrics, "release_blockers": item["reasons"]},
        )
        out["answer"] = (
            text(
                "Historical cohort only. No stock forecast released.",
                "Sirf purane group ka test. Koi stock forecast release nahi hua.",
            )
            + f" {h} · n={metrics['n']} · accuracy {metrics['accuracy']:.2%} · balanced accuracy {metrics['balanced_accuracy']:.2%} · interval coverage {metrics['coverage']:.2%}."
        )
        return None
    if intent == "receipt":
        if as_of or not getattr(request.state, "uid", None):
            return "receipt_unavailable"
        confirmed = sandbox.latest_confirmation(request.state.uid)
        if not confirmed:
            return "receipt_unavailable"
        state, stamp = confirmed
        out.update(
            data_status="HISTORICAL",
            source="Kapso sandbox webhook ledger",
            source_timestamp=stamp,
            received_timestamp=stamp,
            evidence={"receipt": state},
        )
        out["answer"] = text(
            f"Last confirmed sandbox receipt on file was {state}. No message was sent by this question.",
            f"Last confirmed sandbox receipt {state} tha. Is sawaal se koi message nahi bheja gaya.",
        )
        return None
    if intent == "help" or not symbol:
        return "select_symbol_and_question"
    if (
        demo_mode()
        and symbol in (demo.ISIN, demo.MASTER[demo.ISIN]["listings"][venue])
        and not as_of
    ):
        data = routes.technical(request, demo.ISIN, venue)
        cite(data)
        if data["data_status"] != "DEMO" or intent != "trend":
            return "demo_only"
        out["evidence"] = data["indicators"]
        out["answer"] = text(
            "DEMO only. RSI compares recent gains and losses. These are synthetic observations.",
            "Sirf DEMO. RSI recent gains aur losses ko compare karta hai. Yeh synthetic data hai.",
        )
        return None
    if not getattr(request.state, "uid", None):
        return "private_access_required"
    if intent == "index":
        if as_of:
            return "no_replay_snapshot"
        snapshot: dict = desk.indices(request)
        row = next((i for i in snapshot["items"] if i["name"] == symbol), None)
        if not row:
            return "index_unavailable"
        cite(row)
        if row["abstained"]:
            return row["reason"]
        out["evidence"] = {"last_close": row["close"]}
        return "single_close_no_trend"
    found = listing(symbol, venue, cutoff)
    if not found:
        return "listing_not_verified"
    isin, ticker = found
    out["symbols"] = [ticker]
    out["isin"] = isin
    if intent == "sector":
        if as_of:
            return "no_replay_classification"
        pulse = desk_pulse(request, isin, venue)
        cite(pulse)
        sector = pulse.get("sector")
        if pulse.get("abstained") or not isinstance(sector, dict):
            return "no_verified_sector"
        out["evidence"] = sector
        out["answer"] = (
            text(
                "Equal-weight archive change, not a sector index.",
                "Archive ka equal-weight badlav hai, sector index nahi.",
            )
            + f" {sector['name']} · {sector['count']} stocks · {sector['change']:.2%}."
        )
        return None
    if intent == "document":
        docs = briefing.documents(isin, cutoff, question.partition(" ")[2])
        if not docs:
            return "no_verified_document"
        out.update(
            source=docs[0].reference,
            data_status="HISTORICAL",
            source_timestamp=docs[0].published,
            received_timestamp=docs[0].received,
            evidence={
                "references": [
                    dict(
                        source=d.reference,
                        page=d.page,
                        published=d.published,
                        received=d.received,
                    )
                    for d in docs
                ]
            },
            answer=text("Reported excerpts only. ", "Sirf reported excerpts. ")
            + " ".join(f"[{d.reference} p.{d.page}] {d.text}" for d in docs),
        )
        return None
    if intent == "fundamentals":
        if as_of:
            return "no_replay_filing"
        filing = desk.disclosures(request, isin, venue, "fundamentals")
        cite(filing)
        if filing["abstained"]:
            if filing.get("reason") == "stale_disclosure":
                out["data_status"] = "STALE"
            return filing["reason"]
        items = filing.get("items")
        if not isinstance(items, list) or not items:
            return "no_verified_observations"
        item = items[0]
        out["evidence"] = {
            k: item[k]
            for k in (
                "reference",
                "period_end",
                "basis",
                "revenue_inr",
                "net_income_inr",
                "net_margin_percent",
            )
        }
        out["answer"] = (
            f"{ticker} · {item['basis']} · {item['period_end']} · {item['reference']}. "
            + text(
                "Net income as a percentage of revenue",
                "Revenue ke percent mein net income",
            )
            + f" {item['net_margin_percent']}%."
        )
        return None
    if intent == "comparison":
        other = listing(ctx.peer, venue, cutoff) if ctx.peer else None
        if not other or other[0] == isin:
            return "listing_not_verified"
        values = [history(k, venue, day, cutoff) for k in (isin, other[0])]
        if not all(values):
            return "no_verified_history"
        n = int(h[:-1])
        dates = [v[0][-n - 1 :] for v in values if v]
        if (
            len(dates[0]) != n + 1
            or dates[0] != dates[1]
            or any(not 1 <= (b - a).days <= 5 for a, b in zip(dates[0], dates[0][1:]))
        ):
            return "unaligned_sessions"
        out.update(
            symbols=[ticker, other[1]],
            source=venue + " UDiFF EOD",
            source_timestamp=dates[0][-1],
            received_timestamp=max(v[2] for v in values if v),
            data_status="HISTORICAL",
        )
        if (day - dates[0][-1]).days > 3:
            out["data_status"] = "STALE"
            return "stale_archive"
        changes = [v[1][-1].close / v[1][-n - 1].close - 1 for v in values if v]
        out["evidence"] = {"returns": changes, "start": dates[0][0]}
        out["answer"] = (
            text("Unadjusted historical returns", "Purane unadjusted returns")
            + f" ({h}) · {ticker} {changes[0]:.2%} · {other[1]} {changes[1]:.2%}."
        )
        return None
    if intent == "quote":
        price = desk.archive_quote(request, isin, venue, day if as_of else None)
        cite(price)
        if price["abstained"]:
            return price["reason"]
        if price["symbol"] != ticker:
            return "listing_not_verified"
        value = price["close"]
        out["evidence"] = {"close": value}
        out["answer"] = text(
            f"The latest verified historical close was INR {value:,.2f}. No live price is inferred.",
            f"Last verified historical close INR {value:,.2f} tha. Yeh live price nahi hai.",
        )
        return None
    if intent == "news":
        result: dict = desk.news(request, isin, venue, cutoff if as_of else None)
        cite(result)
        if result["abstained"]:
            return result["reason"]
        score = result["weighted_sentiment"]
        n = len(result["items"])
        groups, events = briefing.news_evidence(result["items"])
        out["evidence"] = {
            "sentiment": score,
            "headlines": n,
            "tone": groups,
            "events": events,
        }
        out["answer"] = text(
            f"{n} eligible headlines scored {score:+.2f} on a -1 to +1 word scale. This is context only and does not change the forecast.",
            f"{n} headlines ka word score {score:+.2f} hai (-1 se +1). Yeh sirf context hai, forecast par iska asar nahi hai.",
        )
        if events:
            out["answer"] += (
                f" Positive {groups['positive']} · Negative {groups['negative']} · Neutral {groups['neutral']}. "
                + " ".join(
                    f"[{e['source']} · {e['tier']} · {e['published']}] {e['event']} — {e['headline']}"
                    for e in events
                )
            )
        return None
    if intent in ("forecast", "change"):
        if as_of:
            return "no_replay_promotion"
        card: dict = forecast.forecast(
            request, forecast.ForecastRequest(isin=isin, exchange=venue, horizon=h)
        )
        cite(card)
        out["model_version"] = card.get("model_version")
        if card["abstained"]:
            return card["abstention_reasons"][0]
        if card["symbol"] != ticker or card["isin"] != isin or card["horizon"] != h:
            return "listing_not_verified"
        if (
            card["source_timestamp"] > today
            or card["received_timestamp"] > datetime.now(UTC)
            or card["generated_at"] > datetime.now(UTC)
        ):
            raise ValueError
        if intent == "change":
            previous = previous_origin(
                isin, venue, h, card["model_version"], card["source_timestamp"]
            )
            if not previous:
                return "no_comparable_release"
            prior, action = previous
            out["evidence"] = dict(previous_origin=prior, action=action)
            out["answer"] = text(
                f"The {h} release moved from {prior} to {card['source_timestamp']} ({action}). This records a model selection change, not a verified market cause.",
                f"{h} ka release {prior} se {card['source_timestamp']} hua ({action}). Selection badla hai, market ki wajah verify nahi hui.",
            )
            return None
        if (
            not card.get("interval90")
            or card.get("confidence") is None
            or card.get("downside_risk") is None
        ):
            return "inconsistent_forecast"
        confidence = card["confidence"]
        downside = card["downside_risk"]
        lo, high = card["interval90"]
        out.update(
            confidence=confidence,
            risks={"downside": downside},
            evidence={
                k: card[k]
                for k in (
                    "expected_return",
                    "probability_up",
                    "interval90",
                    "uncertainty",
                )
            },
        )
        out["answer"] = text(
            f"Over {h[:-1]} trading sessions, estimated return is {card['expected_return']:.2%}. Directional confidence is {confidence:.1%}. The nominal 90% interval is {lo:.2%} to {high:.2%}, implying {downside:.2%} downside at its lower edge. Outcomes can fall outside it if conditions change.",
            f"{h[:-1]} trading sessions ka estimated return {card['expected_return']:.2%} hai. Direction par confidence {confidence:.1%} hai. 90% ka estimated range {lo:.2%} se {high:.2%} hai. Neeche wale end par downside {downside:.2%} hai. Haalaat badle toh nuksaan zyada ho sakta hai.",
        )
        if ctx.detail == "advanced":
            factors = [
                row["feature"]
                for row in card.get("top_factors", [])
                if re.fullmatch(r"[a-zA-Z0-9_]{1,50}", row["feature"])
            ]
            out["evidence"]["factors"] = factors
            if factors:
                out["answer"] += (
                    text(
                        " Model-wide importance, not local direction: ",
                        " Model ke important inputs, direction ka proof nahi: ",
                    )
                    + ", ".join(factors)
                    + "."
                )
            if lo < 0 < high:
                out["answer"] += text(
                    " Both positive and negative returns fall within this interval.",
                    " Is range mein faayda aur nuksaan dono aate hain.",
                )
        return None
    bars = history(isin, venue, day, cutoff)
    if not bars:
        return "no_verified_history"
    dates, rows, received = bars
    out.update(
        source=venue + " UDiFF EOD",
        source_timestamp=dates[-1],
        received_timestamp=received,
        data_status="HISTORICAL",
    )
    age = (day - dates[-1]).days
    if age > 3:
        out["data_status"] = "STALE"
        return "stale_archive"
    result = dict(archive.evaluate(dates, rows, day, replay=True))
    metrics, rolling = result.get("indicators"), result.get("rolling")
    if not isinstance(metrics, dict) or not isinstance(rolling, dict):
        return "invalid_or_insufficient_history"
    if intent == "trend":
        rsi = metrics["rsi14"]
        trend = result["trend"]
        out["evidence"] = dict(close=rows[-1].close, trend=trend, **metrics)
        out["answer"] = text(
            f"The daily trend is {trend} based on the 10 and 50 session averages. RSI measures recent momentum, not a prediction.",
            f"10 aur 50 session averages ke hisaab se daily trend {trend} hai. RSI recent momentum batata hai, future nahi.",
        )
        if rsi is not None:
            out["answer"] += f" RSI(14) {rsi:.2f}."
        return None
    tail = var_and_es(arithmetic_returns([row.close for row in rows]))
    if not tail:
        return "no_verified_history"
    dd = rolling["maximum_drawdown50"]
    out["risks"] = dict(
        var95=tail["var"], expected_shortfall=tail["expected_shortfall"], drawdown50=dd
    )
    out["evidence"] = dict(sessions=len(rows), adjusted=False)
    out["answer"] = text(
        f"Over {len(rows)} unadjusted closes, daily 95% VaR is {tail['var']:.2%}. Average loss in the worst 5% tail is {tail['expected_shortfall']:.2%}. The 50-session peak-to-trough change was {dd:.2%}. Losses can be larger.",
        f"{len(rows)} unadjusted closes se daily 95% VaR {tail['var']:.2%} hai. Sabse kharab 5% mein average loss {tail['expected_shortfall']:.2%} hai. 50 sessions mein peak se girawat {dd:.2%} thi. Nuksaan aur bhi ho sakta hai.",
    )
    if h == "60D":
        return "no_60d_risk_model"
    risk = guidance(
        Guidance(
            request_id=request.state.id,
            isin=isin,
            exchange=venue,
            horizon=h,
            source=out["source"],
            data_status="HISTORICAL",
            source_timestamp=dates[-1],
            received_timestamp=received,
            freshness_days=age,
        ),
        dict(result, last_close=rows[-1].close),
        None,
    )
    if risk.abstained:
        return risk.reason or "insufficient_evidence"
    out["confidence"] = risk.confidence
    out["risks"].update(
        level=risk.risk_level, estimated_downside=risk.estimated_downside
    )
    out["answer"] += f" {h} · {risk.risk_level}. " + (
        risk.hinglish if hi else risk.english
    )
    return None


def abstention(reason, hi, answer, extra):
    messages = {
        "receipt_unavailable": (
            "No verified sandbox delivery receipt is available.",
            "Verified sandbox receipt nahi mili.",
        ),
        "demo_only": (
            "DEMO has no verified forecast, risk or news.",
            "DEMO mein verified forecast, risk ya news nahi hai.",
        ),
        "single_close_no_trend": (
            "One close cannot establish a trend.",
            "Ek close se trend confirm nahi hota.",
        ),
        "listing_not_verified": (
            "No unique listing at this cutoff. Check the exact symbol and exchange.",
            "Is date par listing verify nahi hui. Symbol aur exchange check karein.",
        ),
        "private_access_required": (
            "Sign in to check the research archive.",
            "Archive ke liye sign in karein.",
        ),
        "select_symbol_and_question": (
            "Select a stock and ask about its trend, risk, news or forecast.",
            "Stock select karke trend, risk, news ya forecast poochhein.",
        ),
        "no_active_promotion": (
            "No approved model is active for this horizon.",
            "Is period ka approved model active nahi hai.",
        ),
        "no_comparable_release": (
            "Two comparable releases are required to explain a change.",
            "Badlav samajhne ke liye do comparable releases chahiye.",
        ),
        "no_replay_promotion": (
            "No verified historical model snapshot. Today's forecast cannot be used.",
            "Purana verified model snapshot nahi hai. Aaj ka forecast use nahi kar sakte.",
        ),
        "stale_archive": (
            "The last close is too old for this question.",
            "Aakhri close kaafi purana hai.",
        ),
        "forecast_expired": (
            "The forecast has expired.",
            "Forecast expire ho gaya hai.",
        ),
        "no_eligible_news": (
            "No verified news met the time cutoff.",
            "Cutoff tak eligible news nahi mili.",
        ),
        "invalid_or_ambiguous_request": (
            "Use one exact symbol, exchange and supported horizon.",
            "Ek symbol, exchange aur supported period chunein.",
        ),
    }
    message = messages.get(
        reason,
        (
            "Evidence is insufficient for a conclusion.",
            "Nateeje ke liye evidence kaafi nahi hai.",
        ),
    )[int(hi)]
    if reason == "single_close_no_trend":
        answer = f"{extra['symbols'][0]} EOD {extra['evidence']['last_close']:,.2f}."
    return " ".join(filter(None, [answer, message]))


def simplify(out, hi, answer):
    if out["intent"] == "forecast" and "probability_up" in out["evidence"]:
        estimate = out["evidence"]["expected_return"]
        probability = out["evidence"]["probability_up"]
        downside = out["risks"]["downside"]
        return (
            f"{out['horizon']} mein upar jaane ka model estimate {probability:.1%} hai. Estimated return {estimate:.2%} hai. Range ke neeche wale end par {downside:.1%} ka risk hai. Isse bhi zyada nuksaan ho sakta hai."
            if hi
            else f"The model estimates a {probability:.1%} chance of a rise over {out['horizon']}, with an estimated return of {estimate:.2%}. The low end of its range implies {downside:.1%} downside. Larger losses are possible."
        )
    return answer
