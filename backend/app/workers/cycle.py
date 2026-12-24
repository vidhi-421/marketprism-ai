"""Safe CLI entrypoint for the market-wide research orchestrator (no auto-schedule)."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from app.services.pipeline import run_research_cycle


def dry_run_handlers() -> dict:
    return {
        "directory_update": lambda _: {"mode": "dry_run", "status": "checked"},
        "quality_check": lambda _: {"mode": "dry_run", "status": "checked"},
        "sector_summary": lambda _: {"mode": "dry_run", "sectors": []},
        "notification_events": lambda _: {"mode": "dry_run", "delivery_enabled": False},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="MarketPrism Phase 3 cycle runner")
    parser.add_argument("--dry-run", action="store_true", help="Inspect stages safely")
    parser.add_argument("--job-key", default=None)
    parser.add_argument("--checkpoint", type=Path, default=None)
    args = parser.parse_args()
    job_key = args.job_key or f"cycle-{datetime.now(UTC).strftime('%Y-%m-%d')}"
    if not args.dry_run:
        raise SystemExit(
            "Refusing live cycle without explicit worker database orchestration. Use --dry-run."
        )
    summary = run_research_cycle(
        job_key, dry_run_handlers(), checkpoint_path=args.checkpoint
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
