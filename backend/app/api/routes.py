from fastapi import APIRouter, Request

from app.config import EVENT, RECEIVED, VERSION

router = APIRouter()


def reply(request, **fields):
    return dict(
        request_id=request.state.id,
        data_status="DEMO",
        source_status="DEMO",
        source="local synthetic fixture",
        source_timestamp=EVENT,
        received_timestamp=RECEIVED,
        model_version=VERSION,
        disclaimer="Illustrative demo only. No guaranteed returns. Not investment advice.",
        **fields,
    )


@router.get("/health")
def health(request: Request):
    return reply(request, status="ok")


@router.get("/ready")
def ready(request: Request):
    return reply(request, status="ready")
