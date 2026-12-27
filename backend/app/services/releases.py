"""Explicit research releases. Never restore stale probabilities after rollback."""

from hashlib import sha256
from math import isclose, isfinite

from app.services.quant import (
    HORIZONS,
    VERSION,
    _quality,
    benchmark_failures,
    fold_stable,
)


def eligible(report, incumbent):
    """Recheck evidence at promotion even if a stored summary says it passed."""
    try:
        h = report["horizon"]
        key = report["selected"]
        if (
            h not in HORIZONS
            or type(h) is not int
            or report["version"] != VERSION
            or key not in ("logistic", "forest", "lightgbm", "xgboost")
            or report["abstained"] is not False
            or report["reasons"] != []
            or any(
                type(report[k]) not in (int, float)
                for k in ("drift_z", "probability_up", "expected_return")
            )
            or not 0 <= report["drift_z"] <= 3
            or report["evidence"] != "HISTORICAL_ONLY"
            or not 0 <= report["probability_up"] <= 1
            or 0.4 < report["probability_up"] < 0.6
            or not isfinite(report["expected_return"])
        ):
            return False
        bounds = report["split_bounds"]
        previous = -h - 1
        for name in ("train", "probability", "residual", "validation", "test"):
            start, end = bounds[name]
            if (
                type(start) is not int
                or type(end) is not int
                or start <= previous + h
                or end - start + 1 < (120 if name == "train" else 40)
            ):
                return False
            previous = end
        origins = (end - start) // h + 1
        if origins < 30 or origins != report["independent_origins"]:
            return False
        for name in ("validation", "holdout"):
            split = report[name]
            a, b = bounds["test" if name == "holdout" else name]
            if any(
                type(m["n"]) is not int or m["n"] != b - a + 1
                for m in split.values()
                if "n" in m
            ):
                return False
            if split[key]["n"] != b - a + 1 or benchmark_failures(split, key):
                return False
            if incumbent and incumbent != key:
                loss, acc = _quality(split[key])
                other_loss, other_acc = _quality(split[incumbent])
                if loss >= other_loss or acc < other_acc:
                    return False
        if len(report["walk_forward"]) != 3:
            return False
        for fold in report["walk_forward"]:
            if (
                any(
                    type(fold[k]) is not int
                    for k in (
                        "train_end",
                        "probability_start",
                        "probability_end",
                        "cal_start",
                        "cal_end",
                        "test_start",
                        "n",
                    )
                )
                or fold.get("abstained")
                or fold["test_start"] != start
                or fold["n"] <= 0
                or fold["train_end"] < 119
                or fold["train_end"] + h >= fold["probability_start"]
                or fold["probability_end"] - fold["probability_start"] < 39
                or fold["probability_end"] + h >= fold["cal_start"]
                or fold["cal_end"] - fold["cal_start"] < 39
                or fold["cal_end"] + h >= start
                or not fold_stable(fold)
            ):
                return False
            start += fold["n"]
        return start == end + 1
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return False


def coherent_forecast(report):
    """Validate the same signed return bounds at promotion and inference."""
    lo, hi = report["interval90"]
    p = report["probability_up"]
    expected = report["expected_return"]
    downside = report["downside"]
    confidence = report["confidence"]
    return (
        all(
            type(v) in (float, int) and isfinite(v)
            for v in (lo, hi, p, expected, downside, confidence)
        )
        and -1 <= lo <= expected <= hi
        and lo < hi
        and isclose(downside, max(0, -lo))
        and isclose(confidence, max(p, 1 - p))
    )


def release(db, series, h, root, origin, rollback=False):
    args = (series, h, VERSION)
    history = db.execute(
        """select origin,action from marketprism_quant.releases
      where series=%s and horizon=%s and version=%s order by id""",
        args,
    ).fetchall()
    stack = []
    for day, action in history:
        if action == "promote":
            stack.append(day)
        elif stack:
            stack.pop()
    if rollback:
        if not stack:
            return False
        stack.pop()
        target = stack[-1] if stack else None
    else:
        if stack and origin <= stack[-1]:
            return False

        def candidate(day):
            return db.execute(
                """select report,artifact_sha from marketprism_quant.registry
            where series=%s and horizon=%s and version=%s and origin=%s""",
                (*args, day),
            ).fetchone()

        current = candidate(origin)
        incumbent = candidate(stack[-1])[0]["selected"] if stack else None
        if (
            not current
            or current[0].get("horizon") != h
            or not eligible(current[0], incumbent)
        ):
            return False
        try:
            if not coherent_forecast(current[0]):
                return False
        except (KeyError, ValueError, TypeError, OverflowError):
            return False
        checksum = current[1]
        if (
            not checksum
            or len(checksum) != 64
            or any(c not in "0123456789abcdef" for c in checksum)
        ):
            return False
        if sha256((root / (checksum + ".model")).read_bytes()).hexdigest() != checksum:
            raise ValueError("Artifact digest mismatch")
        target = origin
    db.execute(
        "insert into marketprism_quant.releases(series,horizon,version,origin,action) values(%s,%s,%s,%s,%s)",
        (*args, target, "rollback" if rollback else "promote"),
    )
    return True


def tracking(db, series):
    rows = db.execute(
        """select horizon,count(*),avg(correct::int),avg((p-(realized>0)::int)^2),
        avg(p)-avg((realized>0)::int),avg(expected)*100,avg(realized)*100,avg(least(p,1-p)),
        avg(abs(expected-realized)),sqrt(avg((expected-realized)^2)),max(target)
        from (select horizon,correct,realized,target,(report->>'probability_up')::float8 p,
        (report->>'expected_return')::float8 expected from marketprism_quant.registry
        join marketprism_quant.outcomes using(series,origin,horizon,version)
        where series=%s and version=%s) s group by horizon order by horizon""",
        (series, VERSION),
    ).fetchall()
    return {
        str(h) + "D": dict(
            n=n,
            mae=mae,
            rmse=rmse,
            last_target=target.isoformat(),
            accuracy=float(acc),
            brier=brier,
            calibration_bias=bias,
            mean_expected_pct=expected,
            mean_realized_pct=actual,
            mean_uncertainty=uncertainty,
        )
        for h, n, acc, brier, bias, expected, actual, uncertainty, mae, rmse, target in rows
    }


def research_view(report, approved):
    if report["abstained"] or approved:
        return report
    hidden = {
        "probability_up",
        "confidence",
        "uncertainty",
        "expected_return",
        "downside",
        "interval90",
    }
    return dict(
        {k: v for k, v in report.items() if k not in hidden},
        abstained=True,
        evidence="INSUFFICIENT_EVIDENCE",
        reasons=["not_promoted"],
    )
