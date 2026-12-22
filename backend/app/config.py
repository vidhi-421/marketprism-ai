from datetime import datetime
from os import getenv

EVENT = datetime.fromisoformat("2026-03-31T10:00:00Z")
RECEIVED = EVENT.replace(second=1)
MAX_AGE = int(getenv("MAX_AGE_SECONDS", "60"))
VERSION = "demo-persistence-v1"
