import gzip
import json
import os
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from app.adapters import exchanges, upstox
from app.db.store import local_demo
from app.main import app
from app.services import coverage
from app.workers.coverage import import_file

client = TestClient(app)
root = "/v1/securities"
isin = "INE002A01018"
day = date(2025, 1, 2)


def test_private():
    for path in [
        root + "?source=archive",
        root + "/" + isin + "/quote",
        root + "/" + isin + "/candles?source=upstox",
    ]:
        r = client.get(path)
        assert (
            r.status_code == 401
            and r.json()["data_status"] == "UNAVAILABLE"
            and r.json()["abstained"]
        )
    assert client.get(root + "?q=synthetic&sector=it").json()["total"] == 1
    assert client.get(root + "?industry=unknown").json()["total"] == 0


def test_archive(monkeypatch, tmp_path):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Disposable PostgreSQL required")
    monkeypatch.setenv("DATABASE_URL", url)
    if not local_demo():
        pytest.fail("Use a local disposable cluster")
    with psycopg.connect(url) as db:
        if not db.execute(
            "select 1 from pg_roles where rolname='marketprism_api'"
        ).fetchone():
            db.execute("create role marketprism_api nologin")
        db.execute(
            (Path(coverage.__file__).parents[1] / "db" / "coverage.sql").read_text()
        )
        file = tmp_path / "master.csv"
        for ex, table in [
            (
                "BSE",
                f"Security Code,Issuer Name,Security Id,Status,ISIN No\n500325,Example Ltd,EXB,Active,{isin}",
            ),
            (
                "NSE",
                f"SYMBOL,NAME OF COMPANY, SERIES, ISIN NUMBER\nEXN,Example Limited,EQ,{isin}",
            ),
        ]:
            file.write_text(table)
            assert import_file(db, "master", ex, file, day) == 1
            instrument = tmp_path / "instruments.gz"
            instrument.write_bytes(
                gzip.compress(
                    json.dumps(
                        [
                            dict(
                                name="Alternative",
                                segment=ex + "_EQ",
                                isin=isin,
                                instrument_type="EQ",
                                exchange_token="500325",
                                trading_symbol="ALT",
                                instrument_key=ex + "_EQ|" + isin,
                            )
                        ]
                    ).encode()
                )
            )
            assert import_file(db, "instruments", ex, instrument, day) == 1
            history = tmp_path / "eod.zip"
            with ZipFile(history, "w") as z:
                z.writestr(
                    "report.csv",
                    f"TradDt,Sgmt,Src,FinInstrmTp,ISIN,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol\n{day},CM,{ex},STK,{isin},EX{ex[0]},EQ,101,105,99,{102 if ex == 'NSE' else 103},99",
                )
            assert (
                import_file(db, "eod", ex, history)
                == import_file(db, "eod", ex, history)
                == 1
            )
        assert (
            db.execute("select count(*) from marketprism_coverage.daily").fetchone()[0]
            == 2
        )

        file.write_text(
            f"TradDt,Sgmt,Src,FinInstrmTp,ISIN,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol\n{day},CM,NSE,STK,{isin},EXN,EQ,101,105,99,104,99"
        )
        with pytest.raises(ValueError, match="Conflicting EOD"), db.transaction():
            import_file(db, "eod", "NSE", file)
        assert db.execute(
            "select has_table_privilege('marketprism_api','marketprism_coverage.daily','INSERT,UPDATE,DELETE,TRUNCATE')"
        ).fetchone() == (False,)

        @contextmanager
        def restricted():
            db.execute("set local role marketprism_api")
            try:
                yield db
            finally:
                db.execute("reset role")

        monkeypatch.setattr(coverage, "connection", restricted)
        from app.api import private

        monkeypatch.setattr(
            private, "identify", lambda req: setattr(req.state, "uid", "local-test")
        )

        def search(**kwargs):
            return client.get(root, params=dict(source="archive", **kwargs)).json()

        (item,) = search()["securities"]
        assert item["sector"] is None and item["industry"] is None
        assert item["listings"] == {"NSE": "EXN", "BSE": "EXB"}
        assert item["venues"]["BSE"]["instrument_key"] == "BSE_EQ|" + isin
        for term in ["example ltd", "exn", "500325", isin.lower()]:
            assert search(q=term)["total"] == 1
        file.write_text(
            f"ISIN,sector,industry,market_cap,indices,liquidity,source\n{isin},Energy,Refining,Large,Nifty 50|Test,High,Fixture"
        )
        import_file(db, "tags", None, file, day)
        assert (
            search(
                sector="energy",
                industry="refining",
                market_cap="large",
                index="nifty 50",
                liquidity="high",
                exchange="NSE",
            )["total"]
            == 1
        )
        assert search(index="missing")["total"] == 0
        for ex, expected in [("NSE", 102), ("BSE", 103)]:
            r = client.get(
                root + "/" + isin + "/candles",
                params=dict(exchange=ex, source="archive"),
            ).json()
            assert (
                r["data_status"] == "HISTORICAL"
                and r["candles"][0]["close"] == expected
            )
            assert r["source_timestamp"] == str(day) and r["received_timestamp"]
        assert client.get(
            root + "/" + isin + "/candles?source=archive&start=2025-02-01"
        ).json()["abstained"]
        monkeypatch.delenv("UPSTOX_ANALYTICS_TOKEN", raising=False)
        assert client.get(root + "/" + isin + "/quote").json()["abstained"]
        check_analysis_archive(db, file)
        db.rollback()


