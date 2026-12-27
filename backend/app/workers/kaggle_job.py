"""Private CPU job. A trusted operator pins a source file, calendar and research scope."""

import ast
import hashlib
import json
import re
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd

from app.services.kaggle_research import DATASETS, FLAGS, approved, benchmark, normalize
from app.workers import kaggle_cloud as cloud


def spec(config) -> dict:
    slug = config["slug"]
    name = config["file"]
    if (
        slug not in DATASETS
        or not re.fullmatch(r"[\w .-]+\.(csv|parquet)", name)
        or ".." in name
    ):
        raise ValueError("Unapproved dataset or file")
    if (
        not re.fullmatch("[a-f0-9]{64}", config["sha256"])
        or type(config["version"]) is not int
        or config["version"] < 1
    ):
        raise ValueError("Pin a verified version and file hash")
    if config["license"] != "APPROVED_PRIVATE_RESEARCH" or not approved():
        raise PermissionError("REAL_TRAINING_BLOCKED")
    if not re.fullmatch("[A-Z0-9 &._-]{1,64}", config["security"]):
        raise ValueError("Invalid security")
    if (
        type(config.get("width", 0.2)) not in (float, int)
        or not 0 < float(config.get("width", 0.2)) <= 1
    ):
        raise ValueError("Invalid width")
    days = config["sessions"]
    if not isinstance(days, list) or not 1 <= len(days) <= 30000:
        raise ValueError("Missing or oversized calendar")
    if (
        not all(isinstance(day, str) for day in days)
        or days != sorted(set(days))
        or any(date.fromisoformat(d).isoformat() != d for d in days)
        or date.fromisoformat(days[-1]) > datetime.now(UTC).date()
    ):
        raise ValueError(
            "Expected ordered, distinct ISO sessions through the review date"
        )
    return dict(
        slug=slug,
        file=name,
        sha256=config["sha256"],
        version=config["version"],
        security=config["security"],
        license=config["license"],
        sessions=days,
        width=float(config.get("width", 0.2)),
    )


def calendar_digest(cfg):
    return hashlib.sha256(
        ("\n".join(cfg["sessions"]) + "\n").encode("ascii")
    ).hexdigest()


def run_cloud(config, output):
    cfg = spec(config)
    slug = cfg["slug"]
    root = Path("/kaggle/input")
    files = [
        p / cfg["file"] for p in (root / slug.split("/")[1], root / "datasets" / slug)
    ]
    (path,) = [p for p in files if p.is_file() and p.resolve().is_relative_to(root)]
    if path.stat().st_size > 512 * 1024**2:
        raise ValueError("Input exceeds limit")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != cfg["sha256"]:
            raise ValueError("Source version mismatch")
    now = datetime.now(UTC)
    report: dict = dict(
        source="Kaggle",
        slug=slug,
        version=cfg["version"],
        license=DATASETS[slug],
        license_status="RESEARCH_ONLY",
        data_status="RESEARCH_ONLY",
        promoted=False,
        sha256=cfg["sha256"],
        calendar_sha256=calendar_digest(cfg),
        calendar_sessions=len(cfg["sessions"]),
        interval_width_limit=cfg["width"],
        received_timestamp=now.isoformat(),
        security=cfg["security"],
        training="REAL_TRAINING_BLOCKED",
    )
    try:
        frame = (
            pd.read_parquet(path) if path.suffix == ".parquet" else pd.read_csv(path)
        )
        report["rows"] = len(frame)
        groups, audit = normalize(
            frame,
            slug,
            {date.fromisoformat(s) for s in cfg["sessions"]},
            now.date(),
            index=path.stem.upper(),
        )
        report.update(audit)
        if audit["status"] == "PASS":
            series = groups[cfg["security"]]
            result = benchmark(series, width=cfg["width"])
            report.update(
                result, training="PRIVATE_BENCHMARK", source_timestamp=str(max(series))
            )
            if result["abstention_rate"] == 1:
                report["status"] = "INSUFFICIENT_EVIDENCE"
    except (KeyError, TypeError, ValueError, ArithmeticError):
        report.update(status="BLOCKED", reason="schema_provenance_or_validation_failed")
    output.mkdir(exist_ok=True, parents=True)
    target = output / "training_report.json"
    cloud.save_checkpoint(target, report)
    cloud.save_checkpoint(
        output / "manifest.json",
        dict(
            artifacts=[
                dict(
                    name=target.name,
                    bytes=target.stat().st_size,
                    sha256=cloud._file_sha256(target),
                )
            ]
        ),
    )
    return report


def bundle(config):
    """Package only reviewed source modules into Kaggle's single script."""
    cfg = spec(config)
    return (
        package_sources()
        + f"""from app.workers.kaggle_job import run_cloud
for flag in {FLAGS!r}: os.environ[flag]='true'
run_cloud({cfg!r},Path('/kaggle/working'))
"""
    )


