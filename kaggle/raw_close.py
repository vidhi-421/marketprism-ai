"""Private retrospective benchmark only. No registry or serving path."""

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from app.services.kaggle_research import approved, diagnostics
from app.services.quant import HORIZONS, experiment, readiness
from app.services.research_models import arima_forecast, garch11_volatility
from session_screen import PIN, calendar, pinned_files

# Fixed before outcomes, not selected from the surviving/no-action list.
COHORT = ("TCS", "INFY", "HDFCBANK", "ICICIBANK", "SBIN")
NAMES = [
    "return_1",
    "return_5",
    "momentum20",
    "volatility20",
    "mean_log_return20",
    "maximum_drawdown50",
]


def design(close):
    """At origin i use observations i-50 through i-1. Target remains i to i+h."""
    prices = np.asarray(close, dtype=float)
    if not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError("invalid price")
    w = np.lib.stride_tricks.sliding_window_view(prices, 50)[:-1]
    r = np.diff(np.log(w[:, -21:]), axis=1)
    x = np.column_stack(
        [
            *(w[:, -1] / w[:, -1 - n] - 1 for n in (1, 5, 20)),
            r.std(axis=1, ddof=1),
            r.mean(axis=1),
            (w / np.maximum.accumulate(w, axis=1) - 1).min(axis=1),
        ]
    )
    return x, prices[50:].copy()


def regime_design(close):
    x, prices = design(close)
    w = np.lib.stride_tricks.sliding_window_view(np.asarray(close, float), 50)[:-1]
    r = np.diff(np.log(w), axis=1)
    recent = r[:, -20:]
    sigma = r.std(axis=1, ddof=1).clip(1e-8)
    short = recent[:, -5:].std(axis=1, ddof=1)
    downside = np.sqrt(np.mean(np.minimum(recent, 0) ** 2, axis=1))
    momentum = recent.sum(axis=1) / (sigma * np.sqrt(20))
    trend = recent.sum(axis=1) / np.maximum(np.abs(recent).sum(axis=1), 1e-8)
    names = NAMES + [
        "vol_ratio",
        "downside_ratio",
        "normalized_momentum",
        "trend_efficiency",
        "reversal_regime",
    ]
    return (
        names,
        np.column_stack(
            [
                x,
                short / sigma,
                downside / sigma,
                momentum,
                trend,
                x[:, 0] / sigma * (1 - np.abs(trend)),
            ]
        ),
        prices,
    )


def runs(group, days):
    if group.DATE.duplicated().any() or group.SEGMENT.isna().any():
        raise ValueError("ambiguous identity")
    frame = group.set_index("DATE").reindex(days)
    p = frame.CLOSE_RAW
    valid = np.isfinite(p) & (p > 0)
    cut = (
        ~valid
        | frame.SEGMENT.ne(frame.SEGMENT.shift())
        | (p.div(p.shift()).sub(1).abs() > 0.30)
    )
    return [v for _, v in frame[valid].groupby(cut.cumsum()[valid])]


def references(prices, start, end, h):
    # Sparse refits, one every max(20,h) sessions. No direction from volatility.
    errors = []
    vol_errors = []
    for i in range(start, end + 1, max(20, h)):
        r = np.diff(np.log(prices[i - 120 : i]))
        a = arima_forecast(r, q=0, steps=h + 1)
        g = garch11_volatility(r * 100, steps=h + 1)
        if not a["abstained"]:
            errors.append(
                np.expm1(sum(a["forecasts"][1:])) - (prices[i + h] / prices[i] - 1)
            )
        if not g["abstained"]:
            vol_errors.append(
                np.linalg.norm(g["forecast_daily_vol"][1:]) / 100
                - np.linalg.norm(np.diff(np.log(prices[i : i + h + 1])))
            )
    return {
        k: {"n": len(v), "mae": float(np.mean(np.abs(v))) if v else None}
        for k, v in (
            ("arima_return", errors),
            ("garch_realized_volatility", vol_errors),
        )
    }


