"""Optional, constrained explanation selection. No market or profile access."""

import asyncio
import hashlib
import json
import logging
import math
import re
from os import getenv
from threading import Lock
from time import monotonic
from typing import Protocol

import httpx

from app.adapters.credit_budget import reserve
from app.adapters.nse_chat import LOCAL_MODEL, OLLAMA

URL = "https://api.prod.adaptionlabs.ai/api/v1/responses"
NOTICE = "Educational research guidance only. Not personalised investment advice."
SYSTEM = (
    """Select the most helpful approved wording for this verified result in simple English or Hinglish.
Choose plain for a basic explanation or context to clarify uncertainty and limitations.
Prefer context when tone is mixed, a range crosses zero or advanced detail is requested.
Preserve abstention exactly, including the reason. Preserve DEMO/HISTORICAL/DELAYED/LIVE
and other status labels, source and timestamp exactly. The server attaches them verbatim.
Never invent prices, returns or facts, calculate, promise guaranteed profit, recommend
buy/sell/orders, or perform brokerage or trading execution. Explain uncertainty clearly.
The server always includes: """
    + NOTICE
    + """
Return just the selected identifier: plain or context. No punctuation or commentary."""
)
LOG = logging.getLogger("marketprism.explanations")


class Provider(Protocol):
    name: str

    async def select(self, prompt: str) -> str: ...


async def post(url, payload, headers=None):
    if url == URL:
        await asyncio.to_thread(reserve)
    async with httpx.AsyncClient(
        trust_env=False, follow_redirects=False, timeout=None
    ) as client:
        async with client.stream(
            "POST", url, json=payload, headers=headers
        ) as response:
            response.raise_for_status()
            raw = bytearray()
            async for chunk in response.aiter_bytes():
                if len(raw) + len(chunk) > 65536:
                    raise ValueError
                raw.extend(chunk)
            return json.loads(raw)


_choices: dict[bytes, tuple[float, str]] = {}
_cache_lock = Lock()


def hosted_budget():
    return getenv("ADAPTION_BUDGET_DB") == "postgres" or bool(
        getenv("RENDER_EXTERNAL_HOSTNAME")
    )


class AdaptionProvider:
    name = "Adaption"

    async def select(self, prompt):
        model = getenv("ADAPTION_MODEL", "").strip()
        if getenv("ADAPTION_REASONING_MODEL") and json.loads(prompt).get("topic") in (
            "comparison",
            "fundamentals",
            "forecast",
        ):
            model = getenv("ADAPTION_REASONING_MODEL", "").strip()
        key = getenv("ADAPTION_API_KEY", "").strip()
        if hosted_budget() and model != "qwen4-35b-a3b":
            raise ValueError
        if (
            getenv("ADAPTION_ENABLED", "").lower() != "true"
            or not key
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}", model)
        ):
            raise ValueError
        timeout = float(getenv("ADAPTION_TIMEOUT_SECONDS", "20"))
        if not math.isfinite(timeout) or not 0 < timeout <= 60:
            raise ValueError
        if len(prompt.encode()) > 4096:
            raise ValueError
        digest = hashlib.sha256((model + "\0" + prompt).encode()).digest()
        with _cache_lock:
            cached = _choices.get(digest)
            if cached and cached[0] > monotonic():
                return cached[1]

        async def request():
            return await post(
                URL,
                dict(
                    model=model,
                    input=prompt,
                    instructions=SYSTEM,
                    store=False,
                    max_output_tokens=256,
                ),
                {"Authorization": "Bearer " + key},
            )

        async with asyncio.timeout(timeout):
            try:
                data = await request()
            except httpx.ConnectTimeout:
                if hosted_budget():
                    raise
                # Only retry a failed connection, never an ambiguous submitted request.
                await asyncio.sleep(0.1)
                data = await request()
        if (
            data.get("status") != "completed"
            or data.get("error")
            or data.get("model") != model
        ):
            raise ValueError
        output = [item for item in data["output"] if item["type"] != "reasoning"]
        (message,) = output
        (part,) = message["content"]
        if (
            message["type"] != "message"
            or message.get("role") != "assistant"
            or part["type"] != "output_text"
        ):
            raise ValueError
        choice = part["text"].strip()
        if choice not in ("plain", "context"):
            raise ValueError
        with _cache_lock:
            if len(_choices) >= 128:
                _choices.pop(next(iter(_choices)))
            _choices[digest] = (monotonic() + 300, choice)
        return choice


class OllamaProvider:
    name = "Local"

    async def select(self, prompt):
        async with asyncio.timeout(12):
            data = await post(
                OLLAMA,
                dict(
                    model=LOCAL_MODEL,
                    stream=False,
                    think=False,
                    messages=[
                        dict(role="system", content=SYSTEM),
                        dict(role="user", content=prompt),
                    ],
                    options=dict(temperature=0, num_predict=16),
                ),
            )
        if (
            data.get("done") is not True
            or data.get("model") != LOCAL_MODEL
            or data.get("done_reason") != "stop"
            or "error" in data
        ):
            raise ValueError
        return data["message"]["content"]


class SafeFallbackProvider:
    name = "Fallback"

    async def select(self, prompt):
        return "abstain"


async def choose(prompt: str, status: str) -> tuple[str, str]:
    providers: list[Provider] = []
    if (
        getenv("ADAPTION_ENABLED", "").lower() == "true"
        and getenv("ADAPTION_API_KEY", "").strip()
        and getenv("ADAPTION_MODEL", "").strip()
    ):
        providers.append(AdaptionProvider())
    if (
        not hosted_budget()
        and getenv("EXPLANATION_LOCAL_ENABLED", "true").lower() == "true"
    ):
        providers.append(OllamaProvider())
    providers.append(SafeFallbackProvider())
    for provider in providers:
        start = monotonic()
        success = False
        try:
            result = (await provider.select(prompt)).strip()
            if result not in (
                ("abstain",)
                if isinstance(provider, SafeFallbackProvider)
                else ("plain", "context")
            ):
                raise ValueError
            success = True
            return provider.name, result
        except Exception:
            # SDK/transport exceptions may include request details. Never serialize them.
            continue
        finally:
            LOG.info(
                "provider=%s success=%s latency_ms=%d data_status=%s",
                provider.name,
                success,
                round((monotonic() - start) * 1000),
                status,
            )
    return "Fallback", "abstain"
