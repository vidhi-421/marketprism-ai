"""Private offline evaluation. Never writes to the production forecast registry."""

import json
import os
import re
from datetime import date
from types import SimpleNamespace

import numpy as np
import pandas as pd

from app.services import conformal as cf
from app.services.ensemble import soft_vote_ensemble, validation_vote
from app.services.history_pipeline import validate_calendar
from app.services.quality import valid_isin
from app.services.quant import (
    BASE,
    HORIZONS,
    VERSION,
    experiment,
    matrix,
    readiness,
    scores,
)

DATASETS = {
    "timontunes/nse-india-adjusted-equity-panel": "CC BY-NC 4.0",
    "sudalairajkumar/nifty-indices-dataset": "CC BY-SA 4.0",
}
FLAGS = ("ALLOW_REAL_MARKET_TRAINING", "REAL_DATASET_LICENSE_APPROVED")


def approved():
    return all(os.getenv(k) == "true" for k in FLAGS)


def session(value) -> date:
    if isinstance(value, str) and not re.fullmatch(
        r"(?:[0-9]{2}-[0-9]{2}-[0-9]{4}|[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[T ].+)?)", value
    ):
        raise ValueError("Ambiguous date")
    if isinstance(value, (int, float)):
        raise ValueError("Ambiguous numeric date")
    t = (
        pd.to_datetime(value, format="%d-%m-%Y")
        if re.fullmatch(r"[0-9]{2}-[0-9]{2}-[0-9]{4}", str(value))
        else pd.Timestamp(value)
    )
    if pd.isna(t):
        raise ValueError("Missing date")
    return date.fromisoformat(
        (t.tz_convert("Asia/Kolkata") if t.tzinfo else t).date().isoformat()
    )


def published_late(value, day, cutoff):
    """Use IST for naive timestamps. Date-only evidence has session precision."""
    published = session(value)
    if published != day or cutoff is None:
        return published > day
    if ":" not in str(cutoff):
        return False
    if ":" not in str(value):
        # Same-day disclosure at unknown time cannot precede an intraday cutoff.
        return True

    def ist(t):
        stamp = pd.Timestamp(t)
        return (
            stamp.tz_convert("Asia/Kolkata")
            if stamp.tzinfo
            else stamp.tz_localize("Asia/Kolkata")
        )

    return ist(value) > ist(cutoff)


