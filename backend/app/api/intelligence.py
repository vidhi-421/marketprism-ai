"""Private reads only. Neither route loads ML artifacts or triggers training."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.adapters.exchanges import identity, today
from app.adapters.funds import SchemeID, read
from app.db.store import connection
from app.models.bar import Exchange
from app.services.coverage import require
from app.services.nav import metrics
from app.services.quant import VERSION
from app.services.releases import research_view, tracking

router = APIRouter(prefix="/v1")


def unavailable(request, reason):
    request.state.chat_status = "UNAVAILABLE"
    return dict(
        abstained=True,
        data_status="UNAVAILABLE",
        evidence="INSUFFICIENT_EVIDENCE",
        reason=reason,
    )


@router.get("/securities/{isin}/models")
def models(request: Request, isin: str, exchange: Exchange):
    require(request)
    try:
        series = exchange + ":" + identity(isin)
        with connection() as db:
            approved = {}
            installed = db.execute(
                "select to_regclass('marketprism_quant.releases')"
            ).fetchone()
            if installed and installed[0]:
                approved = dict(
                    db.execute(
                        "select distinct on(horizon) horizon,origin from marketprism_quant.releases where series=%s and version=%s order by horizon,id desc",
                        (series, VERSION),
                    ).fetchall()
                )
            ledger = tracking(db, series)
            records = db.execute(
                """select origin,horizon,dataset,report from marketprism_quant.registry
            where series=%s and version=%s and origin=(select max(day) from marketprism_coverage.daily where isin=%s and exchange=%s)
            order by horizon""",
                (series, VERSION, identity(isin), exchange),
            ).fetchall()
    except (HTTPException, ValueError):
        return unavailable(request, "Model archive unavailable")
    if not records or not 0 <= (today() - records[0][0]).days <= 3:
        return dict(
            unavailable(request, "Missing or expired model run"),
            ledger=ledger,
            version=VERSION,
        )
    records = [
        (day, h, key, research_view(r, approved.get(h) == day))
        for day, h, key, r in records
    ]
    request.state.chat_status = "HISTORICAL"
    return dict(
        data_status="HISTORICAL",
        source=records[0][3]["source"],
        source_timestamp=records[0][0],
        exchange=exchange,
        version=VERSION,
        ledger=ledger,
        dataset=records[0][2],
        abstained=all(r["abstained"] for _, _, _, r in records),
        models={f"{h}D": r for _, h, _, r in records},
    )


class Simulation(BaseModel, extra="forbid", allow_inf_nan=False):
    monthly: float = Field(gt=0, le=1e10, strict=True)
    goal: float | None = Field(default=None, gt=0, le=1e12, strict=True)
    lump_sum: float | None = Field(default=None, gt=0, le=1e12, strict=True)


@router.post("/mutual-funds/{scheme_id}/history")
def history(request: Request, scheme_id: SchemeID, scenario: Simulation):
    require(request)
    try:
        scheme: dict = read([scheme_id])
        if scheme["abstained"] or scheme["schemes"][0]["option"] != "growth":
            return unavailable(request, "Verified growth plan required")
        with connection() as db:
            rows = db.execute(
                "select day,payload from marketprism_quant.observations where series=%s order by day",
                ("NAV:" + scheme_id,),
            ).fetchall()
        if not rows or not 0 <= (today() - rows[-1][0]).days <= 7:
            return unavailable(request, "Missing or stale NAV")
        result = metrics(
            rows, scenario.monthly, scenario.goal, lump_sum=scenario.lump_sum
        )
    except (ValueError, ArithmeticError, HTTPException):
        return unavailable(request, "Insufficient verified NAV history")
    request.state.chat_status = "HISTORICAL"
    return dict(abstained=False, **result)


@router.get("/research/kaggle")
def kaggle_status(request: Request):
    """Read only the backend operator's verified checkpoint. No cloud calls."""
    import hashlib
    import json
    import os
    from datetime import date
    from pathlib import Path

    from app.services.kaggle_research import DATASETS, approved

    require(request)
    pending = dict(
        data_status="REAL_DATA_PENDING",
        training="REAL_TRAINING_BLOCKED" if not approved() else "PENDING",
        abstained=True,
        promoted=False,
    )
    path = Path(os.getenv("KAGGLE_RESEARCH_STATE", ""))
    request.state.chat_status = pending["data_status"]
    try:
        if not path.is_file() or path.stat().st_size > 6000000:
            return pending
        state = json.loads(path.read_text(encoding="utf8"))
        report = state["report"]
        checksum = hashlib.sha256(
            json.dumps(report, sort_keys=True, allow_nan=False).encode()
        ).hexdigest()
        if (
            state["status"] != "complete"
            or checksum != state["report_digest"]
            or report["promoted"] is not False
            or report["license_status"] != "RESEARCH_ONLY"
            or report["slug"] not in DATASETS
            or report["license"] != DATASETS[report["slug"]]
            or report["data_status"] != "RESEARCH_ONLY"
            or report["source"] != "Kaggle"
        ):
            return pending
        if (
            report["status"] in ("PARTIAL", "BLOCKED")
            and report["training"] == "REAL_TRAINING_BLOCKED"
        ):
            request.state.chat_status = "RESEARCH_ONLY"
            return dict(
                data_status="RESEARCH_ONLY",
                abstained=True,
                promoted=False,
                reason="validation_incomplete",
                **{
                    k: report[k]
                    for k in (
                        "source",
                        "slug",
                        "version",
                        "license_status",
                        "status",
                        "training",
                        "received_timestamp",
                    )
                },
            )
        if report["training"] != "PRIVATE_BENCHMARK" or report["status"] not in (
            "PASS",
            "INSUFFICIENT_EVIDENCE",
        ):
            return pending
        day = date.fromisoformat(report["source_timestamp"])
        if day > today():
            return pending
        if (
            set(report["horizons"]) != {"1D", "5D", "20D", "60D"}
            or report["model_version"] != VERSION
        ):
            return pending
        horizons = {}
        for label, item in report["horizons"].items():
            if not item["abstained"] and (
                item["reasons"]
                or item["evidence"] != "HISTORICAL_ONLY"
                or report["status"] != "PASS"
            ):
                return pending
            horizons[label] = {
                k: item[k]
                for k in (
                    "selected",
                    "evidence",
                    "abstained",
                    "reasons",
                    "holdout",
                    "holdout_asset_max_drawdown",
                    "risk_coverage",
                    "intervals",
                    "missing_fit",
                    "missing_evidence",
                )
                if k in item
            }
            if not item["abstained"]:
                horizons[label].update(
                    confidence=item["confidence"], interval90=item["interval90"]
                )
        result = {
            k: report[k]
            for k in (
                "training",
                "status",
                "source",
                "source_timestamp",
                "slug",
                "version",
                "sha256",
                "license",
                "license_status",
                "security",
                "received_timestamp",
                "rows",
                "abstention_rate",
            )
        }
        result.update(
            data_status="RESEARCH_ONLY",
            freshness_days=(today() - day).days,
            model_version=report["model_version"],
            abstained=True,
            promoted=False,
            horizons=horizons,
        )
        request.state.chat_status = "RESEARCH_ONLY"
        return result
    except (OSError, TypeError, ValueError, KeyError, AttributeError):
        return pending
