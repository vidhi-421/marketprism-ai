from datetime import datetime
from os import getenv
from urllib.parse import urlsplit

EVENT = datetime.fromisoformat("2026-03-31T10:00:00Z")
RECEIVED = EVENT.replace(second=1)
MAX_AGE = int(getenv("MAX_AGE_SECONDS", "60"))
VERSION = "demo-persistence-v3"


def allowed_origins():
    production = getenv("APP_ENV", "development") != "development"
    default = "" if production else "http://localhost:3000,http://127.0.0.1:3000"
    origins = []
    for value in getenv("CORS_ORIGINS", default).split(","):
        origin = value.strip()
        if not origin:
            continue
        parsed = urlsplit(origin)
        if (
            not parsed.hostname
            or "*" in origin
            or parsed.username is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.scheme not in (["https"] if production else ["http", "https"])
        ):
            raise ValueError("Invalid CORS origin")
        origins.append(origin)
    return origins


DISCLAIMER = "Illustrative demo only. No guaranteed returns. Not investment advice."
