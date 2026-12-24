"""Incremental authorized historical data pipeline with quarantine and checkpoints.

Reuses existing exchange parsers and ISIN validation without mutating them.
Never generates synthetic records or contacts external networks.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from time import sleep

from pydantic import ValidationError

from app.adapters import exchanges as ex
from app.models.bar import Exchange

EQUITY_CORE_SERIES = frozenset({"EQ"})
EQUITY_EXTENDED_SERIES = frozenset({"EQ", "BE", "SM", "ST", "BZ"})
SYNTHETIC_PATTERN = re.compile(r"\b(demo|synthetic|fixture|mock|fake)\b", re.I)
MAX_QUARANTINE_SAMPLES = 200


def file_checksum(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 hex digest using bounded streaming reads."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def check_provenance(source_label: str, *, reject_synthetic: bool = True) -> str:
    label = (source_label or "").strip()
    if not label or len(label) > 120:
        raise ValueError("Source label must be 1..120 characters")
    if reject_synthetic and SYNTHETIC_PATTERN.search(label):
        raise ValueError("Synthetic provenance is forbidden in historical archive")
    return label


def validate_calendar(
    observed_days: list[date], expected_days: set[date] | None = None
) -> dict:
    """Analyze session completeness, ordering, duplicates, and calendar gaps."""
    duplicates = sorted({d for d in observed_days if observed_days.count(d) > 1})
    unique_sorted = sorted(set(observed_days))
    unordered = observed_days != sorted(observed_days)
    max_gap = max(
        ((b - a).days for a, b in zip(unique_sorted, unique_sorted[1:])), default=0
    )
    missing: list[str] = []
    unexpected: list[str] = []
    coverage = None
    if expected_days:
        exp_set = set(expected_days)
        obs_set = set(unique_sorted)
        missing = [str(d) for d in sorted(exp_set - obs_set)]
        unexpected = [str(d) for d in sorted(obs_set - exp_set)]
        coverage = len(exp_set & obs_set) / len(exp_set) if exp_set else None
    return dict(
        observed_count=len(unique_sorted),
        duplicate_days=[str(d) for d in duplicates],
        unordered=unordered,
        max_gap_days=max_gap,
        missing_sessions=missing,
        unexpected_sessions=unexpected,
        coverage_ratio=coverage,
    )


def parse_master_extended(
    row: dict[str, str],
    venue: Exchange,
    *,
    include_sme: bool = False,
    preserve_delisted: bool = False,
) -> dict | None:
    """Parse master rows with optional NSE SME/BE series and delisted status metadata."""
    if venue == "NSE":
        series = ex.field(row, "SERIES").upper()
        allowed = EQUITY_EXTENDED_SERIES if include_sme else EQUITY_CORE_SERIES
        if series not in allowed:
            return None
        listing = ex.Listing(
            isin=ex.identity(ex.field(row, "ISIN NUMBER", "ISIN")),
            exchange=venue,
            symbol=ex.field(row, "SYMBOL").upper(),
            name=ex.field(row, "NAME OF COMPANY"),
            industry=ex.clean(row.get("INDUSTRY")),
            sector=ex.clean(row.get("SECTOR")),
        )
        return dict(
            **listing.model_dump(),
            series=series,
            segment="SME" if series in {"SM", "ST"} else "MAINBOARD",
            listing_status="ACTIVE",
        )
    status = (row.get("STATUS") or "Active").strip().upper()
    if status != "ACTIVE" and not preserve_delisted:
        return None
    listing = ex.Listing(
        isin=ex.identity(ex.field(row, "ISIN NO", "ISIN NO.", "ISIN")),
        exchange=venue,
        symbol=ex.field(row, "SECURITY ID", "SCRIP ID").upper(),
        code=ex.field(row, "SECURITY CODE", "SCRIP CODE"),
        name=ex.field(row, "ISSUER NAME", "SECURITY NAME", "SCRIP NAME"),
        industry=ex.clean(row.get("INDUSTRY")),
        sector=ex.clean(row.get("SECTOR")),
    )
    return dict(
        **listing.model_dump(),
        series=ex.clean(row.get("GROUP")) or "EQ",
        segment="SME"
        if (row.get("GROUP") or "").upper() in {"M", "MT"}
        else "MAINBOARD",
        listing_status=status,
    )


def _parse_eod_row(
    row: dict[str, str],
    venue: Exchange,
    *,
    allowed_series: frozenset[str],
    cutoff: date,
) -> tuple | None:
    if ex.field(row, "SRC") != venue:
        raise ValueError("exchange_mismatch")
    if ex.field(row, "SGMT") != "CM" or ex.field(row, "FININSTRMTP") != "STK":
        return None
    if venue == "NSE":
        srs = (row.get("SCTYSRS") or "").upper()
        if srs not in allowed_series:
            return None
    day = date.fromisoformat(ex.field(row, "TRADDT"))
    if day > cutoff:
        raise ValueError("future_session")
    prices = ex.Prices(
        open=ex.field(row, "OPNPRIC"),
        high=ex.field(row, "HGHPRIC"),
        low=ex.field(row, "LWPRIC"),
        close=ex.field(row, "CLSPRIC"),
        volume=ex.field(row, "TTLTRADGVOL"),
    )
    if prices.volume <= 0:
        raise ValueError("non_positive_volume")
    return (
        ex.identity(ex.field(row, "ISIN")),
        venue,
        day,
        ex.field(row, "TCKRSYMB").upper(),
        prices.model_dump(),
    )


def parse_eod_batch(
    path: Path,
    venue: Exchange,
    *,
    include_sme: bool = False,
    source_label: str = "authorized-eod",
    license_note: str = "operator-authorized",
    reject_synthetic: bool = True,
    checkpoint_date: date | None = None,
    as_of_max: date | None = None,
    expected_days: set[date] | None = None,
) -> dict:
    """Validate an EOD CSV/ZIP file, quarantine bad rows, and preserve provenance."""
    source = check_provenance(source_label, reject_synthetic=reject_synthetic)
    checksum = file_checksum(path)
    cutoff = as_of_max or ex.today()
    allowed_series = EQUITY_EXTENDED_SERIES if include_sme else EQUITY_CORE_SERIES
    accepted: list[tuple] = []
    seen: dict[tuple[str, str, date], tuple[str, dict]] = {}
    quarantine: list[dict] = []
    quarantined_count = 0
    skipped_checkpoint = 0
    skipped_duplicate = 0
    days_seen: list[date] = []

    with ex.rows(path) as stream:
        for idx, row in enumerate(stream, start=2):
            try:
                parsed = _parse_eod_row(
                    row, venue, allowed_series=allowed_series, cutoff=cutoff
                )
            except (ValueError, ValidationError) as exc:
                quarantined_count += 1
                if len(quarantine) < MAX_QUARANTINE_SAMPLES:
                    quarantine.append(
                        dict(
                            row=idx,
                            reason=str(exc).splitlines()[0][:180],
                            isin=row.get("ISIN"),
                            day=row.get("TRADDT"),
                        )
                    )
                continue
            if parsed is None:
                continue
            isin, ex_name, day, symbol, prices = parsed
            if checkpoint_date is not None and day <= checkpoint_date:
                skipped_checkpoint += 1
                continue
            key = (isin, ex_name, day)
            if key in seen:
                prev_symbol, prev_prices = seen[key]
                if prev_symbol == symbol and prev_prices == prices:
                    skipped_duplicate += 1
                else:
                    quarantined_count += 1
                    if len(quarantine) < MAX_QUARANTINE_SAMPLES:
                        quarantine.append(
                            dict(
                                row=idx,
                                reason="conflicting_duplicate_in_batch",
                                isin=isin,
                                day=str(day),
                            )
                        )
                continue
            seen[key] = (symbol, prices)
            accepted.append(parsed)
            days_seen.append(day)

    calendar = validate_calendar(days_seen, expected_days)
    return dict(
        file=path.name,
        checksum=checksum,
        exchange=venue,
        source=source,
        license_note=license_note,
        imported_at=datetime.now(UTC).isoformat(),
        include_sme=include_sme,
        date_min=str(min(days_seen)) if days_seen else None,
        date_max=str(max(days_seen)) if days_seen else None,
        accepted_count=len(accepted),
        skipped_checkpoint=skipped_checkpoint,
        skipped_duplicate=skipped_duplicate,
        quarantined_count=quarantined_count,
        quarantine=quarantine,
        calendar=calendar,
        records=accepted,
    )


def _read_checkpoint(path: Path | None) -> dict:
    if path is None or not path.exists():
        return {"processed_files": {}, "last_day": None}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid checkpoint structure")
    data.setdefault("processed_files", {})
    data.setdefault("last_day", None)
    return data


def _write_checkpoint(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def scan_dataset_directory(
    directory: Path,
    venue: Exchange,
    *,
    checkpoint_path: Path | None = None,
    include_sme: bool = False,
    source_label: str = "authorized-eod",
    license_note: str = "operator-authorized",
    reject_synthetic: bool = True,
    expected_days: set[date] | None = None,
    as_of_max: date | None = None,
    max_retries: int = 3,
    wait=sleep,
) -> dict:
    """Process all CSV/ZIP files in sorted order using checksum checkpoints."""
    if not directory.is_dir():
        raise ValueError("Dataset directory does not exist")
    source = check_provenance(source_label, reject_synthetic=reject_synthetic)
    state = _read_checkpoint(checkpoint_path)
    processed: dict[str, dict] = state["processed_files"]
    files = sorted(
        p
        for p in directory.iterdir()
        if p.is_file() and p.suffix.lower() in {".csv", ".zip"}
    )
    results = []
    skipped_files = []
    for path in files:
        digest = file_checksum(path)
        if digest in processed:
            skipped_files.append(
                dict(file=path.name, checksum=digest, reason="checkpoint_hit")
            )
            continue
        last_err: Exception | None = None
        for attempt in range(max(1, max_retries)):
            try:
                batch = parse_eod_batch(
                    path,
                    venue,
                    include_sme=include_sme,
                    source_label=source,
                    license_note=license_note,
                    reject_synthetic=reject_synthetic,
                    as_of_max=as_of_max,
                    expected_days=expected_days,
                )
                break
            except OSError as exc:
                last_err = exc
                if attempt + 1 >= max(1, max_retries):
                    raise
                wait(0.1 * 2**attempt)
        else:
            assert last_err is not None
            raise last_err
        summary = {k: v for k, v in batch.items() if k != "records"}
        results.append(summary)
        processed[digest] = dict(
            file=path.name,
            exchange=venue,
            date_min=batch["date_min"],
            date_max=batch["date_max"],
            accepted_count=batch["accepted_count"],
            quarantined_count=batch["quarantined_count"],
            imported_at=batch["imported_at"],
        )
        if batch["date_max"] and (
            state["last_day"] is None or batch["date_max"] > state["last_day"]
        ):
            state["last_day"] = batch["date_max"]
    if checkpoint_path is not None:
        _write_checkpoint(checkpoint_path, state)
    return dict(
        directory=str(directory),
        exchange=venue,
        source=source,
        license_note=license_note,
        files_processed=len(results),
        files_skipped=len(skipped_files),
        skipped_files=skipped_files,
        batches=results,
        last_day=state["last_day"],
    )
