"""Regression tests for the per-job generation cutoff (started_at + cutoff_seconds).

A cutoff is requested at job creation, computed as ``cutoff_at`` when the job
transitions to RUNNING (the clock start), and enforced by the processor as a
hard deadline alongside the handler timeout. Long or unresponsive jobs are
aborted instead of running forever, and the dead-letter reason carries
``cutoff_exceeded:`` so the UI can show "cutoff passed".
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import pytest_asyncio

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core import database as database_module
from app.models.job import Job, JobStatus, JobType
from app.queue.db_manager import JobDatabaseManager
from app.queue.manager import QueueManager
from app.queue.processor import (
    CUTOFF_EXCEEDED,
    HANDLER_TIMEOUT,
    JobCutoffError,
    JobProcessor,
    classify_job_error,
)


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Point the database at a throwaway file for every test."""
    db_path = tmp_path / "test_studio.db"
    monkeypatch.setattr(database_module, "DB_PATH", db_path)
    database_module.init_db()
    return db_path


@pytest_asyncio.fixture
async def queue() -> QueueManager:
    manager = QueueManager()
    manager._jobs.clear()
    manager._subscribers.clear()
    manager._new_job_event.clear()
    return manager


def _make_job(job_type: JobType = JobType.IMAGE_GENERATION, **overrides) -> Job:
    job = Job(job_type=job_type, status=JobStatus.QUEUED)
    for key, value in overrides.items():
        setattr(job, key, value)
    JobDatabaseManager.create_job(job)
    return job


# ---------------------------------------------------------------------------
# Model: computed fields
# ---------------------------------------------------------------------------


def test_seconds_until_cutoff_is_none_without_a_cutoff():
    now = datetime.now()
    job = Job(
        job_type=JobType.IMAGE_GENERATION,
        status=JobStatus.RUNNING,
        created_at=now,
        started_at=now,
    )
    assert job.seconds_until_cutoff is None
    assert job.is_overdue is False


def test_seconds_until_cutoff_and_is_overdue():
    now = datetime.now()
    ten_minutes_ago = now - timedelta(minutes=10)

    # Started long ago with a 1-minute cutoff that has since passed: overdue,
    # and cutoff_at is still >= started_at so the validator passes.
    running_past = Job(
        job_type=JobType.IMAGE_GENERATION,
        status=JobStatus.RUNNING,
        created_at=ten_minutes_ago,
        started_at=ten_minutes_ago,
        cutoff_at=ten_minutes_ago + timedelta(minutes=1),
    )
    assert running_past.is_overdue is True

    running_future = Job(
        job_type=JobType.IMAGE_GENERATION,
        status=JobStatus.RUNNING,
        created_at=now,
        started_at=now,
        cutoff_at=now + timedelta(minutes=10),
    )
    assert running_future.seconds_until_cutoff is not None
    assert running_future.seconds_until_cutoff > 590  # ~600s, small clock drift ok
    assert running_future.is_overdue is False

    # A queued job with a cutoff set is not "overdue" yet: the clock starts at
    # generation start (RUNNING), not at creation.
    queued = Job(
        job_type=JobType.IMAGE_GENERATION,
        status=JobStatus.QUEUED,
        cutoff_at=now - timedelta(minutes=5),
    )
    assert queued.is_overdue is False


def test_cutoff_at_validator_rejects_before_started_at():
    now = datetime.now()
    with pytest.raises(ValueError, match="cutoff_at must be >= started_at"):
        Job(
            job_type=JobType.IMAGE_GENERATION,
            created_at=now,
            started_at=now,
            cutoff_at=now - timedelta(seconds=1),
        )


# ---------------------------------------------------------------------------
# Manager: cutoff_at is computed on the RUNNING transition
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_update_job_computes_cutoff_at_from_cutoff_seconds(queue: QueueManager):
    job = _make_job(cutoff_seconds=300)
    queue._jobs[job.id] = job
    started = datetime.now()

    updated = await queue.update_job(job.id, status=JobStatus.RUNNING)

    assert updated.started_at is not None
    assert updated.cutoff_at is not None
    # Clock starts at generation start: cutoff_at == started_at + cutoff_seconds.
    delta = (updated.cutoff_at - updated.started_at).total_seconds()
    assert 298 <= delta <= 302, f"expected ~300s, got {delta}"
    assert updated.started_at >= started


@pytest.mark.asyncio
async def test_update_job_stores_cutoff_seconds_from_enqueue(queue: QueueManager):
    job = _make_job(cutoff_seconds=120)
    assert job.cutoff_seconds == 120
    assert job.cutoff_at is None  # not computed until the job starts running


@pytest.mark.asyncio
async def test_update_job_does_not_clobber_existing_cutoff_at(queue: QueueManager):
    job = _make_job(cutoff_seconds=300)
    queue._jobs[job.id] = job
    await queue.update_job(job.id, status=JobStatus.RUNNING)
    started_at = job.started_at
    cutoff_at = job.cutoff_at
    assert started_at is not None
    assert cutoff_at is not None

    # A progress tick (status=None) must not recompute or clobber the clock.
    await queue.update_job(job.id, progress=0.5, message="halfway")
    assert job.started_at == started_at
    assert job.cutoff_at == cutoff_at
    assert job.progress == 0.5
    assert job.message == "halfway"


# ---------------------------------------------------------------------------
# Error classification
# ---------------------------------------------------------------------------


def test_classify_job_cutoff_error():
    verdict = classify_job_error(JobCutoffError("Job abc exceeded cutoff of 60s"))
    assert verdict.category == CUTOFF_EXCEEDED
    assert verdict.retryable is False


def test_cutoff_error_is_not_confused_with_handler_timeout():
    verdict = classify_job_error(JobCutoffError("Job abc exceeded cutoff of 60s"))
    assert verdict.category != HANDLER_TIMEOUT


@pytest.mark.asyncio
async def test_processor_dead_letters_when_cutoff_already_expired(queue: QueueManager, monkeypatch):
    """A cutoff already in the past aborts the job before the handler runs."""
    monkeypatch.setattr("app.queue.processor.queue_manager", queue)

    job = _make_job(cutoff_seconds=0)
    queue._jobs[job.id] = job
    # cutoff_seconds == 0 means the deadline is the generation start instant;
    # by the time the handler is about to run it is already overdue.
    await queue.update_job(job.id, status=JobStatus.RUNNING)

    handler_ran = False

    async def slow_handler(_job: Job):
        nonlocal handler_ran
        handler_ran = True

    processor = JobProcessor()
    processor.register_handler(JobType.IMAGE_GENERATION, slow_handler)

    await processor._process_job(job)

    assert handler_ran is False
    assert job.status == JobStatus.DEAD
    assert (job.error or "").startswith("cutoff_exceeded:")


@pytest.mark.asyncio
async def test_processor_enforces_cutoff_deadline(queue: QueueManager, monkeypatch):
    """A handler that runs past the cutoff is aborted and dead-lettered."""
    monkeypatch.setattr("app.queue.processor.queue_manager", queue)

    job = _make_job(cutoff_seconds=1)
    queue._jobs[job.id] = job
    await queue.update_job(job.id, status=JobStatus.RUNNING)

    async def hanging_handler(_job: Job):
        # Sleep well past the 1-second cutoff; wait_for must abort it.
        import asyncio

        await asyncio.sleep(5)

    processor = JobProcessor()
    processor.register_handler(JobType.IMAGE_GENERATION, hanging_handler)

    await processor._process_job(job)

    assert job.status == JobStatus.DEAD
    assert (job.error or "").startswith("cutoff_exceeded:")
