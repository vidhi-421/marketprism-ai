import json
import socket
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.adapters.provider import Replay, configured
from app.api.hooks import router
from app.main import app
from app.workers.schedule import collect

client = TestClient(app)


def test_closed(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "LIVE")
    for path in ["/ready", "/v1/securities", "/v1/monitor/automation"]:
        r = client.get(path)
        assert (
            r.status_code == 503
            and r.json()["data_status"] == "UNAVAILABLE"
            and r.json()["abstained"]
        )


def test_offline(monkeypatch):
    def deny(*args):
        pytest.fail("Network access")

    with TestClient(app) as offline:
        monkeypatch.setattr(socket.socket, "connect", deny)
        assert len(collect(configured())) == 16
        assert offline.get("/v1/monitor/automation").json()["status"] == "disabled"
        assert offline.get("/v1/monitor/database").json()["database"] == "in-memory"


def test_incomplete():
    class Missing(Replay):
        def history(self, *args):
            return []

    with pytest.raises(HTTPException):
        collect(Missing())


def test_workflows():
    files = list((Path(__file__).parents[1] / "n8n").glob("*.json"))
    assert len(files) == 6
    assert {f.stem for f in files} == {r.path.split("/")[-1] for r in router.routes}
    for f in files:
        data = json.loads(f.read_text())
        assert (
            data["active"] is False and data["settings"]["timezone"] == "Asia/Kolkata"
        )
        nodes = data["nodes"]
        assert len(nodes) == 3 and all("credentials" not in n for n in nodes)
        assert nodes[0]["type"].endswith(("scheduleTrigger", "executeWorkflowTrigger"))
        assert nodes[1]["type"].endswith("manualTrigger") and nodes[2]["type"].endswith(
            ".code"
        )
        for trigger in nodes[:2]:
            assert (
                data["connections"][trigger["name"]]["main"][0][0]["node"] == "Preview"
            )
        js = nodes[2]["parameters"]["jsCode"]
        assert f.stem in js and "sent:false" in js and "data_status:'DEMO'" in js
        assert all(
            x not in js for x in ("fetch(", "require(", "http:", "https:", "$env")
        )