def normalize(frame, slug, calendar, as_of, *, index=None) -> tuple[dict, dict]:
    if (
        slug not in DATASETS
        or not calendar
        or as_of > date.today()
        or max(calendar) > as_of
    ):
        raise ValueError("Unverified dataset or calendar")
    names = {
        "tradedate": "date",
        "tradingdate": "date",
        "timestamp": "date",
        "ticker": "symbol",
        "indexname": "symbol",
        "shares traded": "volume",
        "sharestraded": "volume",
        "tottrdqty": "volume",
        "availableat": "available",
        "knownon": "available",
        "adjustmentverified": "adjusted",
    }
    columns = [re.sub("[ _-]", "", str(k).lower()) for k in frame.columns]
    frame = frame.copy()
    frame.columns = [names.get(k, k) for k in columns]
    if len(set(frame.columns)) != len(columns) or frame.empty:
        raise ValueError("Ambiguous or empty input")
    if index and slug.startswith("sudalairajkumar/") and "symbol" not in frame:
        frame["symbol"] = index
    required = {"open", "high", "low", "close", "volume", "date"}
    if not required.issubset(frame) or not {"symbol", "isin"}.intersection(
        frame.columns
    ):
        raise ValueError("Missing OHLCV or identity")
    proof = {"available", "adjusted"}.issubset(frame)
    # Remove supplied targets before materializing records. Features are rebuilt from OHLCV.
    frame = frame.loc[
        :,
        [
            c
            for c in frame.columns
            if not c.startswith(("fwd", "future", "target", "lead"))
        ],
    ]
    columns_mapped = list(frame.columns)
    groups = {}
    symbols = {}
    ids = {}
    for values in frame.itertuples(index=False, name=None):
        record = dict(zip(columns_mapped, values))
        if any(
            str(record.get(k, "")).strip().lower() in {"demo", "synthetic", "true", "1"}
            for k in ("synthetic", "issynthetic", "datastatus", "source")
        ):
            raise ValueError("Synthetic observations prohibited")
        day = session(record["date"])
        if (
            day > as_of
            or day not in calendar
            or ("available" in record and session(record["available"]) != day)
        ):
            raise ValueError("Future or unexpected observation")
        symbol = str(record.get("symbol", record.get("isin"))).strip().upper()
        isin = str(record.get("isin", "")).strip().upper()
        if (
            not re.fullmatch(r"[A-Z0-9][A-Z0-9 &./_-]{0,79}", symbol)
            or symbol in ("NAN", "NONE", "NULL")
            or "DEMO" in symbol
        ):
            raise ValueError("Invalid identity")
        if "isin" in record and (not isin.startswith("IN") or not valid_isin(isin)):
            raise ValueError("Invalid ISIN")
        if isin and (
            symbols.setdefault(symbol, isin) != isin
            or ids.setdefault(isin, symbol) != symbol
        ):
            raise ValueError("Inconsistent identity")
        if str(record.get("adjusted", "")).lower() not in ("1", "true", "verified"):
            proof = False
        # A supplied event cannot be used before its disclosure or effective date.
        for field in ("actionknownon", "actionavailableat", "actioneffectivedate"):
            if (
                field == "actioneffectivedate"
                and field in record
                and not pd.isna(record[field])
                and ":" not in str(record[field])
            ):
                if session(record[field]) > day:
                    raise ValueError("Future corporate action")
                continue
            if (
                field in record
                and not pd.isna(record[field])
                and published_late(record[field], day, record.get("available"))
            ):
                raise ValueError("Future corporate action")
        if "sectoravailableat" in record and published_late(
            record["sectoravailableat"], day, record.get("available")
        ):
            raise ValueError("Future sector observation")
        if "sectorindex" in record and "sectoravailableat" not in record:
            proof = False
        if "adjustmentfactor" in record:
            factor = float(record["adjustmentfactor"])
            if not np.isfinite(factor) or factor <= 0:
                raise ValueError("Invalid adjustment factor")
            if factor != 1 and any(
                pd.isna(record.get(k)) for k in ("actionknownon", "actioneffectivedate")
            ):
                proof = False
        raw = {k: float(record[k]) for k in required - {"date"}}
        if (
            not all(np.isfinite(v) and v > 0 for v in raw.values())
            or not raw["volume"].is_integer()
            or not raw["low"]
            <= min(raw["open"], raw["close"])
            <= max(raw["open"], raw["close"])
            <= raw["high"]
        ):
            raise ValueError("Invalid OHLCV")
        sector = float(record["sectorindex"]) if "sectorindex" in record else None
        if sector is not None and not (np.isfinite(sector) and sector > 0):
            raise ValueError("Invalid sector index")
        rows = groups.setdefault(isin or symbol, {})
        if day in rows:
            raise ValueError("Duplicate observation")
        rows[day] = (SimpleNamespace(**raw), sector)
    coverage = {}
    for key, rows in sorted(groups.items()):
        days = sorted(rows)
        audit = validate_calendar(days, calendar)
        missing = len(audit["missing_sessions"])
        coverage[key] = dict(
            first=str(days[0]), last=str(days[-1]), rows=len(days), missing=missing
        )
        if any(
            abs(rows[b][0].close / rows[a][0].close - 1) > 0.30
            for a, b in zip(days, days[1:])
        ):
            proof = False
        if missing or audit["max_gap_days"] > 5:
            proof = False
    return groups, dict(
        status="PASS" if proof else "PARTIAL",
        coverage=coverage,
        rows=len(frame),
        warnings=[
            "Survivorship and issuer adjustments require independent verification"
        ],
    )


