import subprocess
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app.db.target import target
from app.services.quality import retrieve
from app.workers import schedule


def test_retry_recovery():
    waits = []

    def fetch():
        if len(waits) < 2:
            raise TimeoutError
        return "ok"

    assert retrieve(fetch, waits.append) == "ok" and waits == [0.25, 0.5]


def test_worker_timeout(caplog):
    with (
        patch.object(
            schedule.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired("worker", 50),
        ) as run,
        patch.object(schedule.time, "sleep", side_effect=StopIteration) as sleep,
    ):
        with pytest.raises(StopIteration):
            schedule.schedule()
    assert run.call_args.kwargs["timeout"] == 50
    assert "TimeoutExpired" in caplog.text and sleep.call_count == 1


def test_db_pair(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    with pytest.raises(HTTPException):
        target()
    for host in [
        "localhost",
        "db.other.supabase.co",
        "db.example.supabase.co.evil.invalid",
    ]:
        monkeypatch.setenv("DATABASE_URL", "postgresql://" + host + "/postgres")
        with pytest.raises(HTTPException):
            target()
    monkeypatch.setenv("DATABASE_URL", "postgresql://db.example.supabase.co/postgres")
    assert target() == "supabase"
    monkeypatch.setenv("PGHOSTADDR", "127.0.0.1")
    with pytest.raises(HTTPException):
        target()


def test_hosted_replay_requires_hosted_database():
    with pytest.raises(RuntimeError, match="Dedicated Supabase"):
        schedule.once(hosted_demo=True)


def test_hosted_role_reset():
    from app.db import store

    with (
        patch.object(store, "target", return_value="supabase"),
        patch.object(schedule, "run_slot", side_effect=TimeoutError),
    ):
        with pytest.raises(TimeoutError):
            schedule.once(hosted_demo=True)
    assert not store.worker_session.get()
    assert store.active_batch.get() is None
