"""Build an isolated CPU script only with explicit current research approval."""

import os
from pathlib import Path

from app.workers.kaggle_job import FLAGS, approved, package_sources


def bundle(*, transfer=False):
    if not approved():
        raise PermissionError("REAL_TRAINING_BLOCKED")
    folder = Path(__file__).parent
    approvals = {flag: os.environ[flag] for flag in FLAGS}
    approvals["TRANSFER_STUDY"] = "true" if transfer else "false"
    screen = (folder / "session_screen.py").read_text(encoding="utf8")
    return (
        package_sources()
        + f"os.environ.update({approvals!r})\n(root/'session_screen.py').write_text({screen!r},encoding='utf8')\n"
        + (folder / "raw_close.py").read_text(encoding="utf8")
    )
