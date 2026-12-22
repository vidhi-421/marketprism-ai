from uuid import uuid4

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.api.routes import reply, router

app = FastAPI(openapi_url=None, redirect_slashes=False)
app.include_router(router)


@app.middleware("http")
async def identify(request, call_next):
    request.state.id = str(uuid4())
    try:
        response = await call_next(request)
    except Exception:
        response = await error(request, HTTPException(500, "Internal error"))
    response.headers["X-Request-ID"] = request.state.id
    return response


@app.exception_handler(RequestValidationError)
@app.exception_handler(HTTPException)
async def error(request, exc):
    status = getattr(exc, "status_code", 422)
    message = getattr(exc, "detail", "Invalid request parameter")
    return JSONResponse(
        jsonable_encoder(
            reply(
                request,
                abstained=True,
                error=dict(code=f"HTTP_{status}", message=message),
            )
        ),
        status_code=status,
    )
