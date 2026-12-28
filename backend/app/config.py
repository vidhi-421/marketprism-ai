import json
import re
from datetime import datetime
from os import getenv
from urllib.parse import urlsplit
from uuid import UUID

EVENT = datetime.fromisoformat("2026-03-31T10:00:00Z")
RECEIVED = EVENT.replace(second=1)
MAX_AGE = int(getenv("MAX_AGE_SECONDS", "60"))
VERSION = "demo-persistence-v3"


def allowed_origins():
    production = getenv("APP_ENV", "development") != "development"
    default = "" if production else "http://localhost:3000,http://127.0.0.1:3000"
    if getenv("RENDER_EXTERNAL_HOSTNAME") == "marketprism-ai.onrender.com":
        default = "https://marketprism-ai-frontend.vercel.app"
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


def validate_environment():
    if MAX_AGE < 0:
        raise ValueError("MAX_AGE_SECONDS cannot be negative")
    seen = set()
    for key in ("PRIVATE_USERS", "HOOK_USERS"):
        users = json.loads(getenv(key, "{}"))
        if not isinstance(users, dict) or len(users) > 3:
            raise ValueError("Invalid pilot configuration")
        for uid, digest in users.items():
            if (
                str(UUID(uid)) != uid
                or not re.fullmatch("[0-9a-f]{64}", digest)
                or digest in seen
            ):
                raise ValueError("Invalid pilot account")
            seen.add(digest)
    if getenv("APP_ENV", "development") != "development" and (
        not getenv("DATABASE_URL") or not json.loads(getenv("PRIVATE_USERS", "{}"))
    ):
        raise ValueError("Production requires database and private users")
    if getenv("RENDER_EXTERNAL_HOSTNAME") == "marketprism-ai.onrender.com" and getenv(
        "DATABASE_URL"
    ):
        from psycopg.conninfo import conninfo_to_dict

        from app.db.target import target

        ref = "jfqtnyhptkoltrywiqvo"
        try:
            params = conninfo_to_dict(getenv("DATABASE_URL", ""))
            safe = (
                getenv("APP_ENV") == "production"
                and getenv("SUPABASE_URL", "").rstrip("/")
                == f"https://{ref}.supabase.co"
                and target() == "supabase"
                and params.get("user") == "marketprism_render." + ref
                and params.get("host", "").endswith(".pooler.supabase.com")
                and params.get("dbname") == "postgres"
                and not params.get("options")
            )
        except Exception:
            safe = False
        if not safe:
            raise ValueError("Restricted Render configuration required")


validate_environment()
