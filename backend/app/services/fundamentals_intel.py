"""Deterministic fundamental ratios, event-study CAR, and news intelligence.

Never invents financial statements, news items, or causal claims.
Lexicon sentiment is explicitly labelled as a lightweight baseline (not FinBERT).
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime, timedelta
from math import sqrt
from statistics import fmean, stdev

POSITIVE_TERMS = frozenset(
    {
        "profit",
        "growth",
        "dividend",
        "surge",
        "record",
        "upgrade",
        "approval",
        "expansion",
        "beat",
    }
)
NEGATIVE_TERMS = frozenset(
    {
        "loss",
        "decline",
        "downgrade",
        "penalty",
        "default",
        "litigation",
        "fraud",
        "cut",
        "miss",
    }
)
SOURCE_CREDIBILITY = {
    "exchange_filing": 1.0,
    "regulatory": 0.95,
    "verified_wire": 0.80,
    "financial_press": 0.65,
    "unverified": 0.25,
}
SECTOR_CHECKLISTS = {
    "banking": [
        "net_interest_margin",
        "gnpa_ratio",
        "capital_adequacy",
        "roe",
        "cost_to_income",
    ],
    "it": [
        "operating_margin",
        "fcf_conversion",
        "revenue_growth",
        "roe",
        "client_concentration",
    ],
    "manufacturing": [
        "ebitda_margin",
        "debt_to_equity",
        "asset_turnover",
        "roce",
        "working_capital",
    ],
    "general": [
        "net_margin",
        "roe",
        "debt_to_equity",
        "current_ratio",
        "earnings_quality_ratio",
    ],
}


def _safe_div(num: float | None, denom: float | None) -> float | None:
    if num is None or denom is None or denom == 0:
        return None
    return num / denom


def financial_ratios(statement: dict) -> dict:
    """Compute core ratios and earnings quality without fabricating missing inputs."""
    rev = statement.get("revenue")
    op_inc = statement.get("operating_income")
    net_inc = statement.get("net_income")
    equity = statement.get("shareholders_equity")
    assets = statement.get("total_assets")
    debt = statement.get("total_debt")
    curr_assets = statement.get("current_assets")
    curr_liab = statement.get("current_liabilities")
    interest = statement.get("interest_expense")
    ocf = statement.get("operating_cash_flow")
    accruals = (net_inc - ocf) if net_inc is not None and ocf is not None else None
    return dict(
        net_margin=_safe_div(net_inc, rev),
        operating_margin=_safe_div(op_inc, rev),
        roe=_safe_div(net_inc, equity) if (equity is None or equity > 0) else None,
        roa=_safe_div(net_inc, assets),
        debt_to_equity=_safe_div(debt, equity)
        if (equity is None or equity > 0)
        else None,
        current_ratio=_safe_div(curr_assets, curr_liab),
        interest_coverage=_safe_div(op_inc, interest)
        if (interest is None or interest > 0)
        else None,
        earnings_quality_ratio=_safe_div(ocf, net_inc)
        if (net_inc is not None and net_inc > 0)
        else None,
        accruals_to_assets=_safe_div(accruals, assets),
    )


def sector_evaluation(sector: str | None, metrics: dict) -> dict:
    key = (sector or "").strip().lower()
    profile = (
        "banking"
        if any(k in key for k in ("bank", "nbfc", "finance"))
        else "it"
        if any(k in key for k in ("it", "software", "tech"))
        else "manufacturing"
        if any(k in key for k in ("auto", "steel", "cement", "pharma", "industrial"))
        else "general"
    )
    required = SECTOR_CHECKLISTS[profile]
    present = [m for m in required if metrics.get(m) is not None]
    missing = [m for m in required if metrics.get(m) is None]
    return dict(
        profile=profile,
        required_metrics=required,
        available_metrics=present,
        missing_metrics=missing,
        completeness=len(present) / len(required),
    )


def valuation_scenarios(
    *,
    eps: float | None = None,
    multiples: tuple[float, float, float] = (12.0, 16.0, 20.0),
    fcf: float | None = None,
    growth: float = 0.08,
    terminal_growth: float = 0.03,
    wacc: float = 0.11,
    years: int = 5,
    shares: float | None = None,
) -> dict:
    """Deterministic bear/base/bull valuation scenarios (never guaranteed target prices)."""
    out: dict = dict(
        evidence="SCENARIO_ONLY",
        disclaimer="Hypothetical sensitivity scenario only. Not a target price or advice.",
    )
    if eps is not None and eps > 0:
        out["pe_scenarios"] = {
            name: round(eps * mult, 2)
            for name, mult in zip(("bear", "base", "bull"), multiples)
        }
    if fcf is not None and fcf > 0 and shares and shares > 0:
        if terminal_growth >= wacc or wacc <= 0 or years < 1:
            raise ValueError(
                "DCF requires wacc > terminal_growth and positive discount rate"
            )
        pv = 0.0
        cf = fcf
        for t in range(1, years + 1):
            cf *= 1.0 + growth
            pv += cf / ((1.0 + wacc) ** t)
        tv = (cf * (1.0 + terminal_growth)) / (wacc - terminal_growth)
        pv_tv = tv / ((1.0 + wacc) ** years)
        out["dcf_per_share"] = round((pv + pv_tv) / shares, 2)
        out["dcf_assumptions"] = dict(
            growth=growth, terminal_growth=terminal_growth, wacc=wacc, years=years
        )
    return out


def event_study_car(
    returns: list[float],
    event_index: int,
    *,
    est_window: int = 60,
    pre: int = 2,
    post: int = 5,
) -> dict:
    """Mean-adjusted abnormal return event study with strict pre-event estimation window.

    Reports Student-t p-value (df = est_window - 1) and flags event-induced
    volatility jumps (>1.5x) that invalidate constant-variance assumptions.
    """
    from scipy.stats import t as student_t

    est_end = event_index - pre
    est_start = est_end - est_window
    win_end = event_index + post + 1
    if est_start < 0 or win_end > len(returns) or est_window < 20:
        return dict(abstained=True, reason="insufficient_event_window")
    estimation = returns[est_start:est_end]
    expected_r = fmean(estimation)
    sigma = stdev(estimation)
    if sigma <= 0:
        return dict(abstained=True, reason="zero_estimation_volatility")
    window = returns[est_end:win_end]
    ars = [r - expected_r for r in window]
    car = sum(ars)
    df = len(estimation) - 1
    t_stat = car / (sigma * sqrt(len(window)))
    p_val = float(2.0 * student_t.sf(abs(t_stat), df))
    ev_sigma = stdev(window) if len(window) >= 2 else 0.0
    vol_ratio = ev_sigma / sigma if sigma > 0 else None
    var_warning = vol_ratio is not None and vol_ratio > 1.5
    return dict(
        abstained=False,
        estimation_samples=len(estimation),
        degrees_of_freedom=df,
        expected_daily_return=expected_r,
        window_length=len(window),
        abnormal_returns=ars,
        car=car,
        t_stat=t_stat,
        p_value=p_val,
        event_vol_ratio=vol_ratio,
        variance_shift_warning=var_warning,
        statistically_notable=abs(t_stat) >= 2.0 and not var_warning,
        disclaimer="Statistical association only; does not establish causation or handle cross-sectional clustering.",
    )


def _norm_title(text: str) -> str:
    cleaned = re.sub(r"[\W_]+", " ", (text or "").casefold()).strip()
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:16]


def analyze_news_batch(
    items: list[dict],
    *,
    as_of: datetime,
    symbol: str = "",
    sector: str = "",
) -> dict:
    """Deduplicate, credibility-weight, point-in-time filter, and lexicon-score news."""
    if as_of.utcoffset() is None:
        raise ValueError("Timezone-aware as_of timestamp required")
    as_of = as_of.astimezone(UTC)
    seen_hashes: set[str] = set()
    stale_blocked = 0
    late_receipts = 0
    kept = []
    duplicates = 0
    future_blocked = 0
    tokens_sym = symbol.lower()
    tokens_sec = sector.lower()
    for raw in items:
        pub = raw.get("published_at")
        if not isinstance(pub, datetime) or pub.utcoffset() is None:
            continue
        pub = pub.astimezone(UTC)
        if pub > as_of:
            future_blocked += 1
            continue
        if as_of - pub > timedelta(days=7):
            stale_blocked += 1
            continue
        received = raw.get("received_at", pub)
        if (
            not isinstance(received, datetime)
            or received.utcoffset() is None
            or not pub <= received <= as_of
        ):
            late_receipts += 1
            continue
        title = (raw.get("headline") or "").strip()
        if not any(c.isalnum() for c in title) or title.casefold() == "[removed]":
            continue
        h = _norm_title(title)
        if h in seen_hashes:
            duplicates += 1
            continue
        seen_hashes.add(h)
        words = set(re.findall(r"[a-z]+", title.lower()))
        pos = len(words & POSITIVE_TERMS)
        neg = len(words & NEGATIVE_TERMS)
        sentiment = (pos - neg) / (pos + neg) if (pos + neg) else 0.0
        tier = raw.get("source_tier", "unverified")
        cred = SOURCE_CREDIBILITY.get(tier, 0.25)
        low_title = title.lower()
        rel = 0.2
        if tokens_sym and tokens_sym in low_title:
            rel += 0.6
        if tokens_sec and tokens_sec in low_title:
            rel += 0.2
        age_days = (as_of - pub).total_seconds() / 86400.0
        kept.append(
            dict(
                headline=title,
                source=raw.get("source", "unknown"),
                source_tier=tier,
                credibility=cred,
                sentiment_score=sentiment,
                sentiment_method="lexicon_baseline",
                relevance=min(1.0, rel),
                published_at=pub.isoformat(),
                received_at=received.isoformat() if "received_at" in raw else None,
                age_days=round(age_days, 2),
                stale=age_days > 7.0,
            )
        )
    weighted = (
        sum(x["sentiment_score"] * x["credibility"] * x["relevance"] for x in kept)
        / max(1e-9, sum(x["credibility"] * x["relevance"] for x in kept))
        if kept
        else None
    )
    return dict(
        method="lexicon_baseline",
        items=kept,
        duplicates_removed=duplicates,
        future_items_blocked=future_blocked,
        stale_items_blocked=stale_blocked,
        invalid_receipts_blocked=late_receipts,
        explanatory_only=True,
        weighted_sentiment=weighted,
        disclaimer="Deterministic lexicon baseline (not FinBERT). Verify primary filings directly.",
    )


def fuse_point_in_time_features(
    *,
    as_of: datetime,
    technical: dict,
    fundamentals: list[dict],
    macro: list[dict],
    sentiment_items: list[dict],
) -> dict:
    """Fuse technical, fundamental, macro, and news features with strict known_at <= as_of."""
    if as_of.utcoffset() is None:
        raise ValueError("Timezone-aware as_of timestamp required")

    def latest_known(records: list[dict]) -> dict | None:
        eligible = [
            r
            for r in records
            if isinstance(r.get("known_at"), datetime)
            and r["known_at"].utcoffset() is not None
            and r["known_at"] <= as_of
        ]
        if not eligible:
            return None
        return max(eligible, key=lambda r: r["known_at"])

    f_rec = latest_known(fundamentals)
    m_rec = latest_known(macro)
    s_res = analyze_news_batch(sentiment_items, as_of=as_of)
    return dict(
        as_of=as_of.isoformat(),
        technical=technical,
        fundamental=f_rec.get("values") if f_rec else None,
        fundamental_known_at=f_rec["known_at"].isoformat() if f_rec else None,
        macro=m_rec.get("values") if m_rec else None,
        macro_known_at=m_rec["known_at"].isoformat() if m_rec else None,
        sentiment=s_res["weighted_sentiment"],
        sentiment_explanatory_only=True,
        news_count=len(s_res["items"]),
        future_news_blocked=s_res["future_items_blocked"],
    )


def combined_research_note(
    *,
    symbol: str,
    data_status: str,
    trend: str | None,
    abstained: bool,
    news_count: int = 0,
) -> dict:
    """Deterministic bilingual research note (zero LLM or paid API dependency)."""
    en_trend = trend or "insufficient evidence"
    en_state = (
        "Forecast withheld due to strict evidence gates."
        if abstained
        else "Research signal meets minimum historical gates."
    )
    hi_state = (
        "Kaafi evidence na hone ke kaaran forecast roka gaya hai."
        if abstained
        else "Research signal historical gates par khara hai."
    )
    return dict(
        english=f"{symbol} [{data_status}]: Trend is {en_trend}. {en_state} Verified news items considered: {news_count}.",
        hinglish=f"{symbol} [{data_status}]: Trend {en_trend} hai. {hi_state} {news_count} verified news items dekhe gaye.",
        disclaimer="Educational research only. Not investment advice.",
    )
