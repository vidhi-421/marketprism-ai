"""Phase 5 offline real-data readiness scanner for C:\\marketprism-data\\.

Performs zero network calls, zero Upstox calls, and zero synthetic substitutions.
Reports exact per-ISIN session readiness against quant.py thresholds.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.services.history_pipeline import parse_eod_batch, scan_dataset_directory
from app.services.quant import readiness
from app.workers.pilot import inspect_amfi_file

DEFAULT_DATA_ROOT = Path(r"C:\marketprism-data")
EXPECTED_FOLDERS = (
    "masters",
    "eod_nse",
    "eod_bse",
    "actions",
    "indices",
    "amfi",
    "financials",
    "checkpoints",
)


def scan_workspace(root: Path = DEFAULT_DATA_ROOT) -> dict:
    """Inspect all authorized local folders and report exact ML horizon readiness."""
    folder_counts: dict[str, int] = {}
    for name in EXPECTED_FOLDERS:
        p = root / name
        folder_counts[name] = (
            sum(1 for f in p.iterdir() if f.is_file()) if p.is_dir() else 0
        )

    report: dict = dict(
        root=str(root),
        network_used=False,
        upstox_used=False,
        folder_file_counts=folder_counts,
        nse_eod_status="empty",
        bse_eod_status="empty",
        amfi_status="empty",
        ready_for_real_training=False,
        securities_readiness={},
    )

    for venue, folder in (("NSE", "eod_nse"), ("BSE", "eod_bse")):
        d = root / folder
        if not d.is_dir() or not any(
            f.is_file() and f.suffix.lower() in {".csv", ".zip"} for f in d.iterdir()
        ):
            continue
        ckpt = root / "checkpoints" / f"{venue.lower()}_phase5_ckpt.json"
        manifest = scan_dataset_directory(
            d,
            venue,  # type: ignore[arg-type]
            checkpoint_path=ckpt,
            source_label=f"{venue} Authorized Local Archive",
            license_note="operator-verified-local",
        )
        per_isin: dict[str, set[str]] = {}
        for f in sorted(
            x
            for x in d.iterdir()
            if x.is_file() and x.suffix.lower() in {".csv", ".zip"}
        ):
            b = parse_eod_batch(
                f,
                venue,  # type: ignore[arg-type]
                source_label=f"{venue} Authorized Local Archive",
                license_note="operator-verified-local",
            )
            for isin, _ex, day, _sym, _px in b["records"]:
                per_isin.setdefault(isin, set()).add(str(day))
        key = f"{venue.lower()}_eod_status"
        report[key] = dict(
            files_processed=manifest["files_processed"],
            files_skipped=manifest["files_skipped"],
            distinct_securities=len(per_isin),
            last_day=manifest["last_day"],
        )
        for isin, days in sorted(per_isin.items()):
            r = readiness(len(days))
            report["securities_readiness"][f"{venue}:{isin}"] = dict(
                sessions=len(days),
                date_min=min(days),
                date_max=max(days),
                horizons=r,
                eligible_1d=r["1D"]["missing_evidence"] == 0,
            )
            if r["1D"]["missing_evidence"] == 0:
                report["ready_for_real_training"] = True

    amfi_dir = root / "amfi"
    if amfi_dir.is_dir():
        txt_files = sorted(
            f for f in amfi_dir.iterdir() if f.is_file() and f.suffix.lower() == ".txt"
        )
        if txt_files:
            report["amfi_status"] = [inspect_amfi_file(f) for f in txt_files]

    if not report["ready_for_real_training"]:
        report["blocker"] = (
            "No authorized NSE/BSE series with >= 374 verified daily sessions found "
            f"under {root}. Real-data ML training remains BLOCKED."
        )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 5 offline data readiness check")
    parser.add_argument("--root", type=Path, default=DEFAULT_DATA_ROOT)
    args = parser.parse_args()
    print(json.dumps(scan_workspace(args.root), indent=2))


if __name__ == "__main__":
    main()
