"""Read-only evidence extraction. No document content or identities go to a model."""

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from app.adapters.whatsapp import CATEGORY_TEMPLATES


class Extract(BaseModel, extra="forbid"):
    isin: str
    reference: str = Field(min_length=1, max_length=100)
    kind: Literal["annual", "quarterly", "earnings", "disclosure", "research"]
    page: int = Field(gt=0)
    published: AwareDatetime
    received: AwareDatetime
    text: str = Field(min_length=5, max_length=1500)


def documents(isin: str, cutoff: datetime, query: str):
    if os.getenv("RESEARCH_DOCUMENTS_AUTHORIZED") != "true":
        return []
    try:
        with Path(os.environ["RESEARCH_DOCUMENTS_PATH"]).open("rb") as f:
            raw = f.read(2_000_001)
        if (
            len(raw) > 2_000_000
            or hashlib.sha256(raw).hexdigest()
            != os.environ["RESEARCH_DOCUMENTS_SHA256"]
        ):
            return []
        docs = [Extract.model_validate(v) for v in json.loads(raw)]
    except (ValueError, TypeError, KeyError, OSError, RecursionError):
        return []
    terms = set(re.findall(r"[a-z0-9]+", query.lower())) - {
        "the",
        "in",
        "and",
        "from",
        "show",
        "me",
        "report",
        "document",
        "ka",
        "mein",
        "about",
    }
    ranked = []
    for d in docs:
        if d.isin != isin or not d.published <= d.received <= cutoff:
            continue
        score = len(
            terms.intersection(re.findall(r"[a-z0-9]+", d.kind + " " + d.text.lower()))
        )
        if score or not terms:
            ranked.append((score, d))
    return [
        d
        for _, d in sorted(
            ranked, key=lambda pair: (pair[0], pair[1].published), reverse=True
        )[:3]
    ]


def news_evidence(items):
    groups = {"positive": 0, "negative": 0, "neutral": 0}
    events = []
    for row in items:
        score = row.get("sentiment_score")
        if score is None:
            continue
        groups["positive" if score > 0 else "negative" if score < 0 else "neutral"] += 1
        title = row.get("headline", "")
        tag = next(
            (
                label
                for label, pattern in (
                    ("earnings", r"earnings|quarterly results|net profit"),
                    ("capital action", r"dividend|split|bonus shares|rights issue"),
                    ("regulatory", r"sebi|penalty|regulatory"),
                    ("transaction", r"merger|acquisition|divestment"),
                )
                if re.search(pattern, title, re.I)
            ),
            "other",
        )
        events.append(
            dict(
                event=tag,
                headline=title,
                source=row["source"],
                published=row["published_at"],
                received=row["received_at"],
                tier=row["source_tier"],
            )
        )
    return groups, events[:4]


def draft(data, status, source, stamp, answer, hi, note):
    """Only render a preview. No subscriber lookup, outbox or dispatch."""
    category = {
        "change": "forecast_revision",
        "news": "news",
        "risk": "watchlist",
        "trend": "watchlist",
        "quote": "watchlist",
        "forecast": "watchlist",
        "sector": "watchlist",
    }.get(data["intent"])
    if (
        not category
        or not data.get("isin")
        or status not in ("HISTORICAL", "DELAYED", "LIVE", "NSE_DELAYED")
    ):
        return None
    fields = [
        data["isin"],
        data["exchange"],
        data["intent"],
        data["horizon"],
        status,
        source,
        str(stamp),
        data.get("model_version"),
        {k: v for k, v in data.get("evidence", {}).items() if k != "factors"},
    ]
    key = hashlib.sha256(
        json.dumps(fields, sort_keys=True, default=str).encode()
    ).hexdigest()
    body = answer
    if data["intent"] == "news":
        n = data["evidence"]["headlines"]
        body = (
            f"{n} headlines. Sirf research ke liye."
            if hi
            else f"{n} headlines. Research context only."
        )
    if note and not note.abstained:
        body += " " + (note.hinglish if hi else note.english)
    heading = f"{status} · {data['exchange']} {data['symbols'][0]} · {stamp} · {source}"
    return dict(
        category=category,
        template=CATEGORY_TEMPLATES[category],
        idempotency_key=key,
        body=(heading + " — " + body)[:800],
        sent=False,
        delivery_enabled=False,
        whatsapp_enabled=False,
    )