def check_analysis_archive(db, file):
    # Test-only observations imported through both UDiFF parsers, queried under the API role.
    key = "INE009A01021"
    path = f"{root}/{key}/analysis"
    sessions = [exchanges.today() - timedelta(days=i) for i in range(150, 0, -1)]
    sessions = [d for d in sessions if d.weekday() < 5][-100:]
    for venue, step, expected, master in [
        (
            "NSE",
            1,
            "up",
            f"SYMBOL,NAME OF COMPANY,SERIES,ISIN NUMBER\nXX,Fixture,EQ,{key}",
        ),
        (
            "BSE",
            -1,
            "down",
            f"Security Code,Issuer Name,Security Id,ISIN No\n500001,Fixture,YY,{key}",
        ),
    ]:
        file.write_text(master)
        import_file(db, "master", venue, file, sessions[-1])
        lines = [
            "TradDt,Sgmt,Src,FinInstrmTp,ISIN,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol"
        ]
        for i, d in enumerate(sessions):
            p = 200 + step * i
            symbol = "XX" if venue == "NSE" else "YY"
            lines.append(
                f"{d},CM,{venue},STK,{key},{symbol},EQ,{p},{p + 1},{p - 1},{p},100"
            )
        file.write_text("\n".join(lines))
        import_file(db, "eod", venue, file)
        r = client.get(path, params={"exchange": venue}).json()
        assert r["source"] == venue + " UDiFF EOD" and r["exchange"] == venue
        assert r["source_timestamp"] == str(sessions[-1]) and r["received_timestamp"]
        assert r["data_status"] == "HISTORICAL" and not r["abstained"]
        assert r["sample_size"] == 100 and r["trend"] == expected
        assert set(r["forecasts"]) == {"1D", "5D", "20D"}
        assert all(f["direction"] == expected for f in r["forecasts"].values())
    db.execute(
        "update marketprism_coverage.daily set prices='{}' where isin=%s and exchange='NSE'",
        (key,),
    )
    invalid = client.get(path + "?exchange=NSE")
    assert invalid.status_code == 503 and invalid.json()["abstained"]


@pytest.mark.parametrize("ex", ["NSE", "BSE"])
def test_read_only(ex):
    key = ex + "_EQ|" + isin
    now = datetime.now(UTC)
    record = dict(
        instrument_token=key,
        last_price=103,
        timestamp=now.isoformat(),
        last_trade_time=int(now.timestamp() * 1000),
    )

    def handler(request):
        assert request.method == "GET" and request.url.host == "api.upstox.com"
        if request.url.path == "/v2/market-quote/quotes":
            assert request.url.params["instrument_key"] == key
            data = {"security": record}
        else:
            assert request.url.path == f"/v3/historical-candle/{key}/days/1/{day}/{day}"
            data = {"candles": [[f"{day}T00:00:00+05:30", 100, 105, 99, 101, 20, 0]]}
        return httpx.Response(200, json={"status": "success", "data": data})

    original = httpx.Client
    with (
        patch.object(upstox, "getenv", return_value="test-only"),
        patch.object(
            httpx,
            "Client",
            side_effect=lambda **kw: original(
                transport=httpx.MockTransport(handler), **kw
            ),
        ),
    ):
        assert upstox.read(ex, isin, key)["data_status"] == "DELAYED"
        assert upstox.read(ex, isin, key, day, day)["candles"][0]["close"] == 101
        record["last_trade_time"] = int((now - timedelta(hours=1)).timestamp() * 1000)
        with pytest.raises(ValueError):
            upstox.read(ex, isin, key)
        with pytest.raises(ValueError):
            upstox.read(ex, isin, "NFO|invalid")


def test_reject_bad_data():
    with pytest.raises(ValueError):
        exchanges.identity("INE002A01019")
    with pytest.raises(ValueError):
        exchanges.Prices(open=90, low=99, high=101, close=100, volume=0)
    with pytest.raises(ValueError):
        exchanges.eod({"SRC": "BSE"}, "NSE")


def test_bse_and_empty_series():
    item = exchanges.master(
        {
            "SECURITY CODE": "500325",
            "SECURITY ID": "EXB",
            "ISIN NO": isin,
            "SECURITY NAME": "Example",
            "INDUSTRY": "Reported industry",
        },
        "BSE",
    )
    assert item.industry == "Reported industry" and item.sector is None
    assert (
        exchanges.eod({"SRC": "NSE", "SGMT": "CM", "FININSTRMTP": "STK"}, "NSE") is None
    )
