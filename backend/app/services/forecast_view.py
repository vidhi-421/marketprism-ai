"""Unified prediction output contract with mathematical consistency guards."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from math import isfinite

from app.models.bar import Exchange

DISCLAIMER = (
    "Educational research estimate only. Ranges are not guaranteed targets "
    "and do not constitute investment advice."
)


def build_forecast_card(
    *,
    isin: str,
    exchange: Exchange,
    horizon: str,
    reference_price: float | None,
    prediction_timestamp: str | datetime | date | None,
    data_status: str,
    model_version: str | None = None,
    dataset_version: str | None = None,
    model_report: dict | None = None,
    technical_forecast: dict | None = None,
    freshness_days: int | None = None,
    expiry_days: int = 3,
) -> dict:
    """Build a complete, honest prediction card from verified model or technical output."""
    if isinstance(prediction_timestamp, (datetime, date)):
        ts_str = prediction_timestamp.isoformat()
        expiry_base = (
            prediction_timestamp.date()
            if isinstance(prediction_timestamp, datetime)
            else prediction_timestamp
        )
        expires_at = (expiry_base + timedelta(days=expiry_days)).isoformat()
    else:
        ts_str = prediction_timestamp
        expires_at = None

    base = dict(
        isin=isin,
        exchange=exchange,
        horizon=horizon,
        reference_price=reference_price,
        prediction_timestamp=ts_str,
        expires_at=expires_at,
        data_status=data_status,
        data_freshness_days=freshness_days,
        model_version=model_version,
        dataset_version=dataset_version,
        disclaimer=DISCLAIMER,
    )

    if freshness_days is not None and not 0 <= freshness_days <= expiry_days:
        model_report = dict(
            abstained=True,
            reasons=[
                "forecast_expired"
                if freshness_days > expiry_days
                else "future_observation"
            ],
        )
    # Prefer promoted ML model report when present
    if model_report is not None:
        abstained = bool(model_report.get("abstained", True))
        reasons = list(model_report.get("reasons") or [])
        importance = model_report.get("importance") or {}
        top_factors = [
            dict(feature=k, weight=float(v))
            for k, v in sorted(
                (
                    (k, v)
                    for k, v in importance.items()
                    if isinstance(v, (int, float)) and isfinite(v)
                ),
                key=lambda item: -abs(item[1]),
            )[:5]
        ]
        if abstained:
            return dict(
                **base,
                model_name=model_report.get("selected"),
                evidence_quality=model_report.get("evidence", "INSUFFICIENT_EVIDENCE"),
                abstained=True,
                abstention_reasons=reasons or ["insufficient_evidence"],
                expected_return_pct=None,
                expected_move_inr=None,
                estimated_price_range=None,
                probability_up=None,
                probability_down=None,
                downside_risk=None,
                confidence=None,
                uncertainty=None,
                interval90=None,
                top_factors=top_factors,
            )
        p_up = float(model_report["probability_up"])
        if not 0.0 <= p_up <= 1.0:
            raise ValueError("probability_up out of [0, 1]")
        p_down = round(1.0 - p_up, 8)
        exp_ret = float(model_report["expected_return"])
        interval = model_report.get("interval90")
        move_inr = (
            reference_price * exp_ret
            if reference_price is not None and isfinite(reference_price)
            else None
        )
        price_range = (
            [
                round(reference_price * (1.0 + float(interval[0])), 2),
                round(reference_price * (1.0 + float(interval[1])), 2),
            ]
            if reference_price is not None
            and isinstance(interval, (list, tuple))
            and len(interval) == 2
            else None
        )
        return dict(
            **base,
            model_name=model_report.get("selected"),
            evidence_quality=model_report.get("evidence", "HISTORICAL_ONLY"),
            abstained=False,
            abstention_reasons=[],
            expected_return_pct=exp_ret * 100.0,
            expected_move_inr=round(move_inr, 2) if move_inr is not None else None,
            estimated_price_range=price_range,
            probability_up=p_up,
            probability_down=p_down,
            downside_risk=model_report.get("downside"),
            confidence=max(p_up, p_down),
            uncertainty=min(p_up, p_down),
            interval90=list(interval) if interval else None,
            top_factors=top_factors,
        )

    # Fallback: walk-forward technical signal (never fabricates price range/expected INR)
    if technical_forecast is not None:
        abstained = bool(technical_forecast.get("abstained", True))
        reason = technical_forecast.get("reason")
        conf = technical_forecast.get("confidence")
        direction = technical_forecast.get("direction")
        p_up = p_down = None
        if not abstained and conf is not None and direction in ("up", "down"):
            p_up = float(conf) if direction == "up" else round(1.0 - float(conf), 8)
            p_down = round(1.0 - p_up, 8)
        return dict(
            **base,
            model_name="technical-walk-forward",
            evidence_quality="INSUFFICIENT_EVIDENCE" if abstained else data_status,
            abstained=abstained,
            abstention_reasons=[reason] if abstained and reason else [],
            expected_return_pct=None,
            expected_move_inr=None,
            estimated_price_range=None,
            probability_up=p_up,
            probability_down=p_down,
            downside_risk=None,
            confidence=float(conf) if not abstained and conf is not None else None,
            uncertainty=round(1.0 - float(conf), 4)
            if not abstained and conf is not None
            else None,
            interval90=None,
            top_factors=[],
        )

    return dict(
        **base,
        model_name=None,
        evidence_quality="INSUFFICIENT_EVIDENCE",
        abstained=True,
        abstention_reasons=["no_model_output"],
        expected_return_pct=None,
        expected_move_inr=None,
        estimated_price_range=None,
        probability_up=None,
        probability_down=None,
        downside_risk=None,
        confidence=None,
        uncertainty=None,
        interval90=None,
        top_factors=[],
    )
