import hashlib
import json
import os
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.adapters import funds
from app.api import private
from app.db.store import local_demo
from app.main import app
from app.services import planning
from app.workers.funds import ingest

client = TestClient(app)
base = "/v1/planning"
mf = "/v1/mutual-funds"
profile = dict(
    monthly_income=80000,
    monthly_expenses=20000,
    emi=10000,
    savings=200000,
    emergency_fund=180000,
    financial_goal="Test private goal",
    goal_remaining=240000,
    timeline_months=24,
    monthly_investable=25000,
    risk_preference="balanced",
    stock_exposure=15,
    mutual_fund_exposure=20,
    sector_exposure=21,
    loss_budget_percent=1,
)


def calculate(**changes):
    return planning.assess(planning.Profile.model_validate(profile | changes))


def test_liability_reserve_and_stress():
    assert calculate(liabilities_due=115000)["remaining_liquid_savings"] == 5000
    result = calculate(liabilities_due=125000)
    assert result["remaining_liquid_savings"] == 0
    assert result["maximum_monthly_allocation"] == 5000
    assert result["emergency_coverage_months"] == 6
    assert [i["loss_inr"] for i in result["stress"]] == [
        250,
        500,
        750,
        1000,
        1500,
        2500,
    ]
    assert result["stress"][-1]["goal_extra_per_month"] == 104.17
    assert result["stress"][-1]["exceeds_budget"]
    assert calculate(liabilities_due=121000)["maximum_monthly_allocation"] == 9000
    assert not calculate(liabilities_due=131000)["ready"]


def test_readiness():
    d = calculate()
    assert d["ready"] and d["monthly_surplus"] == 50000 and d["debt_to_income"] == 0.125
    assert d["emergency_target"] == 180000 and d["emergency_gap"] == 0
    assert d["goal_monthly_contribution"] == 10000
    assert d["maximum_monthly_allocation"] == 10000 and d["sector_warning"]
    assert d["scenario"].declines[-1].loss_inr == 1000 and d["loss_budget_inr"] == 2000
    assert not calculate(sector_exposure=20)["sector_warning"]
    assert calculate(loss_budget_percent=0.1)["maximum_monthly_allocation"] == 2000
    assert calculate(stock_exposure=79)["maximum_monthly_allocation"] == 2000
    assert calculate(monthly_investable=3000)["goal_shortfall"] == 7000


@pytest.mark.parametrize("income", [30000, 29999, 0])
def test_pause(income):
    d = calculate(monthly_income=income)
    assert d["maximum_monthly_allocation"] == 0 and d["scenario"] is None
    assert d["guidance"] == "Do not allocate currently."
    if not income:
        assert d["debt_to_income"] is None


def test_debt_reserve_and_liquidity():
    d = calculate(emi=32000, emergency_fund=315000)
    assert d["debt_warning"] and "Debt first" in d["english"] and not d["ready"]
    d = calculate(emergency_fund=100000)
    assert d["emergency_gap"] == 80000 and "emergency" in d["english"]
    assert d["maximum_monthly_allocation"] == 0 and d["liquidity_warning"]
    assert not calculate(timeline_months=11)["ready"]


@pytest.mark.parametrize(
    "invalid",
    [
        {"monthly_income": -1},
        {"emi": False},
        {"timeline_months": 0},
        {"risk_preference": "other"},
        {"stock_exposure": 81},
        {"sector_exposure": 101},
        {"savings": float("inf")},
    ],
)
def test_invalid(invalid):
    with pytest.raises(ValidationError):
        calculate(**invalid)


@pytest.fixture
def authenticated(monkeypatch):
    monkeypatch.setattr(
        private, "identify", lambda req: setattr(req.state, "uid", "local-test")
    )
    monkeypatch.delenv("FUND_PROVIDER", raising=False)


def test_authentication():
    for url in (base + "/profile", base + "/compare/XYZ?exchange=NSE", mf, mf + "/ABC"):
        assert client.get(url).status_code == 401
    assert client.post(base + "/assessment", json=profile).status_code == 401
    assert (
        client.post(mf + "/compare", json={"scheme_ids": ["a", "b"]}).status_code == 401
    )


