import json
import logging
import os
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.adapters.provider import configured, demo_mode
from app.api import (
    analytics,
    analyzer,
    chat,
    desk,
    forecast,
    hooks,
    intelligence,
    notifications,
    planning,
    private,
    risk,
)
from app.api.routes import reply, router
from app.config import allowed_origins

app = FastAPI(version="1.0.0", openapi_url=None, redirect_slashes=False)
app.include_router(router)
app.include_router(analytics.router)
app.include_router(analyzer.router)
app.include_router(intelligence.router)
app.include_router(forecast.router)
app.include_router(desk.router)
app.include_router(risk.router)
app.include_router(planning.router)
app.include_router(chat.router)
app.include_router(private.router)
app.include_router(notifications.router)
app.include_router(hooks.router)


@app.middleware("http")
async def identify(request, call_next):
    start = monotonic()
    request.state.id = str(uuid4())
    try:
        if request.url.path != "/health" and (
            demo_mode()
            or os.getenv("MARKET_DATA_PROVIDER", "").strip().lower()
            not in ("", "archive", "demo")
        ):
            configured()
        if request.method != "OPTIONS":
            private.identify(request)
            if not demo_mode() and request.query_params.get("source") == "demo":
                raise HTTPException(422, "Only verified sources are available")
        response = await call_next(request)
    except HTTPException as exc:
        response = await error(request, exc)
    except Exception:
        response = await error(request, HTTPException(500, "Internal error"))
    response.headers["X-Request-ID"] = request.state.id
    if request.url.path.startswith("/v1/"):
        response.headers["Cache-Control"] = "no-store"
    logging.getLogger("uvicorn.error").info(
        json.dumps(
            dict(
                request_id=request.state.id,
                route=getattr(request.scope.get("route"), "path", "unknown"),
                method=request.method,
                status=response.status_code,
                elapsed_ms=round(1000 * (monotonic() - start)),
                data_status=getattr(
                    request.state,
                    "chat_status",
                    "DEMO" if demo_mode() else "UNAVAILABLE",
                ),
            )
        )
    )
    return response


@app.exception_handler(RequestValidationError)
@app.exception_handler(HTTPException)
async def error(request, exc):
    status = getattr(exc, "status_code", 422)
    message = getattr(exc, "detail", "Invalid request parameter")
    if request.url.path == "/v1/forecast" or request.url.path.startswith(
        ("/v1/planning/", "/v1/mutual-funds")
    ):
        request.state.chat_status = "UNAVAILABLE"
        return JSONResponse(
            dict(
                request_id=request.state.id,
                data_status="UNAVAILABLE",
                abstained=True,
                error=dict(code=f"HTTP_{status}", message=message),
            ),
            status_code=status,
        )
    if (
        request.url.path.startswith("/v1/desk/")
        or request.url.path.startswith("/v1/securities")
        and (
            request.url.path.endswith(("/quote", "/analysis", "/risk-guidance"))
            or request.query_params.get("source", "demo") != "demo"
        )
    ):
        request.state.chat_status = "UNAVAILABLE"
        return JSONResponse(
            dict(
                request_id=request.state.id,
                source="Upstox Analytics"
                if request.url.path.endswith("/quote")
                or (
                    request.query_params.get("source") == "upstox"
                    and not request.url.path.endswith("/analysis")
                )
                else "Imported coverage",
                data_status="UNAVAILABLE",
                source_status="UNAVAILABLE",
                available=False,
                abstained=True,
                reliability_status="ABSTAINED",
                source_timestamp=None,
                received_timestamp=None,
                delay_seconds=None,
                disclaimer="Research only. No verified data available.",
                error=dict(code=f"HTTP_{status}", message=message),
            ),
            status_code=status,
        )
    return JSONResponse(
        jsonable_encoder(
            reply(
                request,
                abstained=True,
                reliability_status=(getattr(exc, "headers", None) or {}).get(
                    "X-Reliability",
                    "UNAVAILABLE" if message == "Database unavailable" else "ABSTAINED",
                ),
                error=dict(code=f"HTTP_{status}", message=message),
            )
        ),
        status_code=status,
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_methods=["GET", "PUT", "DELETE", "POST"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["X-Request-ID"],
)
