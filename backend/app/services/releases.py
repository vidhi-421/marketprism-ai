"""Explicit research releases. Never restore stale probabilities after rollback."""

from hashlib import sha256

from app.services.quant import VERSION


def eligible(report, incumbent):
    if (
        report.get("abstained") is not False
        or report.get("drift_z", 4) > 3
        or report.get("evidence") != "HISTORICAL_ONLY"
    ):
        return False
    key = report["selected"]
    if incumbent and incumbent != key:
        # Compare both families on the identical candidate windows.
        for split in ("validation", "holdout"):
            scores = report[split]
            if (
                incumbent not in scores
                or scores[key]["brier"] >= scores[incumbent]["brier"]
                or scores[key]["accuracy"] < scores[incumbent]["accuracy"]
            ):
                return False
    return True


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
        if not current or not eligible(current[0], incumbent):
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
