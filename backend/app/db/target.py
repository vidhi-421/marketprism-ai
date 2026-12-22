"""Validate the SQL target without contacting the Supabase Data API."""

import re
from os import getenv

from fastapi import HTTPException
from psycopg import Error
from psycopg.conninfo import conninfo_to_dict

LOCAL = {"localhost", "127.0.0.1", "::1", "postgres"}


def target():
    url = getenv("DATABASE_URL", "")
    project = getenv("SUPABASE_URL", "").rstrip("/")
    if not url:
        if project or getenv("SUPABASE_SERVICE_ROLE_KEY"):
            raise HTTPException(503, "Missing project database configuration")
        return "memory"
    try:
        params = conninfo_to_dict(url)
    except Error:
        raise HTTPException(503, "Invalid database configuration") from None
    host = params.get("host", "")
    if not any(
        params.get(k) or getenv("PG" + k.upper()) for k in ("hostaddr", "service")
    ):
        if host in LOCAL and not project and not getenv("SUPABASE_SERVICE_ROLE_KEY"):
            return "local"
        match = re.fullmatch(r"https://([a-z0-9]+)\.supabase\.co", project)
        if match:
            ref = match[1]
            direct = host == f"db.{ref}.supabase.co"
            pool = (
                host.endswith(".pooler.supabase.com")
                and "," not in host
                and params.get("user", "").endswith("." + ref)
            )
            if (direct or pool) and params.get("port", "5432") == "5432":
                return "supabase"
    raise HTTPException(503, "Unverified database destination")
