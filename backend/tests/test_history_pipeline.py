import csv
import io
from datetime import date
from zipfile import ZipFile

import pytest

from app.services.history_pipeline import (
    parse_eod_batch,
    parse_master_extended,
    scan_dataset_directory,
    validate_calendar,
)

HEADER = [
    "SRC",
    "SGMT",
    "FININSTRMTP",
    "SCTYSRS",
    "TRADDT",
    "ISIN",
    "TCKRSYMB",
    "OPNPRIC",
    "HGHPRIC",
    "LWPRIC",
    "CLSPRIC",
    "TTLTRADGVOL",
]
VALID_ISIN = "INE002A01018"


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)


def test_parse_eod_batch_quarantine_and_dedup(tmp_path):
    csv_path = tmp_path / "nse_eod.csv"
    write_csv(
        csv_path,
        [
            [
                "NSE",
                "CM",
                "STK",
                "EQ",
                "2025-01-02",
                VALID_ISIN,
                "ALPHA",
                "100",
                "105",
                "99",
                "103",
                "5000",
            ],
            # Identical duplicate should be skipped, not added or quarantined
            [
                "NSE",
                "CM",
                "STK",
                "EQ",
                "2025-01-02",
                VALID_ISIN,
                "ALPHA",
                "100",
                "105",
                "99",
                "103",
                "5000",
            ],
            # Conflicting duplicate should be quarantined
            [
                "NSE",
                "CM",
                "STK",
                "EQ",
                "2025-01-02",
                VALID_ISIN,
                "ALPHA",
                "100",
                "105",
                "99",
                "104",
                "5000",
            ],
            # Zero volume quarantined
            [
                "NSE",
                "CM",
                "STK",
                "EQ",
                "2025-01-03",
                VALID_ISIN,
                "ALPHA",
                "103",
                "106",
                "102",
                "105",
                "0",
            ],
            # Invalid OHLC quarantined
            [
                "NSE",
                "CM",
                "STK",
                "EQ",
                "2025-01-06",
                VALID_ISIN,
                "ALPHA",
                "110",
                "105",
                "99",
                "103",
                "2000",
            ],
            # SME row excluded by default
            [
                "NSE",
                "CM",
                "STK",
                "SM",
                "2025-01-07",
                VALID_ISIN,
                "ALPHA",
                "103",
                "106",
                "102",
                "105",
                "1000",
            ],
            # Future session quarantined relative to as_of_max
            [
                "NSE",
                "CM",
                "STK",
                "EQ",
                "2025-01-20",
                VALID_ISIN,
                "ALPHA",
                "103",
                "106",
                "102",
                "105",
                "1000",
            ],
        ],
    )
    batch = parse_eod_batch(
        csv_path,
        "NSE",
        source_label="NSE UDiFF Archive",
        as_of_max=date(2025, 1, 10),
        expected_days={date(2025, 1, 2), date(2025, 1, 3)},
    )
    assert batch["accepted_count"] == 1
    assert batch["skipped_duplicate"] == 1
    assert batch["quarantined_count"] == 4
    assert batch["calendar"]["missing_sessions"] == ["2025-01-03"]
    assert len(batch["checksum"]) == 64

    sme_batch = parse_eod_batch(
        csv_path,
        "NSE",
        include_sme=True,
        source_label="NSE UDiFF Archive",
        as_of_max=date(2025, 1, 10),
    )
    assert sme_batch["accepted_count"] == 2


def test_parse_zip_and_synthetic_provenance_rejected(tmp_path):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(HEADER)
    w.writerow(
        [
            "NSE",
            "CM",
            "STK",
            "EQ",
            "2025-01-02",
            VALID_ISIN,
            "ALPHA",
            "100",
            "105",
            "99",
            "103",
            "5000",
        ]
    )
    zip_path = tmp_path / "eod.zip"
    with ZipFile(zip_path, "w") as z:
        z.writestr("eod.csv", buf.getvalue())
    batch = parse_eod_batch(
        zip_path, "NSE", source_label="NSE Bhavcopy", as_of_max=date(2025, 1, 10)
    )
    assert batch["accepted_count"] == 1
    with pytest.raises(ValueError, match="Synthetic"):
        parse_eod_batch(zip_path, "NSE", source_label="demo test source")


def test_directory_checkpoint_skips_reimport(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    write_csv(
        data_dir / "day1.csv",
        [
            [
                "NSE",
                "CM",
                "STK",
                "EQ",
                "2025-01-02",
                VALID_ISIN,
                "ALPHA",
                "100",
                "105",
                "99",
                "103",
                "5000",
            ]
        ],
    )
    ckpt = tmp_path / "ckpt.json"
    first = scan_dataset_directory(
        data_dir,
        "NSE",
        checkpoint_path=ckpt,
        source_label="NSE UDiFF",
        as_of_max=date(2025, 1, 10),
    )
    assert first["files_processed"] == 1 and first["files_skipped"] == 0
    assert first["last_day"] == "2025-01-02"
    second = scan_dataset_directory(
        data_dir,
        "NSE",
        checkpoint_path=ckpt,
        source_label="NSE UDiFF",
        as_of_max=date(2025, 1, 10),
    )
    assert second["files_processed"] == 0 and second["files_skipped"] == 1


def test_parse_master_extended_sme_and_delisted():
    nse_sm = {
        "SERIES": "SM",
        "ISIN NUMBER": VALID_ISIN,
        "SYMBOL": "ALPHA",
        "NAME OF COMPANY": "Alpha SME Ltd",
    }
    assert parse_master_extended(nse_sm, "NSE", include_sme=False) is None
    parsed = parse_master_extended(nse_sm, "NSE", include_sme=True)
    assert parsed is not None and parsed["segment"] == "SME"

    bse_delisted = {
        "STATUS": "Delisted",
        "ISIN NO": VALID_ISIN,
        "SECURITY ID": "ALPHA",
        "SECURITY CODE": "500325",
        "ISSUER NAME": "Alpha Old Ltd",
    }
    assert parse_master_extended(bse_delisted, "BSE", preserve_delisted=False) is None
    parsed_bse = parse_master_extended(bse_delisted, "BSE", preserve_delisted=True)
    assert parsed_bse is not None and parsed_bse["listing_status"] == "DELISTED"


def test_validate_calendar():
    cal = validate_calendar(
        [date(2025, 1, 2), date(2025, 1, 2), date(2025, 1, 6)],
        {date(2025, 1, 2), date(2025, 1, 3), date(2025, 1, 6)},
    )
    assert cal["duplicate_days"] == ["2025-01-02"]
    assert cal["missing_sessions"] == ["2025-01-03"]
    assert cal["max_gap_days"] == 4
    assert cal["coverage_ratio"] == pytest.approx(2 / 3)
