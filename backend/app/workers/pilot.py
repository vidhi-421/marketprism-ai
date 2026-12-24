"""Manual offline pilot CLI for operator-supplied authorized datasets.

Never accesses external networks, never activates Upstox, and never imports
synthetic records into a historical archive.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from app.services.analytics import compute_quant_suite
from app.services.history_pipeline import (
    EodFormat,
    file_checksum,
    parse_eod_batch,
    scan_dataset_directory,
)
from app.workers.intelligence import amfi


def inspect_amfi_file(path: Path) -> dict:
    """Validate an authorized AMFI semicolon-delimited NAV text export offline."""
    digest = file_checksum(path)
    schemes: set[str] = set()
    dates: list[str] = []
    valid = 0
    invalid = 0
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        try:
            for row in amfi(stream):
                try:
                    nav = float(row["NAV"])
                    if nav <= 0:
                        raise ValueError("non_positive_nav")
                    schemes.add(row["SCHEME"])
                    dates.append(row["DAY"])
                    valid += 1
                except (ValueError, KeyError):
                    invalid += 1
        except ValueError as exc:
            return dict(
                file=path.name, checksum=digest, status="invalid_schema", error=str(exc)
            )
    return dict(
        file=path.name,
        checksum=digest,
        status="ok" if valid else "empty",
        scheme_count=len(schemes),
        valid_rows=valid,
        invalid_rows=invalid,
        date_min=min(dates) if dates else None,
        date_max=max(dates) if dates else None,
    )


def run_pilot(
    directory: Path | None,
    venue: str,
    *,
    source_label: str = "authorized-eod",
    license_note: str = "personal-research",
    eod_format: EodFormat = "auto",
    include_sme: bool = False,
    checkpoint: Path | None = None,
    amfi_file: Path | None = None,
    run_quant: bool = False,
) -> dict:
    report: dict = {
        "mode": "offline_pilot",
        "network_used": False,
        "upstox_used": False,
    }
    if directory is not None:
        manifest = scan_dataset_directory(
            directory,
            venue,  # type: ignore[arg-type]
            checkpoint_path=checkpoint,
            include_sme=include_sme,
            source_label=source_label,
            license_note=license_note,
            eod_format=eod_format,
        )
        report["eod_manifest"] = manifest
        if run_quant:
            series_bars: dict[str, list] = {}
            for p in sorted(
                f
                for f in directory.iterdir()
                if f.is_file() and f.suffix.lower() in {".csv", ".zip"}
            ):
                b = parse_eod_batch(
                    p,
                    venue,  # type: ignore[arg-type]
                    include_sme=include_sme,
                    source_label=source_label,
                    license_note=license_note,
                    eod_format=eod_format,
                )
                for isin, _ex, day, _sym, prices in b["records"]:
                    series_bars.setdefault(isin, []).append((day, prices))
            quant_checks = {}
            for isin, rows in sorted(series_bars.items())[:5]:
                ordered = [
                    SimpleNamespace(**px) for _, px in sorted(rows, key=lambda r: r[0])
                ]
                if len(ordered) >= 30:
                    quant_checks[isin] = compute_quant_suite(ordered)
                else:
                    quant_checks[isin] = dict(
                        status="INSUFFICIENT_EVIDENCE", bars=len(ordered)
                    )
            report["quant_sample"] = quant_checks
    if amfi_file is not None:
        report["amfi_report"] = inspect_amfi_file(amfi_file)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="MarketPrism offline real-data pilot")
    parser.add_argument(
        "--dir",
        type=Path,
        default=None,
        help="Directory of authorized EOD CSV/ZIP files",
    )
    parser.add_argument("--exchange", choices=("NSE", "BSE"), default="NSE")
    parser.add_argument(
        "--format",
        dest="eod_format",
        choices=("auto", "udiff", "legacy_nse", "legacy_bse"),
        default="auto",
    )
    parser.add_argument("--include-sme", action="store_true")
    parser.add_argument("--source-label", default="authorized-eod")
    parser.add_argument("--license-note", default="personal-research")
    parser.add_argument("--checkpoint", type=Path, default=None)
    parser.add_argument("--amfi-file", type=Path, default=None)
    parser.add_argument("--run-quant", action="store_true")
    args = parser.parse_args()
    if args.dir is None and args.amfi_file is None:
        parser.error("Provide --dir and/or --amfi-file")
    result = run_pilot(
        args.dir,
        args.exchange,
        source_label=args.source_label,
        license_note=args.license_note,
        eod_format=args.eod_format,
        include_sme=args.include_sme,
        checkpoint=args.checkpoint,
        amfi_file=args.amfi_file,
        run_quant=args.run_quant,
    )
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
