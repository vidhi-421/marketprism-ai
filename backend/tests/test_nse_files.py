import asyncio
import hashlib
import os
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from email.utils import format_datetime
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import httpx
import psycopg
import pytest

from app.adapters import nse_files as files
from app.db.store import local_demo, migrate
from app.workers import nse

DAY = date(2025, 1, 2)
MASTER = b"SYMBOL,NAME OF COMPANY, SERIES, ISIN NUMBER\nEXN,Fixture,EQ,INE002A01018\n"
EOD = b"TradDt,Sgmt,Src,FinInstrmTp,ISIN,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol\n2025-01-02,CM,NSE,STK,INE002A01018,EXN,EQ,101,105,99,102,99\n"


def zipped(payload=EOD, name=None):
    blob = BytesIO()
    with ZipFile(blob, "w") as archive:
        archive.writestr(name or "BhavCopy_NSE_CM_0_0_0_20250102_F_0000.csv", payload)
    return blob.getvalue()


def fetch(payload, status=200, headers=None, master=False, expected=None):
    def handle(request):
        assert request.url.host == "nsearchives.nseindia.com"
        assert request.method == "GET" and not request.url.query
        assert (
            "cookie" not in request.headers and "authorization" not in request.headers
        )
        return httpx.Response(status, stream=httpx.ByteStream(payload), headers=headers)

    return asyncio.run(
        files.download(
            "master" if master else "eod",
            None if master else DAY,
            expected,
            transport=httpx.MockTransport(handle),
        )
    )


def test_no_permit_no_database(monkeypatch):
    monkeypatch.delenv("NSE_ARCHIVE_AUTHORIZED", raising=False)
    monkeypatch.setattr(
        nse, "connection", lambda **kw: pytest.fail("unexpected DB access")
    )
    assert nse.run("eod", DAY)["reason"] == "authorization_required"
    monkeypatch.setenv("NSE_ARCHIVE_AUTHORIZED", "true")
    for args in [
        ("other", DAY),
        ("master", DAY),
        ("eod", date.max),
        ("eod", DAY, "bad"),
    ]:
        assert nse.run(*args)["abstained"]


@pytest.mark.parametrize("status", [301, 403, 404, 406, 429, 503])
def test_no_bypass(status):
    with pytest.raises(files.Abstain, match=f"http_{status}") as caught:
        fetch(
            b"", status, {"Location": "https://example.invalid", "Retry-After": "7200"}
        )
    assert caught.value.delay == 7200


def test_validation(monkeypatch):
    body = zipped()
    data, meta = fetch(body)
    assert meta["source_timestamp"] == DAY
    assert meta["sha256"] == hashlib.sha256(body).hexdigest()
    assert meta["received_timestamp"].tzinfo
    with pytest.raises(files.Abstain, match="checksum"):
        fetch(body, expected="0" * 64)
    with pytest.raises(files.Abstain, match="incomplete_universe"):
        files.parse("eod", DAY, data)
    for headers in [
        {"Content-Type": "text/html"},
        {"Content-Length": "99999999"},
        {"Content-Encoding": "gzip"},
    ]:
        with pytest.raises(files.Abstain):
            fetch(body, headers=headers)
    monkeypatch.setattr(files, "MIN_EQUITIES", 1)
    assert files.parse("eod", DAY, data)[0][-1]["close"] == 102
    for bad in [
        zipped(EOD.replace(b"2025-01-02", b"2025-01-03")),
        zipped(EOD.replace(b"NSE", b"BSE")),
        zipped(EOD.replace(b"105", b"100")),
        zipped(EOD[:-1]),
        zipped(name="../file.csv"),
        zipped(EOD + EOD.splitlines(keepends=True)[1]),
        zipped(b"html\n"),
    ]:
        with pytest.raises((files.Abstain, ValueError)):
            files.parse("eod", DAY, bad)


def test_master_timestamp():
    for age in (None, 10, -1):
        headers = (
            {}
            if age is None
            else {
                "Last-Modified": format_datetime(
                    datetime.now(UTC) - timedelta(days=age)
                )
            }
        )
        with pytest.raises(files.Abstain):
            fetch(MASTER, master=True, headers=headers)
    stamp = datetime.now(UTC).replace(microsecond=0)
    _, meta = fetch(
        MASTER, master=True, headers={"Last-Modified": format_datetime(stamp)}
    )
    assert meta["last_modified"] == stamp


def test_import_transaction(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Disposable PostgreSQL required")
    monkeypatch.setenv("DATABASE_URL", url)
    assert local_demo()
    monkeypatch.setenv("NSE_ARCHIVE_AUTHORIZED", "true")
    monkeypatch.setattr(files, "MIN_EQUITIES", 1)
    with psycopg.connect(url) as db:
        migrate(db)
        if not db.execute(
            "select 1 from pg_roles where rolname='marketprism_api'"
        ).fetchone():
            db.execute("create role marketprism_api nologin")
        for script in ["coverage.sql", "nse.sql"]:
            db.execute((Path(nse.__file__).parents[1] / "db" / script).read_text())

        @contextmanager
        def session(**kwargs):
            with db.transaction():
                yield db

        monkeypatch.setattr(nse, "connection", session)
        original = files.download
        requests = []
        published = format_datetime(datetime.now(UTC))

        def handler(req):
            requests.append(req.url.path)
            if len(requests) == 1:
                raise httpx.ReadTimeout("private diagnostic")
            if len(requests) == 2:
                return httpx.Response(429, headers={"Retry-After": "7200"})
            if req.url.path.endswith(".csv"):
                return httpx.Response(
                    200,
                    content=MASTER
                    if len(requests) < 6
                    else MASTER.replace(b"Fixture", b"Revision"),
                    headers={"Last-Modified": published},
                )
            return httpx.Response(200, content=zipped())

        monkeypatch.setattr(
            files,
            "download",
            lambda *args: original(*args, transport=httpx.MockTransport(handler)),
        )

        def unlock():
            db.execute(
                "update marketprism_coverage.nse_gate set next_request='-infinity'"
            )

        assert nse.run("master")["reason"] == "timeout"
        assert nse.run("master")["reason"] == "rate_limited"
        unlock()
        assert nse.run("master")["reason"] == "http_429"
        assert db.execute(
            "select next_request>clock_timestamp()+interval '119 minutes' from marketprism_coverage.nse_gate"
        ).fetchone() == (True,)
        unlock()
        assert nse.run("master")["accepted"] == 1
        unlock()
        saved = nse.run("eod", DAY)
        assert saved["data_status"] == "HISTORICAL" and not saved["duplicate"]
        assert nse.run("eod", DAY)["duplicate"]
        assert nse.run("eod", DAY, "0" * 64)["reason"] == "conflicting_checksum"
        assert len(requests) == 4
        unlock()
        assert nse.run("master")["duplicate"]
        unlock()
        assert nse.run("master")["reason"] == "conflicting_checksum"
        assert db.execute(
            "select name from marketprism_coverage.listings"
        ).fetchone() == ("Fixture",)
        assert db.execute(
            "select count(*) from marketprism_coverage.nse_receipts"
        ).fetchone() == (2,)
        assert db.execute(
            "select received from marketprism_coverage.daily"
        ).fetchone() == (saved["received_timestamp"],)
        assert db.execute(
            "select has_table_privilege('marketprism_api','marketprism_coverage.nse_receipts','SELECT')"
        ).fetchone() == (False,)
        db.rollback()
