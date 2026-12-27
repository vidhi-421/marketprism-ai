"""Private offline inspection of the adjusted panel. No model code or raw exports."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

PRICE_FIELDS = ["OPEN_ADJ", "HIGH_ADJ", "LOW_ADJ", "CLOSE_ADJ", "QTY_ADJ"]
KEYS = ["SYMBOL", "DATE"]
PIT = {"AVAILABLE_AT", "KNOWN_AT", "RECEIVED_AT", "PUBLISHED_AT", "BROADCAST_TIME"}


def audit(root):
    files = sorted(p for p in root.rglob("*") if p.is_file())
    if len({p.name for p in files}) != len(files):
        raise ValueError("Ambiguous file names")
    details = {}
    keys = []
    forbidden = set()
    for path in files:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        info = details[path.name] = {"sha256": digest, "bytes": path.stat().st_size}
        if path.suffix not in (".csv", ".parquet"):
            continue
        frame = (
            pd.read_parquet(path)
            if path.suffix == ".parquet"
            else pd.read_csv(path, low_memory=False)
        )
        frame.columns = [str(c).upper() for c in frame.columns]
        if frame.columns.duplicated().any():
            raise ValueError("Ambiguous schema")
        info.update(
            rows=len(frame),
            columns=list(frame.columns),
            nulls={c: int(n) for c, n in frame.isna().sum().items() if n},
            timing_fields=sorted(PIT.intersection(frame)),
        )
        forbidden.update(
            c for c in frame if c.startswith(("FWD", "FUTURE", "TARGET", "LEAD"))
        )
        if path.name.startswith("prices_"):
            missing = sorted(set(KEYS + PRICE_FIELDS) - set(frame))
            if missing:
                info["missing"] = missing
                continue
            cols = frame[PRICE_FIELDS].apply(pd.to_numeric, errors="coerce")
            o, h, l, c, v = [cols[k] for k in PRICE_FIELDS]
            info["invalid_ohlcv"] = int(
                (
                    ~np.isfinite(cols).all(axis=1)
                    | (cols <= 0).any(axis=1)
                    | (l > o)
                    | (l > c)
                    | (h < o)
                    | (h < c)
                ).sum()
            )
            info["fractional_adjusted_volume"] = int(np.count_nonzero(v % 1 != 0))
            if {"CLOSE_RAW", "CUM_FACTOR"} <= set(frame):
                factor = frame["CUM_FACTOR"]
                info["factor_errors"] = int(
                    np.count_nonzero(
                        (factor <= 0)
                        | ~np.isfinite(factor)
                        | ~np.isclose(
                            frame["CLOSE_RAW"] / factor, c, rtol=1e-5, atol=1e-4
                        )
                    )
                )
            k = frame[KEYS].copy()
            k["DATE"] = pd.DatetimeIndex(
                pd.to_datetime(k["DATE"], errors="coerce")
            ).normalize()
            if "SEGMENT" in frame:
                k["SEGMENT"] = frame["SEGMENT"]
            keys.append(k)
        elif path.name == "corporate_actions.csv":
            info["duplicate_rows"] = int(frame.duplicated().sum())
            for field in (
                "EX_DATE",
                "EFFECTIVE_DATE",
                "RECORD_DATE",
                "ANNOUNCEMENT_DATE",
            ):
                if field in frame:
                    info[field + "_invalid"] = int(
                        pd.to_datetime(frame[field], errors="coerce").isna().sum()
                    )
        del frame
    report = {
        "files": details,
        "excluded_columns": sorted(forbidden),
        "trained": False,
        "calendar": "observed_union_only",
        "survivorship": "unverified",
        "point_in_time": "unverified",
    }
    if keys:
        rows = pd.concat(keys, ignore_index=True)
        valid = rows.dropna(subset=KEYS)
        dates = sorted(valid.DATE.unique())
        rank = {d: i for i, d in enumerate(dates)}
        groups = KEYS[:1] + (["SEGMENT"] if "SEGMENT" in rows else [])
        idx = (
            valid.assign(session=valid.DATE.map(rank))
            .groupby(groups, dropna=False)
            .session
        )
        gaps = idx.max() - idx.min() + 1 - idx.nunique()
        report.update(
            rows=len(rows),
            invalid_keys=len(rows) - len(valid),
            symbols=valid.SYMBOL.nunique(),
            dates=len(dates),
            first=str(pd.Timestamp(dates[0]).date()),
            last=str(pd.Timestamp(dates[-1]).date()),
            duplicate_keys=int(valid.duplicated(KEYS).sum()),
            candidate_gaps=int(gaps.sum()),
            segments_with_gaps=int((gaps > 0).sum()),
            segments=len(gaps),
            symbols_ending_early=int(
                (valid.groupby("SYMBOL").DATE.max() < dates[-1]).sum()
            ),
        )
    return report


if __name__ == "__main__":
    root = Path("/kaggle/input")
    target = Path("/kaggle/working/validation.json")
    result = audit(root)
    target.write_text(
        json.dumps(result, allow_nan=False, sort_keys=True), encoding="utf8"
    )
