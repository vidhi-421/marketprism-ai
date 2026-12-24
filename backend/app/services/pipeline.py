"""Checkpointed, rate-limited, retry-safe market-wide research orchestrator.

Python workers own computation; n8n schedules and routes notifications.
No external network or live messaging calls occur in this module.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean
from time import monotonic, sleep

ORDERED_STAGES = (
    "directory_update",
    "data_import",
    "quality_check",
    "indicators",
    "features",
    "forecasts",
    "evaluation",
    "drift_check",
    "sector_summary",
    "dashboard_refresh",
    "notification_events",
)


def summarize_sectors(entries: list[dict]) -> list[dict]:
    """Aggregate per-sector breadth, momentum, volatility, and abstentions."""
    buckets: dict[str, list[dict]] = defaultdict(list)
    for item in entries:
        sector = (item.get("sector") or "Unclassified").strip() or "Unclassified"
        buckets[sector].append(item)
    summaries = []
    for sector, rows in sorted(buckets.items()):
        returns = [
            float(r["return_pct"])
            for r in rows
            if isinstance(r.get("return_pct"), (int, float))
        ]
        vols = [
            float(r["volatility"])
            for r in rows
            if isinstance(r.get("volatility"), (int, float))
        ]
        adv = sum(1 for r in returns if r > 0)
        dec = sum(1 for r in returns if r < 0)
        flat = sum(1 for r in returns if r == 0)
        abstained = sum(1 for r in rows if r.get("abstained"))
        summaries.append(
            dict(
                sector=sector,
                count=len(rows),
                advancing=adv,
                declining=dec,
                flat=flat,
                abstained=abstained,
                avg_return_pct=round(fmean(returns), 4) if returns else None,
                avg_volatility=round(fmean(vols), 6) if vols else None,
            )
        )
    return summaries


def _load_ckpt(path: Path | None) -> dict:
    if path is None or not path.exists():
        return {"completed_jobs": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("completed_jobs", {})
    return data


def _save_ckpt(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def run_research_cycle(
    job_key: str,
    handlers: dict[str, Callable[[dict], dict]],
    *,
    checkpoint_path: Path | None = None,
    max_retries: int = 3,
    min_interval_seconds: float = 0.0,
    stop_on_error: bool = False,
    wait: Callable[[float], None] = sleep,
    clock: Callable[[], float] = monotonic,
) -> dict:
    """Execute ordered research stages with idempotency, backoff, and health logs."""
    state = _load_ckpt(checkpoint_path)
    if job_key in state["completed_jobs"]:
        return dict(
            job_key=job_key,
            status="duplicate_skipped",
            stages=[],
            started_at=datetime.now(UTC).isoformat(),
            finished_at=datetime.now(UTC).isoformat(),
        )
    started = datetime.now(UTC).isoformat()
    context: dict = {"job_key": job_key}
    stage_logs: list[dict] = []
    last_call: float | None = None
    failures = 0

    for stage in ORDERED_STAGES:
        fn = handlers.get(stage)
        if fn is None:
            stage_logs.append(dict(stage=stage, status="skipped", attempts=0))
            continue
        if min_interval_seconds > 0 and last_call is not None:
            elapsed = clock() - last_call
            if elapsed < min_interval_seconds:
                wait(min_interval_seconds - elapsed)
        last_call = clock()
        t0 = clock()
        error_msg = None
        output = None
        attempts = 0
        for attempt in range(max(1, max_retries)):
            attempts = attempt + 1
            try:
                output = fn(context)
                error_msg = None
                break
            except Exception as exc:
                error_msg = f"{type(exc).__name__}: {str(exc)[:180]}"
                if attempt + 1 < max(1, max_retries):
                    wait(0.2 * 2**attempt)
        duration_ms = round((clock() - t0) * 1000, 2)
        if error_msg is not None:
            failures += 1
            stage_logs.append(
                dict(
                    stage=stage,
                    status="failed",
                    attempts=attempts,
                    duration_ms=duration_ms,
                    error=error_msg,
                )
            )
            if stop_on_error:
                break
        else:
            context[stage] = output if output is not None else {}
            stage_logs.append(
                dict(
                    stage=stage,
                    status="ok",
                    attempts=attempts,
                    duration_ms=duration_ms,
                )
            )

    overall = "ok" if failures == 0 else "partial_failure"
    finished = datetime.now(UTC).isoformat()
    if failures == 0:
        state["completed_jobs"][job_key] = dict(finished_at=finished, status=overall)
        if checkpoint_path is not None:
            _save_ckpt(checkpoint_path, state)
    return dict(
        job_key=job_key,
        status=overall,
        failures=failures,
        started_at=started,
        finished_at=finished,
        stages=stage_logs,
        delivery_enabled=False,
    )
