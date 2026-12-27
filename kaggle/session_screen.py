"""Offline NSE CM evidence screen. Never publish or train on inferred data."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

# NSE CMTR 54757 (H2 only), 59722, 60338, 60209, 60817, 61518, 64960, MSD 61893.
# NSE CMTR 65587, 65729, 70319, 71775, 72260, 72349.
# Oct 21 2025 held a special session. The panel ends Oct 13 2026.
CLOSED = [
    "2023-08-15",
    "2023-09-19",
    "2023-10-02",
    "2023-10-24",
    "2023-11-14",
    "2023-11-27",
    "2023-12-25",
    "2024-01-22",
    "2024-01-26",
    "2024-03-08",
    "2024-03-25",
    "2024-03-29",
    "2024-04-11",
    "2024-04-17",
    "2024-05-01",
    "2024-05-20",
    "2024-06-17",
    "2024-07-17",
    "2024-08-15",
    "2024-10-02",
    "2024-11-15",
    "2024-11-20",
    "2024-12-25",
    "2025-02-26",
    "2025-03-14",
    "2025-03-31",
    "2025-04-10",
    "2025-04-14",
    "2025-04-18",
    "2025-05-01",
    "2025-08-15",
    "2025-08-27",
    "2025-10-02",
    "2025-10-22",
    "2025-11-05",
    "2025-12-25",
    "2026-01-15",
    "2026-01-26",
    "2026-03-03",
    "2026-03-26",
    "2026-03-31",
    "2026-04-03",
    "2026-04-14",
    "2026-05-01",
    "2026-05-28",
    "2026-06-26",
    "2026-09-14",
    "2026-10-02",
]
OPEN = [
    "2023-11-12",
    "2024-01-20",
    "2024-03-02",
    "2024-05-18",
    "2025-02-01",
    "2026-02-01",
]
# Public SHA-256 of sorted file digests and names, not a credential.
PIN = "07a0c2697774138904e0a50f0f9cb06b79d84d55510fa673d98df55bb546f659"  # pragma: allowlist secret


def calendar():
    return (
        pd.bdate_range("2023-07-01", "2026-10-13")
        .difference(pd.to_datetime(CLOSED))
        .union(pd.to_datetime(OPEN))
    )


def screen(frame, actions, sessions, minimum):
    frame = frame.copy()
    frame["DATE"] = pd.to_datetime(frame.DATE).dt.normalize()
    frame = frame[frame.DATE.between(sessions[0], sessions[-1])]
    missing = sessions.difference(frame.DATE)
    extra = pd.DatetimeIndex(frame.DATE.unique()).difference(sessions)
    if (
        frame.duplicated(["SYMBOL", "DATE"]).any()
        or frame[["SYMBOL", "SEGMENT"]].isna().any().any()
    ):
        raise ValueError("Invalid identity")
    actions = actions.copy()
    actions["EX_DATE"] = pd.to_datetime(actions.EX_DATE)
    affected = set(
        actions.loc[actions.EX_DATE.between(sessions[0], sessions[-1]), "SYMBOL"]
    )
    fields = [
        "OPEN_ADJ",
        "HIGH_ADJ",
        "LOW_ADJ",
        "CLOSE_ADJ",
        "QTY_ADJ",
        "CLOSE_RAW",
        "CUM_FACTOR",
    ]
    a = frame[fields]
    frame = frame.assign(
        clean=np.isfinite(a).all(axis=1)
        & (a > 0).all(axis=1)
        & (a.LOW_ADJ <= a[["OPEN_ADJ", "CLOSE_ADJ"]].min(axis=1))
        & (a.HIGH_ADJ >= a[["OPEN_ADJ", "CLOSE_ADJ"]].max(axis=1))
        & np.isclose(a.CLOSE_ADJ * a.CUM_FACTOR, a.CLOSE_RAW, rtol=1e-5, atol=1e-4)
    )
    rank = frame.DATE.map({d: i for i, d in enumerate(sessions)})
    frame = frame.assign(rank=rank)
    g = frame.groupby(["SYMBOL", "SEGMENT"])
    gaps = g["rank"].max() - g["rank"].min() + 1 - g["rank"].count()
    full = (
        (g.size() == len(sessions))
        & (g["rank"].count() == len(sessions))
        & g.clean.all()
    )
    unchanged = (g.CUM_FACTOR.min() == 1) & (g.CUM_FACTOR.max() == 1)
    no_event = ~full.index.get_level_values(0).isin(affected)
    candidates = full & unchanged & no_event
    symbols = sorted(str(s) for s, segment in full[candidates].index)
    return {
        "candidate_digest": hashlib.sha256("\n".join(symbols).encode()).hexdigest(),
        "sessions": len(sessions),
        "missing": missing.strftime("%Y-%m-%d").tolist(),
        "extra": extra.strftime("%Y-%m-%d").tolist(),
        "calendar_hash": hashlib.sha256(
            ("\n".join(sessions.strftime("%Y-%m-%d")) + "\n").encode()
        ).hexdigest(),
        "invalid": int((~frame.clean).sum()),
        "internal_gaps": int(gaps.sum()),
        "complete_segments": int(full.sum()),
        "no_action_candidates": int(candidates.sum()),
        "fractional_adjusted_volume": int((a.QTY_ADJ % 1 != 0).sum()),
        "structural": {
            h: {
                "fit_shortfall": max(0, x["minimum_fit"] - len(sessions)),
                "evidence_shortfall": max(0, x["minimum_evidence"] - len(sessions)),
            }
            for h, x in minimum.items()
        },
        "trained": False,
        "eligible": 0,
        "blocked": [
            "availability timestamps",
            "raw volume provenance",
            "listing and suspension history",
            "independent rights and input hash",
        ],
    }


def pinned_files(root):
    files = {p.name: p for p in root.rglob("*") if p.is_file()}
    manifest = ""
    for name, path in sorted(files.items()):
        with path.open("rb") as stream:
            manifest += (
                hashlib.file_digest(stream, "sha256").hexdigest() + "  " + name + "\n"
            )
    if hashlib.sha256(manifest.encode()).hexdigest() != PIN:
        raise ValueError("Input changed")
    return files


def main(root, minimum):
    files = pinned_files(root)
    prices = pd.concat(
        [
            pd.read_parquet(files[f"prices_{year}.parquet"])
            for year in (2023, 2024, 2025, 2026)
        ],
        ignore_index=True,
    )
    return screen(
        prices, pd.read_csv(files["corporate_actions.csv"]), calendar(), minimum
    )


if __name__ == "__main__":
    # Frozen minimums from quant.readiness(0) at bdb6093.
    limits = {
        h: {"minimum_fit": a, "minimum_evidence": b}
        for h, a, b in (
            ("1D", 374, 374),
            ("5D", 394, 780),
            ("20D", 469, 2970),
            ("60D", 774, 8810),
        )
    }
    result = main(Path("/kaggle/input"), limits)
    Path("/kaggle/working/screen.json").write_text(json.dumps(result, sort_keys=True))
