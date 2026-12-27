"""Convert a pinned private benchmark to the existing abstention-only dashboard format."""

import hashlib
import json
import math
from datetime import UTC, datetime
from pathlib import Path

from app.services.kaggle_research import DATASETS, approved
from app.services.quant import HORIZONS, VERSION, digest
from session_screen import PIN, calendar

SLUG = "timontunes/nse-india-adjusted-equity-panel"


def combine(items):
    n = sum(m["n"] for m in items)
    if n <= 0:
        raise ValueError("empty holdout")

    def mean(k):
        return sum(m["n"] * m[k] for m in items) / n

    return dict(
        n=n,
        **{
            k: mean(k)
            for k in (
                "accuracy",
                "balanced_accuracy",
                "precision",
                "recall",
                "f1",
                "mae",
                "brier",
                "ece",
                "mce",
                "coverage",
                "width",
            )
        },
        rmse=math.sqrt(sum(m["n"] * m["rmse"] ** 2 for m in items) / n),
        screen_abstention=1
        - sum(m["confidence_screen"]["accepted"] for m in items) / n,
    )


def checkpoint(raw, expected):
    if not approved() or hashlib.sha256(raw).hexdigest() != expected:
        raise PermissionError
    run = json.loads(raw)
    if (
        run["promoted"] != []
        or run["panel_v3"] != PIN
        or run["scope"] != "RESEARCH_ONLY"
    ):
        raise ValueError
    records = [
        m
        for s in run["series"].values()
        for m in s["models"].values()
        if "error" not in m
    ]
    if any(
        m["version"] != VERSION or m["abstained"] is not True or not m["reasons"]
        for m in records
    ):
        raise ValueError
    horizons = {}
    for h in HORIZONS:
        results = [m for m in records if m["horizon"] == h]
        item = horizons[str(h) + "D"] = {
            "abstained": True,
            "evidence": "INSUFFICIENT_EVIDENCE",
            "reasons": sorted({r for m in results for r in m["reasons"]})
            or ["no_eligible_segments"],
        }
        if results:
            holdout = {
                "validation_selected": combine(
                    [m["holdout"][m["selected"]] for m in results]
                )
            }
            for name in results[0]["holdout"]:
                holdout[name] = combine([m["holdout"][name] for m in results])
            item.update(
                holdout=holdout,
                holdout_asset_max_drawdown=min(m["asset_drawdown"] for m in results),
            )
    report = {
        "source": "Kaggle",
        "slug": SLUG,
        "version": 3,
        "license": DATASETS[SLUG],
        "sha256": PIN,
        "license_status": "RESEARCH_ONLY",
        "data_status": "RESEARCH_ONLY",
        "promoted": False,
        "training": "PRIVATE_BENCHMARK",
        "status": "INSUFFICIENT_EVIDENCE",
        "security": "Lagged raw closes · sample-weighted cohort",
        "model_version": VERSION,
        "abstention_rate": 1.0,
        "source_timestamp": str(calendar()[-1].date()),
        "received_timestamp": datetime.now(UTC).isoformat(),
        "rows": sum(sum(s["lengths"]) for s in run["series"].values()),
        "horizons": horizons,
        "metrics_digest": expected,
    }
    return {"status": "complete", "report": report, "report_digest": digest(report)}


if __name__ == "__main__":
    import sys

    src, pin, dest = sys.argv[1:]
    state = checkpoint(Path(src).read_bytes(), pin)
    with Path(dest).open("x", encoding="utf8") as f:
        json.dump(state, f, allow_nan=False)
