"""Private Kaggle Cloud orchestration helpers (zero local raw data downloads).

Security invariants:
- Enforces `is_private=True` and `enable_internet=False` on pushed kernels.
- Never logs, returns, or writes `KAGGLE_API_TOKEN` or credentials.
- Never invokes dataset download endpoints; only retrieves small allowlisted
  model/report artifacts validated against `manifest.json` SHA-256 checksums.
- Lazy-imports `kaggle` so the core backend image stays lightweight.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

ALLOWED_ARTIFACT_EXTENSIONS = frozenset(
    {".json", ".txt", ".md", ".log", ".joblib", ".pkl", ".ubj"}
)
BLOCKED_RAW_EXTENSIONS = frozenset(
    {".csv", ".zip", ".parquet", ".xlsx", ".xls", ".gz", ".tar", ".tsv", ".feather"}
)
DEFAULT_MAX_ARTIFACT_BYTES = 25_000_000
_KERNEL_REF_RE = re.compile(r"^[A-Za-z0-9_-]+/[A-Za-z0-9_-]+$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _lazy_api() -> Any:
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    return api


def validate_kernel_ref(kernel_ref: str) -> str:
    if not isinstance(kernel_ref, str) or not _KERNEL_REF_RE.fullmatch(kernel_ref):
        raise ValueError("Invalid Kaggle kernel ref; expected '<owner>/<slug>'.")
    return kernel_ref


def _safe_filename(name: str) -> str:
    p = Path(name)
    if p.is_absolute() or ".." in p.parts or len(p.parts) != 1:
        raise ValueError(f"Unsafe artifact path rejected: {name!r}")
    ext = p.suffix.lower()
    if ext in BLOCKED_RAW_EXTENSIONS or ext not in ALLOWED_ARTIFACT_EXTENSIONS:
        raise ValueError(f"Disallowed artifact file type rejected: {name!r}")
    return p.name


def auth_status(api: Any = None) -> dict[str, Any]:
    """Check Kaggle auth availability without ever exposing the token value."""
    token_present = bool(os.environ.get("KAGGLE_API_TOKEN"))
    try:
        client = api if api is not None else _lazy_api()
        username = client.get_config_value("username") or None
        return {
            "authenticated": True,
            "username": str(username) if username else None,
            "token_present_in_env": token_present,
            "token_redacted": True,
        }
    except Exception as exc:
        return {
            "authenticated": False,
            "username": None,
            "token_present_in_env": token_present,
            "token_redacted": True,
            "error": type(exc).__name__,
        }


def build_kernel_metadata(
    *,
    owner: str,
    slug: str,
    title: str,
    code_file: str,
    dataset_sources: list[str] | None = None,
    is_private: bool = True,
    enable_gpu: bool = False,
    enable_internet: bool = False,
) -> dict[str, Any]:
    """Build strict private Kaggle kernel metadata (free quota defaults)."""
    if not is_private:
        raise ValueError("Only private Kaggle kernels are permitted.")
    if enable_internet:
        raise ValueError("Internet access must remain disabled on MarketPrism kernels.")
    kernel_ref = validate_kernel_ref(f"{owner}/{slug}")
    return {
        "id": kernel_ref,
        "title": title,
        "code_file": code_file,
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": bool(enable_gpu),
        "enable_tpu": False,
        "enable_internet": False,
        "dataset_sources": list(dataset_sources or []),
        "competition_sources": [],
        "kernel_sources": [],
        "model_sources": [],
    }


def push_kernel(folder: Path, *, api: Any = None) -> dict[str, Any]:
    """Validate private metadata and submit a kernel folder to Kaggle Cloud."""
    meta_path = Path(folder) / "kernel-metadata.json"
    if not meta_path.is_file():
        raise FileNotFoundError(f"Missing {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if meta.get("is_private") is not True:
        raise ValueError("Refusing to push non-private Kaggle kernel.")
    if meta.get("enable_internet") is True:
        raise ValueError("Refusing to push kernel with internet enabled.")
    kernel_ref = validate_kernel_ref(str(meta.get("id", "")))
    code_file = Path(folder) / str(meta.get("code_file", ""))
    if not code_file.is_file():
        raise FileNotFoundError(f"Missing kernel code file: {code_file}")
    client = api if api is not None else _lazy_api()
    resp = client.kernels_push(str(folder))
    resolved_ref = kernel_ref
    raw_ref = None
    if isinstance(resp, dict):
        raw_ref = resp.get("ref")
    elif hasattr(resp, "ref"):
        raw_ref = getattr(resp, "ref", None)
    else:
        try:
            parsed = json.loads(str(resp))
            if isinstance(parsed, dict):
                raw_ref = parsed.get("ref")
        except Exception:
            raw_ref = None
    if isinstance(raw_ref, str):
        cleaned = raw_ref.strip().lstrip("/")
        if cleaned.startswith("code/"):
            cleaned = cleaned[len("code/") :]
        if _KERNEL_REF_RE.fullmatch(cleaned):
            resolved_ref = cleaned
    return {
        "kernel_ref": resolved_ref,
        "requested_ref": kernel_ref,
        "is_private": True,
        "response": str(resp),
    }


def _extract_status(raw: Any) -> tuple[str, str]:
    if isinstance(raw, dict):
        status = raw.get("status", "unknown")
        msg = raw.get("failureMessage") or raw.get("failure_message") or ""
    else:
        status = getattr(raw, "status", "unknown")
        msg = getattr(raw, "failure_message", None) or getattr(
            raw, "failureMessage", ""
        )
    if hasattr(status, "name"):
        status = status.name
    return str(status).strip().lower(), str(msg or "")


def wait_for_kernel(
    kernel_ref: str,
    *,
    poll_seconds: float = 10.0,
    max_attempts: int = 30,
    api: Any = None,
    sleeper: Any = time.sleep,
) -> dict[str, Any]:
    """Poll Kaggle kernel status with bounded retries until terminal state."""
    ref = validate_kernel_ref(kernel_ref)
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")
    client = api if api is not None else _lazy_api()
    history: list[str] = []
    for attempt in range(1, max_attempts + 1):
        status, failure_msg = _extract_status(client.kernels_status(ref))
        history.append(status)
        if status.endswith("complete"):
            return {
                "kernel_ref": ref,
                "status": "complete",
                "attempts": attempt,
                "history": history,
            }
        if any(tok in status for tok in ("error", "cancel", "fail")):
            return {
                "kernel_ref": ref,
                "status": status,
                "failure_message": failure_msg[:300],
                "attempts": attempt,
                "history": history,
            }
        if attempt < max_attempts:
            sleeper(poll_seconds)
    return {
        "kernel_ref": ref,
        "status": "timeout",
        "attempts": max_attempts,
        "history": history,
    }


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_manifest(output_dir: Path) -> dict[str, Any]:
    manifest_path = output_dir / "manifest.json"
    if not manifest_path.is_file():
        return {"verified": False, "reason": "manifest_missing", "files": []}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    verified_files: list[str] = []
    for entry in manifest.get("artifacts", []):
        name = _safe_filename(str(entry["name"]))
        expected_sha = str(entry["sha256"]).lower()
        expected_bytes = int(entry["bytes"])
        if not _SHA256_RE.fullmatch(expected_sha):
            raise ValueError(f"Invalid manifest SHA-256 for {name!r}")
        target = output_dir / name
        if not target.is_file():
            raise ValueError(f"Manifest artifact missing: {name!r}")
        actual_bytes = target.stat().st_size
        if actual_bytes != expected_bytes:
            raise ValueError(f"Artifact byte-size mismatch for {name!r}")
        if _file_sha256(target) != expected_sha:
            raise ValueError(f"Artifact SHA-256 mismatch for {name!r}")
        verified_files.append(name)
    return {"verified": True, "reason": None, "files": verified_files}


def retrieve_artifacts(
    kernel_ref: str,
    output_dir: Path,
    *,
    max_bytes: int = DEFAULT_MAX_ARTIFACT_BYTES,
    api: Any = None,
) -> dict[str, Any]:
    """Download ONLY small allowlisted kernel output artifacts and verify SHA-256."""
    ref = validate_kernel_ref(kernel_ref)
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")
    client = api if api is not None else _lazy_api()

    listed = client.kernels_list_files(ref)
    files = getattr(listed, "files", listed) or []
    total_bytes = 0
    for item in files:
        fname = item["name"] if isinstance(item, dict) else getattr(item, "name", "")
        _safe_filename(str(fname))
        raw_size = (
            item.get("total_bytes")
            if isinstance(item, dict)
            else getattr(item, "total_bytes", 0)
        )
        total_bytes += int(raw_size or 0)
        if total_bytes > max_bytes:
            raise ValueError(f"Kernel output exceeds max_bytes limit ({max_bytes}).")

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    with tempfile.TemporaryDirectory() as td:
        staging = Path(td)
        client.kernels_output(ref, path=str(staging))
        running = 0
        for child in sorted(staging.iterdir()):
            if child.is_symlink() or not child.is_file():
                raise ValueError(f"Unexpected non-file artifact: {child.name!r}")
            safe = _safe_filename(child.name)
            running += child.stat().st_size
            if running > max_bytes:
                raise ValueError(
                    f"Downloaded artifacts exceed max_bytes ({max_bytes})."
                )
            shutil.copyfile(child, out_path / safe)
            copied.append(safe)

    manifest_check = _verify_manifest(out_path)
    return {
        "kernel_ref": ref,
        "retrieved_files": copied,
        "manifest": manifest_check,
    }


def save_checkpoint(path: Path, state: dict[str, Any]) -> None:
    """Persist resumable job state atomically."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=target.parent, delete=False, suffix=".tmp"
    ) as tmp:
        json.dump(state, tmp, indent=2, sort_keys=True)
        tmp.write("\n")
        tmp_name = tmp.name
    os.replace(tmp_name, target)


def load_checkpoint(path: Path) -> dict[str, Any] | None:
    target = Path(path)
    if not target.is_file():
        return None
    return dict(json.loads(target.read_text(encoding="utf-8")))
