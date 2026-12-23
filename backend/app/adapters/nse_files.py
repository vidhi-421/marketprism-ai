"""Bounded official archive downloads for operators with separate automation rights."""

import asyncio
import csv
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from hashlib import sha256
from io import BytesIO, StringIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import httpx

from app.adapters import exchanges as ex

ROOT = "https://nsearchives.nseindia.com/content/"
MAX_BYTES = 8 * 1024 * 1024
MAX_CSV = 32 * 1024 * 1024
MIN_EQUITIES = 1000


class Abstain(Exception):
    """Only constant, safe diagnostic codes may be shown to the caller."""

    def __init__(self, reason, delay=0):
        super().__init__(reason)
        self.delay = delay


def url(kind, day):
    if kind == "master" and day is None:
        return ROOT + "equities/EQUITY_L.csv"
    if kind == "eod" and isinstance(day, date):
        return ROOT + f"cm/BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"
    raise Abstain("invalid_request")


def timestamp(value):
    try:
        stamp = parsedate_to_datetime(value)
        if stamp.tzinfo:
            return stamp.astimezone(UTC)
    except (ValueError, TypeError, OverflowError):
        pass
    raise Abstain("invalid_source_time")


def cooldown(value):
    if value:
        try:
            if value.isascii() and value.isdigit():
                return max(3600, int(value))
            return max(
                3600, int((timestamp(value) - datetime.now(UTC)).total_seconds()) + 1
            )
        except (Abstain, ValueError):
            pass
    return 3600


async def download(kind, day, expected, *, transport=None):
    source = url(kind, day)
    async with (
        asyncio.timeout(30),
        httpx.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            timeout=10,
            transport=transport,
            headers={
                "Accept-Encoding": "identity",
                "User-Agent": "MarketPrism/1.0 (authorized NSE file import)",
            },
        ) as client,
        client.stream("GET", source) as response,
    ):
        if response.status_code != 200:
            delay = (
                cooldown(response.headers.get("retry-after"))
                if response.status_code in (401, 403, 406, 429, 503)
                or "retry-after" in response.headers
                else 0
            )
            raise Abstain(f"http_{response.status_code}", delay)
        headers = response.headers
        size = headers.get("content-length")
        if (
            headers.get("content-encoding", "identity").lower() != "identity"
            or "content-range" in headers
            or "html" in headers.get("content-type", "").lower()
            or size
            and not 0 < int(size) <= MAX_BYTES
        ):
            raise Abstain("invalid_response")
        data = bytearray()
        async for chunk in response.aiter_bytes(chunk_size=65536):
            if len(data) + len(chunk) > MAX_BYTES:
                raise Abstain("file_too_large")
            data.extend(chunk)
        if not data or size and int(size) != len(data):
            raise Abstain("incomplete_download")
        received = datetime.now(UTC)
        digest = sha256(data).hexdigest()
        if expected and digest != expected:
            raise Abstain("checksum_mismatch")
        modified = (
            timestamp(headers["last-modified"]) if "last-modified" in headers else None
        )
        if modified and modified > received:
            raise Abstain("future_source_time")
        if kind == "master":
            if not modified or received - modified > timedelta(days=7):
                raise Abstain("missing_or_stale_master_time")
            day = modified.astimezone(ex.IST).date()
        elif modified and modified.astimezone(ex.IST).date() < day:
            raise Abstain("inconsistent_source_time")
        return bytes(data), dict(
            source=source,
            source_timestamp=day,
            last_modified=modified,
            received_timestamp=received,
            sha256=digest,
        )


def parse(kind, day, data):
    if kind == "eod":
        with ZipFile(BytesIO(data)) as z:
            (member,) = z.infolist()
            if (
                member.filename != url(kind, day).split("/")[-1].removesuffix(".zip")
                or member.compress_type not in (ZIP_DEFLATED, ZIP_STORED)
                or member.flag_bits & 1
                or not 0 < member.file_size <= MAX_CSV
            ):
                raise Abstain("invalid_archive")
            data = z.read(member)
    if b"\0" in data or not data.endswith((b"\n", b"\r")):
        raise Abstain("incomplete_csv")
    reader = csv.reader(StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    header = [name.strip().upper() for name in next(reader, [])]
    required = (
        {"SYMBOL", "SERIES", "NAME OF COMPANY", "ISIN NUMBER"}
        if kind == "master"
        else {
            "SRC",
            "SGMT",
            "FININSTRMTP",
            "SCTYSRS",
            "TRADDT",
            "ISIN",
            "TCKRSYMB",
            "OPNPRIC",
            "HGHPRIC",
            "LWPRIC",
            "CLSPRIC",
            "TTLTRADGVOL",
        }
    )
    if not required.issubset(header) or len(set(header)) != len(header):
        raise Abstain("invalid_columns")
    items = {}
    for fields in reader:
        if not fields:
            continue
        row = {k: v.strip() for k, v in zip(header, fields, strict=True)}
        if kind == "master":
            listing = ex.master(row, "NSE")
            if listing is None:
                continue
            isin = listing.isin
            item = listing
        else:
            if row["TRADDT"] != day.isoformat() or row["SGMT"] != "CM":
                raise Abstain("wrong_session_or_segment")
            bar = ex.eod(row, "NSE")
            if bar is None:
                continue
            isin = bar[0]
            item = bar
        if isin in items:
            raise Abstain("duplicate_isin")
        items[isin] = item
    if len(items) < MIN_EQUITIES:
        raise Abstain("incomplete_universe")
    return list(items.values())