def test_private_session(authenticated, caplog):
    with caplog.at_level("INFO", logger="uvicorn.error"):
        response = client.post(base + "/assessment", json=profile)
        assert (
            response.json()["ready"] and response.headers["Cache-Control"] == "no-store"
        )
        assert client.get(base + "/profile").json()["profile"] is None
        bad = client.post(base + "/assessment", json=profile | dict(emi=-1))
        assert bad.status_code == 422
    assert "planning.assessment" in caplog.text
    # Compare complete numeric values. The derived reserve target is 180000.
    assert ":80000," not in response.text
    for value in ("Test private goal", "monthly_income"):
        assert value not in caplog.text + response.text + bad.text
    for record in caplog.records:
        if record.name == "uvicorn.error":
            assert 80000 not in json.loads(record.message).values()


def test_missing_and_demo(authenticated):
    for response in [
        client.get(mf),
        client.get(mf + "/abc"),
        client.post(mf + "/compare", json={"scheme_ids": ["a", "b"]}),
    ]:
        assert (
            response.json()["message"] == funds.UNAVAILABLE
            and response.json()["abstained"]
        )
    assert client.get(base + "/compare/DEMO?exchange=NSE").json()["abstained"]
    assert (
        client.post(mf + "/compare", json={"scheme_ids": ["a", "a"]}).status_code == 422
    )


def fixture_doc(key):
    # Synthetic validation fixtures only, never included in the application.
    return dict(
        scheme_id=key,
        scheme_name="Fixture",
        amc="Test only",
        plan="direct",
        option="growth",
        category="hybrid",
        riskometer="moderate",
        expense_ratio_percent=1,
        aum_inr=1000,
        exit_load="Fixture",
        minimum_sip_inr=None,
        minimum_lump_sum_inr=None,
        return_1y_percent=None,
        return_3y_percent=None,
        return_5y_percent=None,
        holdings={},
        sector_exposure={},
        source="Unit fixture",
        source_timestamp=datetime.now(UTC).isoformat(),
    )


def test_suitability_and_stale(authenticated):
    record = funds.Scheme.model_validate(fixture_doc("a"))
    with patch.object(funds, "provider") as provider:
        provider.return_value.fetch.return_value = [record]
        item = client.get(mf).json()["schemes"][0]
        assert item["suitability"]["conservative"] == planning.LESS
        assert item["suitability"]["balanced"] == planning.RESEARCH
        assert planning.fit(6)["balanced"] == planning.LESS
        assert planning.fit(None)["aggressive"] == planning.UNKNOWN
        record.source_timestamp -= timedelta(days=46)
        assert client.get(mf).json()["abstained"]


def test_verified_db(authenticated, monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Disposable PostgreSQL required")
    monkeypatch.setenv("DATABASE_URL", url)
    assert local_demo()
    with psycopg.connect(url) as db:
        if not db.execute(
            "select 1 from pg_roles where rolname='marketprism_api'"
        ).fetchone():
            db.execute("create role marketprism_api nologin")
        db.execute((Path(funds.__file__).parents[1] / "db" / "funds.sql").read_text())
        data = json.dumps([fixture_doc("a"), fixture_doc("b")]).encode()
        digest = hashlib.sha256(data).hexdigest()
        monkeypatch.delenv("FUND_IMPORT_AUTHORIZED", raising=False)
        with pytest.raises(ValueError):
            ingest(db, data, digest)
        monkeypatch.setenv("FUND_IMPORT_AUTHORIZED", "true")
        with pytest.raises(ValueError):
            ingest(db, data, "bad")
        assert ingest(db, data, digest) == 2
        assert ingest(db, data, digest) == 0
        assert db.execute(
            "select relrowsecurity from pg_class where oid='marketprism_funds.schemes'::regclass"
        ).fetchone() == (True,)
        assert not db.execute(
            "select has_table_privilege('marketprism_api','marketprism_funds.schemes','INSERT,UPDATE,DELETE,TRUNCATE')"
        ).fetchone()[0]

        @contextmanager
        def restricted():
            db.execute("set local role marketprism_api")
            try:
                yield db
            finally:
                db.execute("reset role")

        monkeypatch.setattr(funds, "connection", restricted)
        monkeypatch.setenv("FUND_PROVIDER", "verified-import")
        with patch("app.api.planning.audit") as audit:
            assert len(client.get(mf).json()["schemes"]) == 2
            assert client.get(mf + "/a").json()["schemes"][0]["scheme_id"] == "a"
            assert (
                len(
                    client.post(
                        mf + "/compare", json={"scheme_ids": ["a", "b"]}
                    ).json()["schemes"]
                )
                == 2
            )
            assert client.get(mf + "/missing").json()["abstained"]
            assert set(audit.call_args.args[0]) == {
                "request_id",
                "action",
                "data_status",
            }
        db.rollback()