def inner_logistic_search(x, y, train, h):
    """Research-only C selection on an inner origin. Never changes registry decisions."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    start = len(train) * 4 // 5
    if start <= h + 1 or len(train) - start < 20:
        return {"abstained": True}
    fit, validation = train[: start - h - 1], train[start:]
    if fit[-1] + h + 1 >= validation[0] or len(np.unique(y[fit] > 0)) < 2:
        return {"abstained": True}
    scaler = StandardScaler().fit(x[fit])
    scores = {}
    for c in (0.1, 1.0, 10.0):
        clf = LogisticRegression(C=c, max_iter=500, random_state=421)
        clf.fit(scaler.transform(x[fit]), y[fit] > 0)
        prob = clf.predict_proba(scaler.transform(x[validation]))[:, 1]
        scores[str(c)] = float(np.mean((prob - (y[validation] > 0)) ** 2))
    return dict(
        fit_end=int(fit[-1]),
        validation_start=int(validation[0]),
        validation_end=int(validation[-1]),
        brier=scores,
        selected_c=min(scores, key=scores.__getitem__),
        research_only=True,
    )


def diagnostics(
    report,
    z,
    y,
    probs,
    expected,
    train,
    cal,
    test,
    h,
    *,
    width,
    raw_x,
    names,
    shrink=False,
):
    from sklearn.linear_model import QuantileRegressor

    report["inner_logistic_search"] = inner_logistic_search(raw_x, y, train, h)
    key = report["selected"]
    pred = expected[key]
    actual = y[test]
    # Research comparator only. The release candidate is frozen before diagnostics.
    a, b = report["split_bounds"]["validation"]
    members = {k: p for k, p in probs.items() if k not in BASE}
    vote, weights = validation_vote(members, y > 0, slice(a, b + 1))
    if shrink:
        # Shrink unstable validation weights towards uniform for overlapping labels.
        mass = sum(weights.values())
        trust = (b - a + 1) / (b - a + 1 + 30 * h)
        weights = {
            k: trust * v / mass + (1 - trust) / len(weights) for k, v in weights.items()
        }
        vote = soft_vote_ensemble(members, weights)
    report["ensemble_weights"] = {
        k: v / sum(weights.values()) for k, v in weights.items()
    }
    estimate = np.average(
        [expected[k] for k in members], axis=0, weights=[weights[k] for k in members]
    )
    # Empirical residual band only. The weights postdate residual calibration.
    low_offset, high_offset = np.quantile(y[cal] - estimate[cal], [0.05, 0.95])
    report["holdout"]["ensemble"] = scores(
        actual,
        vote[test],
        estimate[test],
        estimate[test] + low_offset,
        estimate[test] + high_offset,
    )
    report["holdout"]["ensemble"]["interval_method"] = "empirical_diagnostic_only"
    # Condition only on volatility observable at the forecast origin.
    vol = raw_x[:, names.index("volatility20")]
    threshold = float(np.median(vol[train]))
    elevated = vol[test] > threshold
    report["regime_volatility_threshold"] = threshold
    block = max(5, h)
    for k, p in {**probs, "ensemble": vote}.items():
        selected = p[test]
        accepted = np.maximum(selected, 1 - selected) >= 0.6
        correct = (selected >= 0.5) == (actual > 0)
        diagnostic = report["holdout"][k]
        diagnostic["confidence_screen"] = dict(
            accepted=int(accepted.sum()),
            acceptance=float(accepted.mean()),
            abstention=float((~accepted).mean()),
            conditional_accuracy=float(correct[accepted].mean())
            if accepted.any()
            else None,
        )
        diagnostic["regimes"] = {}
        for regime, mask in (
            ("above_train_median", elevated),
            ("at_or_below_train_median", ~elevated),
        ):
            diagnostic["regimes"][regime] = dict(
                n=int(mask.sum()),
                accuracy=float(correct[mask].mean()) if mask.any() else None,
                brier=float(np.mean((selected[mask] - (actual[mask] > 0)) ** 2))
                if mask.any()
                else None,
            )
        diagnostic["accuracy_ci_block"] = (
            cf.block_bootstrap_coverage_ci(correct, block_size=block)
            if len(actual) >= 2 * block
            else None
        )
        metrics = cf.compute_classification_report(actual > 0, p[test])
        for field in (
            "ece",
            "mce",
            "reliability_bins",
            "balanced_accuracy",
            "accuracy_ci_iid",
        ):
            report["holdout"][k][field] = metrics[field]
    report["baseline_deltas"] = {
        k: {
            base: {
                "brier_improvement": report["holdout"][base]["brier"]
                - metrics["brier"],
                "accuracy_improvement": metrics["accuracy"]
                - report["holdout"][base]["accuracy"],
            }
            for base in BASE
        }
        for k, metrics in report["holdout"].items()
        if k not in BASE
    }
    report["risk_coverage"] = cf.risk_coverage_curve(actual > 0, probs[key][test])
    residual = abs(y[cal] - pred[cal])
    q = cf.weighted_conformal_quantile(residual)
    split = cf.split_conformal_fit(y[cal], pred[cal])
    aci = cf.adaptive_conformal_sequence(actual, pred[test], residual, horizon=h)
    intervals = {
        "split": cf.split_conformal_predict(split, pred[test]),
        "weighted": (pred[test] - q, pred[test] + q),
        "aci": (aci["lowers"], aci["uppers"]),
    }
    low, high = [
        QuantileRegressor(quantile=a, alpha=0.05, solver="highs")
        .fit(z[train], y[train])
        .predict(z)
        for a in (0.05, 0.95)
    ]
    if np.all(low[cal] <= high[cal]) and np.all(low[test] <= high[test]):
        intervals["cqr"] = cf.cqr_predict(
            cf.cqr_fit(y[cal], low[cal], high[cal]), low[test], high[test]
        )
    else:
        report["reasons"].append("crossed_quantiles")
    report["intervals"] = {}
    for name, (lo, hi) in intervals.items():
        lo, hi = np.asarray(lo), np.asarray(hi)
        if not np.isfinite([lo, hi]).all() or np.any(hi < lo):
            report["reasons"].append("insufficient_calibration")
            continue
        coverage = float(np.mean((lo <= actual) & (actual <= hi)))
        report["intervals"][name] = dict(
            coverage=coverage,
            width=float(np.mean(hi - lo)),
            coverage_ci_block=cf.block_bootstrap_coverage_ci(
                (lo <= actual) & (actual <= hi), block_size=block
            )
            if len(actual) >= 2 * block
            else None,
        )
        if coverage < 0.8:
            report["reasons"].append("poor_coverage_" + name)
    if not np.isfinite(split["q_hat"]) or 2 * split["q_hat"] > width:
        report["reasons"].append("interval_too_wide")
    report["screened_fraction"] = float(
        np.mean(np.maximum(probs[key][test], 1 - probs[key][test]) < 0.6)
    )
    if not report["reasons"]:
        report["interval90"] = [
            max(-1.0, float(pred[-1] - split["q_hat"])),
            float(pred[-1] + split["q_hat"]),
        ]


def benchmark(rows, *, width=0.2):
    if not approved() or not 0 < width <= 1:
        raise PermissionError("REAL_TRAINING_BLOCKED")
    bars, sector = zip(*(rows[d] for d in sorted(rows)))
    counts = readiness(len(bars))
    results = {}
    for h in HORIZONS:
        label = f"{h}D"
        failed = dict(abstained=True, evidence="INSUFFICIENT_EVIDENCE", **counts[label])
        if counts[label]["missing_fit"]:
            results[label] = dict(failed, reasons=["missing_fit_history"])
            continue
        try:
            names, x = matrix(bars, sector if all(sector) else None)
            prices = np.array([b.close for b in bars])[-len(x) :]
            report, _ = experiment(
                x,
                prices,
                names,
                h,
                diagnostics=lambda *a: diagnostics(
                    *a, width=width, raw_x=x, names=names
                ),
            )
            start, end = report["split_bounds"]["test"]
            observed = prices[start : end + h + 1]
            report["holdout_asset_max_drawdown"] = float(
                np.min(observed / np.maximum.accumulate(observed) - 1)
            )
            if report["reasons"] or counts[label]["missing_evidence"]:
                if counts[label]["missing_evidence"]:
                    report["reasons"].append("missing_evidence_history")
                report.update(failed)
                for name in (
                    "interval90",
                    "confidence",
                    "probability_up",
                    "uncertainty",
                    "expected_return",
                    "downside",
                ):
                    report.pop(name, None)
            json.dumps(report, allow_nan=False)
            results[label] = report
        except (ValueError, ArithmeticError):
            results[label] = dict(failed, reasons=["invalid_or_insufficient_evidence"])
    return dict(
        model_version=VERSION,
        horizons=results,
        abstention_rate=sum(r["abstained"] for r in results.values()) / len(results),
    )
