"""Parse operator-supplied, authorized equity master and UDiFF files."""

import csv
import io
import re
from contextlib import contextmanager
from datetime import date, datetime
from zipfile import ZipFile, is_zipfile
from zoneinfo import ZoneInfo

from pydantic import BaseModel, NonNegativeInt, PositiveFloat, model_validator

from app.models.bar import Exchange
from app.services.quality import valid_isin

IST = ZoneInfo("Asia/Kolkata")


def today():
    return datetime.now(IST).date()


def identity(text):
    isin = text.strip().upper()
    if not isin.startswith("IN") or not valid_isin(isin):
        raise ValueError("Invalid Indian ISIN")
    return isin


def clean(value):
    value = (value or "").strip()
    return None if value.upper() in {"", "-", "NA", "N/A", "NULL", "NAN"} else value


def field(row, *names):
    for key in names:
        value = clean(row.get(key))
        if value:
            return value
    raise ValueError("Missing " + names[0])


@contextmanager
def rows(path):
    with path.open("rb") as f:
        if is_zipfile(f):
            with ZipFile(f) as z:
                files = [i for i in z.infolist() if i.filename.lower().endswith(".csv")]
                if len(files) != 1 or files[0].file_size > 128 * 1024**2:
                    raise ValueError("Expected one bounded CSV")
                with z.open(files[0]) as stream:
                    yield records(stream)
        else:
            f.seek(0)
            yield records(f)


def records(stream):
    reader = csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig", newline=""))
    for line in reader:
        yield {k.strip().upper(): v.strip() for k, v in line.items() if k and v}


class Listing(BaseModel):
    isin: str
    exchange: Exchange
    symbol: str
    code: str | None = None
    name: str
    instrument_key: str | None = None
    industry: str | None = None
    sector: str | None = None

    @model_validator(mode="after")
    def check(self):
        identity(self.isin)
        if not self.symbol.strip() or not self.name.strip():
            raise ValueError("Missing listing metadata")
        if self.exchange == "BSE" and not re.fullmatch(r"[0-9]{6}", self.code or ""):
            raise ValueError("Missing BSE security code")
        if (
            self.instrument_key
            and self.instrument_key != f"{self.exchange}_EQ|{self.isin}"
        ):
            raise ValueError("Instrument identity mismatch")
        return self


class Prices(BaseModel, allow_inf_nan=False):
    open: PositiveFloat
    high: PositiveFloat
    low: PositiveFloat
    close: PositiveFloat
    volume: NonNegativeInt

    @model_validator(mode="after")
    def check(self):
        if (
            not self.low <= self.open <= self.high
            or not self.low <= self.close <= self.high
        ):
            raise ValueError("Invalid OHLC")
        return self


def master(row, venue):
    if venue == "NSE":
        if field(row, "SERIES") != "EQ":
            return None
        return Listing(
            isin=identity(field(row, "ISIN NUMBER", "ISIN")),
            exchange=venue,
            symbol=field(row, "SYMBOL").upper(),
            name=field(row, "NAME OF COMPANY"),
        )
    if row.get("STATUS", "Active").upper() != "ACTIVE":
        return None
    return Listing(
        isin=identity(field(row, "ISIN NO", "ISIN NO.", "ISIN")),
        exchange=venue,
        symbol=field(row, "SECURITY ID", "SCRIP ID").upper(),
        code=field(row, "SECURITY CODE", "SCRIP CODE"),
        name=field(row, "ISSUER NAME", "SECURITY NAME", "SCRIP NAME"),
        industry=clean(row.get("INDUSTRY")),
        sector=clean(row.get("SECTOR")),
    )


def eod(row, venue):
    if field(row, "SRC") != venue:
        raise ValueError("Exchange mismatch")
    if field(row, "SGMT") != "CM" or field(row, "FININSTRMTP") != "STK":
        return None
    if venue == "NSE" and row.get("SCTYSRS") != "EQ":
        return None
    day = date.fromisoformat(field(row, "TRADDT"))
    if day > today():
        raise ValueError("Future session")
    prices = Prices(
        open=field(row, "OPNPRIC"),
        high=field(row, "HGHPRIC"),
        low=field(row, "LWPRIC"),
        close=field(row, "CLSPRIC"),
        volume=field(row, "TTLTRADGVOL"),
    )
    return (
        identity(field(row, "ISIN")),
        venue,
        day,
        field(row, "TCKRSYMB"),
        prices.model_dump(),
    )


def tags(row):
    return (
        identity(field(row, "ISIN")),
        *(clean(row.get(k)) for k in ["SECTOR", "INDUSTRY", "MARKET_CAP"]),
        [s.strip() for s in row["INDICES"].split("|") if clean(s)]
        if clean(row.get("INDICES"))
        else None,
        clean(row.get("LIQUIDITY")),
        field(row, "SOURCE"),
    )