def package_sources():
    root = Path(__file__).parents[1]
    modules = {}
    for name in (
        "services/research_models",
        "services/conformal",
        "services/technical",
        "services/quant",
        "services/ensemble",
        "services/kaggle_research",
        "workers/kaggle_cloud",
        "workers/kaggle_job",
    ):
        modules[name] = (root / (name + ".py")).read_text(encoding="utf8")
    for name, fn in (
        ("services/history_pipeline", "validate_calendar"),
        ("services/quality", "valid_isin"),
        ("services/candlesticks", "detect"),
    ):
        tree = ast.parse((root / (name + ".py")).read_text(encoding="utf8"))
        node = next(
            n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn
        )
        modules[name] = (
            "from __future__ import annotations\nfrom collections import Counter\nimport re\n"
            + ast.unparse(node)
        )
    return f"""import os,sys,tempfile
from pathlib import Path
workspace=tempfile.TemporaryDirectory()
root=Path(workspace.name)
for name,code in {modules!r}.items():
    path=root/'app'/(name+'.py')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(code,encoding='utf8')
sys.path.insert(0,str(root))
"""


def check_listing(cfg):
    """Anonymous metadata only. Never fetch a data file or follow a redirect."""
    from http.client import HTTPSConnection

    slug = cfg["slug"]
    if slug not in DATASETS:
        raise ValueError("Unknown listing")
    client = HTTPSConnection("www.kaggle.com", timeout=10)
    try:
        client.request(
            "GET",
            "/api/v1/datasets/view/" + slug,
            headers={"Accept": "application/json"},
        )
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("Listing unavailable")
        data = response.read(2_000_001)
        if len(data) > 2_000_000:
            raise ValueError("Oversized metadata")
        listing = json.loads(data)
    finally:
        client.close()
    validate_listing(cfg, listing)


def validate_listing(cfg, listing):
    allowed = {DATASETS[cfg["slug"]]}
    if "CC BY-NC 4.0" in allowed:
        allowed.add("Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)")
    if (
        not isinstance(listing, dict)
        or listing.get("ref") != cfg["slug"]
        or listing.get("isPrivate") is not False
        or type(listing.get("currentVersionNumber")) is not int
        or listing["currentVersionNumber"] != cfg["version"]
        or listing.get("licenseName") not in allowed
    ):
        raise ValueError("Kaggle listing identity, version or license changed")


def submit(config, owner, output, api=None):
    cfg = spec(config)
    text = bundle(cfg)
    job = hashlib.sha256(text.encode()).hexdigest()[:16]
    slug = "marketprism-" + job
    checkpoint = output / "state.json"
    client = api or cloud._lazy_api()
    state = cloud.load_checkpoint(checkpoint)
    if not state or state.get("job") != job:
        check_listing(cfg)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            metadata = cloud.build_kernel_metadata(
                owner=owner,
                slug=slug,
                title="MarketPrism " + job,
                code_file="run.py",
                dataset_sources=[cfg["slug"]],
            )
            cloud.save_checkpoint(path / "kernel-metadata.json", metadata)
            (path / "run.py").write_text(text, encoding="utf8")
            ref = cloud.push_kernel(path, api=client)["kernel_ref"]
            state = dict(job=job, kernel_ref=ref, status="pending")
            cloud.save_checkpoint(checkpoint, state)
    ref = state["kernel_ref"]
    if ref.split("/")[0] != owner:
        raise ValueError("Unexpected owner")
    status = cloud.wait_for_kernel(ref, api=client)["status"]
    if status == "complete":
        with tempfile.TemporaryDirectory() as staging:
            folder = Path(staging)
            cloud.retrieve_artifacts(ref, folder, api=client, max_bytes=5000000)
            report = json.loads((folder / "training_report.json").read_text())
            if (
                any(
                    report.get(k) != cfg[k]
                    for k in ("slug", "version", "sha256", "security")
                )
                or report.get("calendar_sha256") != calendar_digest(cfg)
                or report.get("calendar_sessions") != len(cfg["sessions"])
                or report.get("interval_width_limit") != cfg["width"]
                or report.get("source") != "Kaggle"
                or report.get("license") != DATASETS[cfg["slug"]]
                or report.get("promoted") is not False
                or report["license_status"] != "RESEARCH_ONLY"
            ):
                raise ValueError("Unexpected benchmark")
            state.update(
                report=report,
                report_digest=hashlib.sha256(
                    json.dumps(report, sort_keys=True, allow_nan=False).encode()
                ).hexdigest(),
                download_timestamp=datetime.now(UTC).isoformat(),
                manifest=json.loads((folder / "manifest.json").read_text()),
            )
    state["status"] = status
    cloud.save_checkpoint(checkpoint, state)
    return status


if __name__ == "__main__":
    import sys

    if not approved():
        print("REAL_TRAINING_BLOCKED")
    else:
        try:
            print(
                submit(
                    json.loads(Path(sys.argv[1]).read_text()),
                    sys.argv[2],
                    Path(sys.argv[3]),
                )
            )
        except Exception:
            raise SystemExit("Private job unavailable or unverified") from None
