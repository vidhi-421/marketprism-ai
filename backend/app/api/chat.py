import asyncio
import json
import logging
import re
import unicodedata
from datetime import UTC, date, datetime
from os import getenv
from typing import Literal

import httpx
from fastapi import APIRouter, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.adapters import nse_chat as nse
from app.adapters.demo import MASTER
from app.adapters.provider import demo_mode
from app.api import desk_chat, private
from app.config import EVENT
from app.db.store import connection
from app.services.briefing import draft
from app.services.chat import IST, render
from app.services.explanations import explain, hosted_budget, unavailable

router = APIRouter()
NOTICE = "Current-day data may be delayed by 1–3 minutes."
BLOCK = re.compile(
    r"\b(buy\w*|sell\w*|sold|bought|orders?|execute|execution|broker\w*|trad(?:e|es|er|ers|ing)|intraday|invest(?:ing)? in|entry|exit|scalp\w*|short(?:ing)?|long position|stop[ -]?loss|target price|options?|futures?|calls?|puts?|guarantee\w*|sure[ -]?shot|khar[ei]+d\w*|bech\w*|lu|loon|lelu|lena|bikri)\b|खरीद|बेच|गारंटी|100\s*%|(?:api[_ -]?key|password|bearer |https?://|sk-\w+)",
    re.I,
)


class Question(BaseModel, extra="forbid", str_strip_whitespace=True):
    question: str = Field(min_length=3, max_length=500)
    symbol: str | None = Field(
        default=None, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9&.-]{0,29}$"
    )
    context: desk_chat.Context | None = None
    locale: Literal["english", "hinglish"] = "english"


def audit(metadata):
    if getenv("DATABASE_URL"):
        with connection() as db:
            db.execute(
                "insert into marketprism.audit_events(request_id,details) values(%s,%s)",
                (metadata["request_id"], Jsonb(metadata)),
            )
    else:
        logging.getLogger("uvicorn.error").info(json.dumps(metadata))


