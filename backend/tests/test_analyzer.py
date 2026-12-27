import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api import analyzer
from app.main import app

now = datetime.now(UTC)
day = now.astimezone(analyzer.IST).date()
key = "INE002A01018"
client = TestClient(app)


def raw():
    return dict(
        isin=key,
        exchange="NSE",
        source="Fixture",
        expiry=str(day + timedelta(days=10)),
        observed=now.isoformat(),
        received=now.isoformat(),
        contracts=[
            dict(strike=100, oi=10, side="CE", delta=0.4, iv=0.22),
            dict(strike=100, oi=15, side="PE", delta=-0.6),
        ],
    )


def summary(snapshot, at=now):
    return analyzer.chain_summary(json.dumps(snapshot).encode(), key, "NSE", at)


def test_chain():
    data = raw()
    result = summary(data)
    assert result["pcr"] == 1.5 and result["contracts"][1].iv is None
    data["contracts"][0]["oi"] = 0
    assert summary(data)["pcr"] is None
    assert summary(data, now + timedelta(minutes=16))["data_status"] == "STALE"


@pytest.mark.parametrize(
    "field,value",
    [("oi", -1), ("delta", 0.3), ("side", "CE"), ("strike", 101), ("gamma", -1)],
)
def test_invalid_contracts(field, value):
    data = raw()
    data["contracts"][1][field] = value
    with pytest.raises(ValueError):
        summary(data)


def test_hash_and_identity(monkeypatch, tmp_path):
    data = json.dumps(raw()).encode()
    f = tmp_path / "fixture.json"
    f.write_bytes(data)
    monkeypatch.setenv("OPTION_CHAIN_PATH", str(f))
    monkeypatch.setenv("OPTION_CHAIN_SHA256", sha256(data).hexdigest())
    monkeypatch.delenv("OPTION_CHAIN_AUTHORIZED", raising=False)
    req = SimpleNamespace(state=SimpleNamespace(uid=True))
    assert analyzer.options(req, key, "NSE")["abstained"]
    monkeypatch.setenv("OPTION_CHAIN_AUTHORIZED", "true")
    assert analyzer.options(req, key, "BSE")["abstained"]
    assert analyzer.options(req, key, "NSE")["pcr"] == 1.5
    f.write_bytes(data + b" ")
    assert analyzer.options(req, key, "NSE")["abstained"]
    with pytest.raises(ValueError):
        summary(raw(), now - timedelta(hours=1))


def bar(price, volume=100):
    return dict(open=price, high=price, low=price, close=price, volume=volume)


def test_breadth():
    records = [
        (str(i), str(i), bar(p, 200), bar(100))
        for i, p in enumerate([101, 105, 100, 98, 90, 200])
    ]
    records.append(("bad", "bad", None, bar(100)))
    result, moves = analyzer.movements(records, day, day - timedelta(days=1))
    assert len(moves) == 5 and result["excluded"] == 2
    assert [result[k] for k in ("advances", "declines", "unchanged")] == [2, 2, 1]
    assert (
        result["gainers"][0]["symbol"] == "1" and result["losers"][0]["symbol"] == "4"
    )
    assert all(r["volume_ratio"] == 2 for r in moves)


def test_private_endpoints(monkeypatch):
    monkeypatch.delenv("PRIVATE_USERS", raising=False)
    for route in ["pulse", "options"]:
        assert client.get(f"/v1/desk/{key}/{route}?exchange=NSE").status_code == 401


def test_disclosure_alignment():
    req = SimpleNamespace(state=SimpleNamespace(uid=True, id="test"))
    prior = day - timedelta(days=1)
    db = MagicMock()
    query = MagicMock()
    query.fetchall.side_effect = [
        [(key, "TEST", bar(101), bar(100)), ("peer", "SECOND", bar(103), bar(100))],
        [
            (
                "action",
                "ref",
                now,
                now,
                dict(headline="Fixture notice", effective=str(day)),
            ),
            (
                "fundamentals",
                "ref2",
                now - timedelta(days=1),
                now,
                dict(period_end=str(prior)),
            ),
        ],
    ]
    db.execute.side_effect = [
        None,
        [(day,), (prior,)],
        query,
        MagicMock(fetchall=lambda: [(key, "Tech"), ("peer", "Tech")]),
        query,
    ]
    with patch.object(analyzer.coverage, "connection") as conn:
        conn.return_value.__enter__.return_value = db
        data = analyzer.pulse(req, key, "NSE")
    assert data["sector"]["change"] == pytest.approx(0.02)
    assert len(data["calendar"]) == 2 and len(data["notices"]) == 1
    assert data["selected"]["change"] == pytest.approx(0.01)
