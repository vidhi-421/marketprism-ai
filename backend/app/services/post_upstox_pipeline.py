"""22-step automated post-Upstox pipeline orchestration & partial horizon publishing.

Tested solely on synthetic fixtures until authorized Upstox activation.
Never weakens evidence, calibration, or promotion thresholds.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

POST_UPSTOX_STEPS = (
    "historical_backfill",
    "security_master_isin_map",
    "corporate_action_adjustment",
    "trading_calendar_alignment",
    "data_quality_validation",
    "point_in_time_features",
    "horizon_target_construction",
    "leakage_safe_dataset_prep",
    "purged_walk_forward_validation",
    "hyperparameter_selection",
    "model_training",
    "ensemble_construction",
    "probability_calibration",
    "conformal_intervals",
    "independent_holdout_evaluation",
    "dependence_aware_stat_tests",
    "model_comparison",
    "model_promotion_decision",
    "forecast_accountability_ledger",
    "drift_detection",
    "retraining_trigger",
    "model_rollback_guard",
)


def partial_publish_horizons(
    horizon_cards: dict[str, dict],
    *,
    intraday_enabled: bool = False,
) -> dict:
    """Publish only horizons meeting evidence gates; keep intraday disabled by default."""
    published: dict[str, dict] = {}
    withheld: dict[str, list[str]] = {}
    for horizon, card in horizon_cards.items():
        if horizon in {"1m", "5m", "15m", "30m"} and not intraday_enabled:
            withheld[horizon] = ["intraday_disabled_pending_authorized_data"]
            continue
        if card.get("abstained") is not False or card.get("abstention_reasons"):
            withheld[horizon] = list(
                card.get("abstention_reasons") or ["insufficient_evidence"]
            )
            continue
        published[horizon] = card
    return dict(
        published_horizons=sorted(published.keys()),
        withheld_horizons=withheld,
        partial_publication=bool(published) and bool(withheld),
        published=published,
    )


def run_post_upstox_pipeline(
    series: str,
    handlers: dict[str, Callable[[dict], dict]],
    *,
    dry_run: bool = True,
) -> dict:
    """Execute the 22-step automated post-Upstox workflow against mock or real handlers."""
    context: dict = {"series": series, "dry_run": dry_run}
    log: list[dict] = []
    failures = 0
    for step in POST_UPSTOX_STEPS:
        fn = handlers.get(step)
        if fn is None:
            failures += 1
            log.append(dict(step=step, status="failed", error="missing_handler"))
            break
        try:
            out = fn(context)
            if (
                not isinstance(out, dict)
                or ("ok" not in out and "status" not in out)
                or ("ok" in out and out["ok"] is not True and out["ok"] != step)
                or str(out.get("status", "ok")).lower()
                not in {"ok", "success", "passed", "pass", "completed"}
            ):
                raise ValueError("Stage did not complete")
            context[step] = out
            log.append(dict(step=step, status="ok"))
        except Exception as exc:
            failures += 1
            log.append(
                dict(
                    step=step,
                    status="failed",
                    error=type(exc).__name__,
                )
            )
            break
    return dict(
        series=series,
        dry_run=dry_run,
        status="ok" if failures == 0 else "failed",
        total_steps=len(POST_UPSTOX_STEPS),
        completed_steps=sum(1 for r in log if r["status"] == "ok"),
        skipped_steps=sum(1 for r in log if r["status"] == "skipped"),
        failures=failures,
        timestamp=datetime.now(UTC).isoformat(),
        steps=log,
        live_upstox_activated=False,
        live_whatsapp_activated=False,
    )
