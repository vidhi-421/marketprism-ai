from dataclasses import dataclass
from math import isfinite
from statistics import pstdev

from app.adapters.demo import quality


@dataclass(frozen=True)
class Checks:
    provider_ok: bool
    model_ok: bool
    calibration_error: float | None
    disagreement: float
    demo: bool = False


def gate(rows, checks):
    if not checks.provider_ok:
        return "UNAVAILABLE", "Provider unavailable"
    if not checks.model_ok:
        return "ABSTAINED", "Model unhealthy"
    if len(rows) < (1 if checks.demo else 35) or any(b is None for b in rows):
        return "ABSTAINED", "Insufficient history"
    if quality(rows[-1]) != "ok":
        return "ABSTAINED", "Freshness failed"
    if any(b.volume <= 0 for b in rows):
        return "ABSTAINED", "Insufficient liquidity"
    if any(a.timestamp >= b.timestamp for a, b in zip(rows, rows[1:])):
        return "ABSTAINED", "Unordered observations"
    error = checks.calibration_error
    if (error is None and not checks.demo) or (
        error is not None and not 0 <= error <= 0.1
    ):
        return "ABSTAINED", "Calibration unavailable or poor"
    changes = [b.close / a.close - 1 for a, b in zip(rows, rows[1:])]
    if (
        not isfinite(checks.disagreement)
        or not 0 <= checks.disagreement <= 0.1
        or (changes and pstdev(changes) > 0.1)
        or (rows[-1].high - rows[-1].low) / rows[-1].close > 0.3
    ):
        return "HIGH_UNCERTAINTY", "Volatility or disagreement"
    return (
        ("DEMO", "Uncalibrated illustration")
        if checks.demo
        else ("VALIDATED", "Checks passed")
    )
