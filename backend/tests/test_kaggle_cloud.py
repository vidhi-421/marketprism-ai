"""Unit tests for private Kaggle Cloud orchestration (100% mocked, no network)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.workers.kaggle_cloud import (
    auth_status,
    build_kernel_metadata,
    load_checkpoint,
    push_kernel,
    retrieve_artifacts,
    save_checkpoint,
    validate_kernel_ref,
    wait_for_kernel,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_script(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_validate_and_build_private_metadata():
    assert validate_kernel_ref("alice/smoke-test") == "alice/smoke-test"
    with pytest.raises(ValueError):
        validate_kernel_ref("../escape")
    with pytest.raises(ValueError):
        build_kernel_metadata(
            owner="alice",
            slug="bad",
            title="Bad",
            code_file="run.py",
            is_private=False,
        )
    with pytest.raises(ValueError):
        build_kernel_metadata(
            owner="alice",
            slug="bad",
            title="Bad",
            code_file="run.py",
            enable_internet=True,
        )
    meta = build_kernel_metadata(
        owner="alice", slug="smoke", title="Smoke", code_file="smoke.py"
    )
    assert meta["is_private"] is True
    assert meta["enable_internet"] is False
    assert meta["enable_gpu"] is False
    assert meta["dataset_sources"] == []


def test_auth_status_never_leaks_token(monkeypatch):
    sentinel = "fake-token-placeholder-for-test"
    monkeypatch.setenv("KAGGLE_API_TOKEN", sentinel)
    fake_api = SimpleNamespace(get_config_value=lambda key: "tester")
    status = auth_status(api=fake_api)
    assert status["authenticated"] is True
    assert status["username"] == "tester"
    assert status["token_present_in_env"] is True
    assert status["token_redacted"] is True
    assert sentinel not in json.dumps(status)


def test_push_kernel_blocks_public_and_accepts_private(tmp_path):
    (tmp_path / "run.py").write_text("print('ok')\n", encoding="utf-8")
    meta_path = tmp_path / "kernel-metadata.json"
    meta_path.write_text(
        json.dumps(
            {
                "id": "tester/pub",
                "code_file": "run.py",
                "is_private": False,
                "enable_internet": False,
            }
        ),
        encoding="utf-8",
    )
    pushed = []
    fake_api = SimpleNamespace(
        kernels_push=lambda p: (
            pushed.append(p) or json.dumps({"ref": "/code/tester/priv-resolved"})
        )
    )
    with pytest.raises(ValueError, match="non-private"):
        push_kernel(tmp_path, api=fake_api)
    assert pushed == []

    meta_path.write_text(
        json.dumps(
            build_kernel_metadata(
                owner="tester", slug="priv", title="Priv", code_file="run.py"
            )
        ),
        encoding="utf-8",
    )
    res = push_kernel(tmp_path, api=fake_api)
    assert res["is_private"] is True
    assert res["kernel_ref"] == "tester/priv-resolved"
    assert res["requested_ref"] == "tester/priv"
    assert pushed == [str(tmp_path)]


def test_wait_for_kernel_transitions():
    seq = iter(
        [
            {"status": "queued"},
            SimpleNamespace(status="running"),
            SimpleNamespace(status=SimpleNamespace(name="COMPLETE")),
        ]
    )
    fake_api = SimpleNamespace(kernels_status=lambda ref: next(seq))
    sleeps = []
    res = wait_for_kernel(
        "tester/priv",
        poll_seconds=1.0,
        max_attempts=5,
        api=fake_api,
        sleeper=lambda s: sleeps.append(s),
    )
    assert res["status"] == "complete"
    assert res["attempts"] == 3
    assert sleeps == [1.0, 1.0]

    err_api = SimpleNamespace(
        kernels_status=lambda ref: {"status": "error", "failureMessage": "boom"}
    )
    err = wait_for_kernel("tester/priv", api=err_api, sleeper=lambda _: None)
    assert err["status"] == "error"
    assert "boom" in err["failure_message"]

    wait_api = SimpleNamespace(kernels_status=lambda ref: {"status": "running"})
    to = wait_for_kernel(
        "tester/priv", max_attempts=2, api=wait_api, sleeper=lambda _: None
    )
    assert to["status"] == "timeout"


def test_retrieve_artifacts_rejects_raw_data_and_bad_digest(tmp_path):
    bad_csv_api = SimpleNamespace(
        kernels_list_files=lambda ref: SimpleNamespace(
            files=[SimpleNamespace(name="prices.csv", total_bytes=100)]
        ),
        kernels_output=lambda ref, path: None,
    )
    with pytest.raises(ValueError, match="Disallowed artifact"):
        retrieve_artifacts("tester/priv", tmp_path / "out1", api=bad_csv_api)

    oversize_api = SimpleNamespace(
        kernels_list_files=lambda ref: SimpleNamespace(
            files=[SimpleNamespace(name="report.json", total_bytes=500)]
        ),
        kernels_output=lambda ref, path: None,
    )
    with pytest.raises(ValueError, match="max_bytes"):
        retrieve_artifacts(
            "tester/priv", tmp_path / "out2", max_bytes=100, api=oversize_api
        )

    payload = b'{"mode": "SYNTHETIC_SMOKE_TEST"}\n'
    sha = hashlib.sha256(payload).hexdigest()
    manifest = json.dumps(
        {
            "artifacts": [
                {"name": "smoke_report.json", "bytes": len(payload), "sha256": sha}
            ]
        }
    ).encode("utf-8")

    def write_valid(ref, path):
        (Path(path) / "smoke_report.json").write_bytes(payload)
        (Path(path) / "manifest.json").write_bytes(manifest)

    ok_api = SimpleNamespace(
        kernels_list_files=lambda ref: SimpleNamespace(
            files=[
                SimpleNamespace(name="smoke_report.json", total_bytes=len(payload)),
                SimpleNamespace(name="manifest.json", total_bytes=len(manifest)),
            ]
        ),
        kernels_output=write_valid,
    )
    res = retrieve_artifacts("tester/priv", tmp_path / "out3", api=ok_api)
    assert res["manifest"]["verified"] is True
    assert "smoke_report.json" in res["manifest"]["files"]

    def write_corrupt(ref, path):
        (Path(path) / "smoke_report.json").write_bytes(b'{"tampered": true}\n')
        (Path(path) / "manifest.json").write_bytes(manifest)

    corrupt_api = SimpleNamespace(
        kernels_list_files=ok_api.kernels_list_files,
        kernels_output=write_corrupt,
    )
    with pytest.raises(ValueError, match="mismatch"):
        retrieve_artifacts("tester/priv", tmp_path / "out4", api=corrupt_api)


def test_checkpoint_roundtrip(tmp_path):
    cp = tmp_path / "ckpt" / "state.json"
    assert load_checkpoint(cp) is None
    save_checkpoint(cp, {"done": ["1D"], "step": 2})
    assert load_checkpoint(cp) == {"done": ["1D"], "step": 2}


def test_smoke_and_training_scripts_safe_defaults(tmp_path, monkeypatch):
    smoke = _load_script(REPO_ROOT / "kaggle" / "smoke_test.py", "mp_smoke_test")
    report = smoke.run_smoke_test(output_dir=tmp_path / "smoke")
    assert report["mode"] == "SYNTHETIC_SMOKE_TEST"
    assert report["real_market_data_used"] is False
    assert report["promoted"] is False
    assert report["small_cal_inf_guard_passed"] is True
    assert report["abstained"] is True
    assert (tmp_path / "smoke" / "manifest.json").is_file()

    train = _load_script(REPO_ROOT / "kaggle" / "train_pipeline.py", "mp_train_pipe")
    monkeypatch.setenv("DATASET_PATH", "/kaggle/input/fake-dataset")
    monkeypatch.delenv("ALLOW_REAL_MARKET_TRAINING", raising=False)
    monkeypatch.delenv("REAL_DATASET_LICENSE_APPROVED", raising=False)
    with pytest.raises(PermissionError, match="Real market training blocked"):
        train.run_pipeline(output_dir=tmp_path / "blocked")

    monkeypatch.delenv("DATASET_PATH", raising=False)
    dry = train.run_pipeline(output_dir=tmp_path / "dry")
    assert dry["mode"] == "SYNTHETIC_DRY_RUN"
    assert dry["real_market_data_used"] is False
    assert dry["promoted"] is False
    assert dry["abstained"] is True
    assert (tmp_path / "dry" / "checkpoints" / "pipeline_state.json").is_file()