def train(segment, h, folder, key, *, challenger=False):
    if challenger:
        names, x, p = regime_design(segment.CLOSE_RAW)
    else:
        names = NAMES
        x, p = design(segment.CLOSE_RAW)
    stats, artifact = experiment(
        x,
        p,
        names,
        h,
        research_balance=challenger,
        diagnostics=lambda *a: diagnostics(
            *a, width=0.2, raw_x=x, names=names, shrink=challenger
        ),
    )
    if challenger:
        stats["version"] = artifact["version"] = "lagged-regime-research-v1"
    a, b = stats["split_bounds"]["test"]
    path = p[a : b + h + 1]
    stats["asset_drawdown"] = float((path / np.maximum.accumulate(path) - 1).min())
    stats["dates"] = {
        k: [str(segment.index[50 + i].date()) for i in v]
        for k, v in stats["split_bounds"].items()
    }
    stats["reasons"].append("unverified_historical_vintage")
    stats.update(abstained=True, evidence="RESEARCH_ONLY")
    for name in (
        "probability_up",
        "expected_return",
        "interval90",
        "confidence",
        "downside",
        "uncertainty",
    ):
        stats.pop(name, None)
    try:
        stats["references"] = references(p, a, b, h)
    except (ArithmeticError, ValueError):
        stats["references"] = "unavailable"
    artifact.update(
        scope="offline_only", pin=PIN, horizon=h, dates=stats["dates"], lag=1
    )
    target = folder / (key + ".joblib")
    joblib.dump(artifact, target, compress=3)
    stats["artifact_sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
    return stats


TRANSFER = (
    "HINDUNILVR",
    "MARUTI",
    "SUNPHARMA",
    "AXISBANK",
    "KOTAKBANK",
    "TITAN",
    "ASIANPAINT",
    "NESTLEIND",
)


def main(root, folder, *, transfer=False):
    if not approved():
        raise PermissionError("REAL_TRAINING_BLOCKED")
    files = pinned_files(root)
    days = calendar()
    if len(days) != 815 or days[-1].date() > datetime.now(UTC).date():
        raise ValueError("calendar")
    frame = pd.concat(
        [
            pd.read_parquet(
                files[f"prices_{y}.parquet"],
                columns=["DATE", "SYMBOL", "SEGMENT", "CLOSE_RAW"],
            )
            for y in range(2023, 2027)
        ]
    )
    frame.DATE = pd.to_datetime(frame.DATE).dt.normalize()
    frame = frame[frame.DATE.isin(days)]
    actions = pd.read_csv(files["corporate_actions.csv"], usecols=["SYMBOL", "EX_DATE"])
    actions.EX_DATE = pd.to_datetime(actions.EX_DATE)
    result = {
        "started": datetime.now(UTC).isoformat(),
        "panel_v3": PIN,
        "scope": "RESEARCH_ONLY",
        "promoted": [],
        "series": {},
    }
    for symbol in TRANSFER if transfer else COHORT:
        g = frame[frame.SYMBOL == symbol]
        parts = runs(g, days)
        result["series"][symbol] = record = {
            "excluded_or_missing": len(days) - sum(map(len, parts)),
            "lengths": list(map(len, parts)),
            "models": {},
        }
        for ix, part in enumerate(parts):
            for h in HORIZONS:
                key = f"{symbol}-{ix}-{h}D"
                if readiness(len(part) - 1)[f"{h}D"]["missing_fit"]:
                    record["models"][key] = {"error": "insufficient_history"}
                    continue
                try:
                    stats = train(part, h, folder, key, challenger=transfer)
                    if transfer:
                        control = train(part, h, folder, key + "-control")
                        if stats["dates"] != control["dates"]:
                            raise ValueError("Unpaired splits")
                        stats["control"] = control
                        stats["ties"] = int((part.CLOSE_RAW.diff(h) == 0).sum())
                    stats["events"] = int(
                        (
                            (actions.SYMBOL == symbol)
                            & actions.EX_DATE.isin(part.index)
                        ).sum()
                    )
                    record["models"][key] = stats
                except ValueError as e:
                    record["models"][key] = {"error": str(e)[:120]}
    (folder / "metrics.json").write_text(
        json.dumps(result, allow_nan=False, default=str)
    )


if __name__ == "__main__":
    main(
        Path("/kaggle/input"),
        Path("/kaggle/working"),
        transfer=os.getenv("TRANSFER_STUDY") == "true",
    )