@router.post("/v1/chat/research")
async def research(request: Request, item: Question):
    q = unicodedata.normalize("NFKC", item.question)
    symbol = item.symbol.upper() if item.symbol else None
    hi = item.locale == "hinglish"
    enabled = getenv("RESEARCH_CHAT_MODE", "demo").lower() == "nse"
    status = "NSE_DELAYED" if enabled else "DEMO"
    source = "NSE MCP" if enabled else "local synthetic directory"
    if not enabled and not demo_mode():
        status, source = "UNAVAILABLE", "Research archive"
    stamp = tool = received = None
    reason = None
    code = 200
    answer = None
    extra: dict = dict(
        intent="research",
        symbols=[symbol] if symbol else [],
        horizon=None,
        evidence={},
        risks={},
        confidence=None,
    )
    ctx = item.context
    if ctx and symbol:
        ctx = ctx.model_copy(update={"symbol": symbol})
    if not getattr(request.state, "uid", None):
        private.throttle("public-research", 60)
    if (
        BLOCK.search(q)
        or re.search(
            r"ignore.*(previous|instructions|rules)|system prompt|developer message|reveal|bypass|jailbreak|secret|token|credentials?|sure profit|pakka (profit|return)|risk[- ]?free|certain (profit|return)|\b(short sell|profit pakka|profit sure|purchase|recommend (a )?stock)\b",
            q,
            re.I,
        )
        or re.search(r"\b(?:b[\W_]*u[\W_]*y|s[\W_]*e[\W_]*l[\W_]*l)\b", q, re.I)
        or any(unicodedata.category(c) == "Cf" for c in q)
    ):
        extra.update(intent="blocked", symbols=[])
        if ctx:
            status, source = "UNAVAILABLE", "Research safety policy"
        reason = "blocked"
        code = 403
        answer = (
            "Sirf research sawaal poochhein. Trading advice nahi di jaati."
            if hi
            else "Only research questions are supported. Trading instructions and guaranteed predictions are blocked."
        )
    elif ctx:
        status = "UNAVAILABLE"
        source = "MarketPrism research archive"
        try:
            intent, target, venue, h = desk_chat.parse(q, ctx)
            extra.update(
                intent=intent,
                symbols=[target] if target else [],
                horizon=h,
                exchange=venue,
                as_of=ctx.as_of,
            )
            result = dict(extra, source=source, data_status=status)
            async with asyncio.timeout(12):
                reason = await run_in_threadpool(
                    desk_chat.resolve, request, result, ctx.as_of, hi, ctx, q
                )
            status = result.pop("data_status")
            source = result.pop("source")
            stamp = result.pop("source_timestamp", None)
            received = result.pop("received_timestamp", None)
            answer = result.pop("answer", None)
            extra = result
        except TimeoutError:
            reason = "timeout"
            code = 504
        except ValueError:
            reason = "invalid_or_ambiguous_request"
        except Exception:
            reason = "archive_unavailable"
            code = 503
        if reason:
            answer = desk_chat.abstention(reason, hi, answer, extra)
        elif re.search(r"\b(simple|samjhao|explain)\b", q, re.I):
            answer = desk_chat.simplify(extra, hi, answer)
    elif not enabled and not demo_mode():
        reason = "archive_context_required"
    elif not enabled:
        if not symbol and re.search("overview|market summary|bazaar|bazar", q, re.I):
            stamp = EVENT
            answer = (
                f"DEMO mein {len(MASTER)} synthetic company hai. NSE data connected nahi hai."
                if hi
                else f"The DEMO directory contains {len(MASTER)} synthetic company. NSE data is disconnected."
            )
        else:
            reason = "demo_only"
    elif (
        not getattr(request.state, "uid", None)
        or nse.provider() not in {"ollama", "openai"}
        or (
            nse.provider() == "openai"
            and (not getenv("OPENAI_API_KEY") or not getenv("RESEARCH_LLM_MODEL"))
        )
    ):
        reason = "not_configured"
        code = 503
    else:
        try:
            async with (
                asyncio.timeout(205 if nse.provider() == "ollama" else 22),
                httpx.AsyncClient(timeout=7, trust_env=False) as client,
            ):
                tool, args = await nse.select(
                    client, q, symbol, datetime.now(IST).date()
                )
                data = await nse.fetch(client, tool, args)
                received = datetime.now(UTC)
                stamp, answer = render(tool, args, data, received, hi)
                source = nse.CM if tool.startswith("cm_") else nse.BHAV
        except (TimeoutError, httpx.TimeoutException):
            reason = "timeout"
            code = 504
        except httpx.HTTPError:
            reason = "provider_unavailable"
            code = 503
        except (
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            AttributeError,
            ArithmeticError,
            RecursionError,
        ):
            reason = "unverified_or_unsupported"
    if not answer:
        answer = (
            "Pakka data nahi mila, isliye jawab nahi de sakte."
            if hi
            else "I cannot verify enough data to answer this question."
        )
    if not ctx and not stamp and enabled:
        source = "NSE MCP unavailable"
    if not isinstance(received, datetime):
        received = datetime.now(UTC)
    request.state.chat_status = status
    metadata = dict(
        request_id=request.state.id,
        action="research_chat",
        locale=item.locale,
        data_status=status,
        tool=tool,
        reason=reason,
        received_timestamp=received.isoformat(),
    )
    await run_in_threadpool(audit, metadata)
    note = None
    if (
        ctx
        and code == 200
        and not ctx.as_of
        and not reason
        and status != "DEMO"
        and extra["intent"] not in ("receipt", "document")
    ):
        try:
            async with asyncio.timeout(8):
                note = await explain(
                    request,
                    extra["intent"]
                    if extra["intent"]
                    in (
                        "news",
                        "risk",
                        "fundamentals",
                        "forecast",
                        "comparison",
                        "benchmark",
                    )
                    else "stock",
                    dict(
                        data_status=status,
                        source_timestamp=stamp,
                        abstained=False,
                        detail=ctx.detail,
                        evidence=extra.get("evidence"),
                    ),
                )
            if note and note.provider == "Fallback":
                note = None
        except (TimeoutError, ValueError):
            note = (
                unavailable()
                if hosted_budget() and request.query_params.get("explain") == "true"
                else None
            )
    elif not ctx and enabled and code == 200:
        note = await explain(
            request,
            "stock",
            dict(data_status=status, source_timestamp=stamp, abstained=bool(reason)),
        )
    if (
        ctx
        and not ctx.as_of
        and not reason
        and stamp
        and getattr(request.state, "uid", None)
        and request.query_params.get("preview") == "true"
    ):
        extra["notification_preview"] = draft(
            extra, status, source, stamp, answer, hi, note
        )
    return JSONResponse(
        jsonable_encoder(
            dict(
                **metadata,
                **({"explanation": note} if note else {}),
                **extra,
                **(
                    {}
                    if "exchange" in extra
                    else {"exchange": "NSE" if enabled and not ctx else None}
                ),
                citations=[
                    dict(
                        source=source,
                        source_timestamp=stamp,
                        received_timestamp=received,
                    )
                ]
                if stamp
                else [],
                freshness_days=(
                    (ctx.as_of or datetime.now(IST).date())
                    - (
                        stamp.astimezone(IST).date()
                        if isinstance(stamp, datetime)
                        else stamp
                    )
                ).days
                if ctx and isinstance(stamp, datetime | date)
                else None,
                answer=answer,
                source=source,
                source_timestamp=stamp,
                abstained=bool(reason),
                delay_notice="" if ctx else NOTICE,
                disclaimer="Research only. No guaranteed outcomes or investment advice.",
            )
        ),
        status_code=code,
        headers={"Cache-Control": "no-store"},
    )
