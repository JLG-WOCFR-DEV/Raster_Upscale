from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from PIL import Image

from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import JobJournal, JobJournalError, load_job_journal
from raster_upscale.jobs.schema import JobState
from raster_upscale.planning import build_run_plan
from raster_upscale.runs.orchestrator import RunOrchestrator


class Clock:
    def __init__(self) -> None:
        self.value = datetime(2026, 8, 11, tzinfo=UTC)

    def __call__(self) -> datetime:
        current = self.value
        self.value += timedelta(seconds=1)
        return current


def _fingerprint(tmp_path: Path, *, seed: int = 42):
    source = tmp_path / "source.png"
    if not source.exists():
        Image.new("RGB", (5, 4), (1, 2, 3)).save(source)
    plan = build_run_plan(
        model_id="lanczos",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=2.0,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=seed,
        parameters={},
        model_path=None,
        reference_path=None,
    )
    return build_job_fingerprint(plan)


def test_fingerprint_is_verifiable_portable_and_sensitive_to_execution(tmp_path: Path) -> None:
    first = _fingerprint(tmp_path, seed=42)
    same = _fingerprint(tmp_path, seed=42)
    changed = _fingerprint(tmp_path, seed=43)

    assert first == same
    assert first.value != changed.value
    assert first.protocol_versions["run_record"] == 4
    assert first.protocol_versions["worker_protocol"] is None
    serialized = json.dumps(first.model_dump(mode="json"))
    assert str(tmp_path) not in serialized

    tampered = first.model_dump(mode="json")
    tampered["identity"]["seed"] = 99
    with pytest.raises(ValueError, match="fingerprint"):
        type(first).model_validate(tampered)


def test_job_journal_records_attempts_recovery_and_retry(tmp_path: Path) -> None:
    path = tmp_path / "job.json"
    journal = JobJournal.create(path, _fingerprint(tmp_path), clock=Clock())

    journal.start()
    journal.recover_running_as_interrupted()
    journal.start(reason="explicit retry")
    journal.partial({"succeeded": 1, "failed": 1})

    record = load_job_journal(path)
    assert record.state is JobState.PARTIAL
    assert [attempt.state for attempt in record.attempts] == [
        JobState.INTERRUPTED,
        JobState.PARTIAL,
    ]
    assert [transition.sequence for transition in record.transitions] == list(range(5))
    assert record.transitions[2].details == {"recovered": True}


def test_job_resume_recovers_running_and_requires_exact_fingerprint(tmp_path: Path) -> None:
    path = tmp_path / "resume-job.json"
    fingerprint = _fingerprint(tmp_path, seed=42)
    journal = JobJournal.create(path, fingerprint)
    journal.start()

    resumed = JobJournal.open(path)
    resumed.resume(fingerprint)
    assert resumed.record.state is JobState.RUNNING
    assert [attempt.state for attempt in resumed.record.attempts] == [
        JobState.INTERRUPTED,
        JobState.RUNNING,
    ]
    assert resumed.record.transitions[-2].details == {"recovered": True}

    resumed.interrupt()
    with pytest.raises(JobJournalError, match="fingerprint differs"):
        resumed.resume(_fingerprint(tmp_path, seed=43))


def test_job_resume_refuses_terminal_states(tmp_path: Path) -> None:
    path = tmp_path / "terminal-job.json"
    fingerprint = _fingerprint(tmp_path)
    journal = JobJournal.create(path, fingerprint)
    journal.start()
    journal.succeed({"run_id": "done"})

    with pytest.raises(JobJournalError, match="cannot be resumed"):
        journal.resume(fingerprint)


def test_job_failure_before_first_attempt_preserves_structured_error(tmp_path: Path) -> None:
    path = tmp_path / "job.json"
    journal = JobJournal.create(path, _fingerprint(tmp_path))

    journal.fail(ValueError("invalid execution setup"), code="job.configuration")

    record = load_job_journal(path)
    assert record.state is JobState.FAILED
    assert record.attempts == []
    assert record.transitions[-1].error is not None
    assert record.transitions[-1].error.code == "job.configuration"


def test_job_journal_rejects_stale_writer_invalid_transition_and_future_schema(
    tmp_path: Path,
) -> None:
    path = tmp_path / "job.json"
    first = JobJournal.create(path, _fingerprint(tmp_path))
    stale = JobJournal.open(path)
    first.start()

    with pytest.raises(JobJournalError, match="stale"):
        stale.start()
    with pytest.raises(JobJournalError, match="running->running"):
        first.start()

    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["schema_version"] = 2
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(JobJournalError, match="unsupported job-journal"):
        load_job_journal(path)

    payload.pop("schema_version")
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(JobJournalError, match="schema_version must be an integer"):
        load_job_journal(path)


def test_job_transition_write_failure_preserves_previous_revision(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "job.json"
    journal = JobJournal.create(path, _fingerprint(tmp_path))

    def fail_write(_path, _payload) -> None:
        raise OSError("synthetic journal crash")

    monkeypatch.setattr("raster_upscale.jobs.journal.write_json_atomic", fail_write)
    with pytest.raises(OSError, match="synthetic journal crash"):
        journal.start()

    assert load_job_journal(path).state is JobState.PLANNED
    assert journal.record.state is JobState.PLANNED


def test_job_transition_accepts_complete_revision_visible_after_publish_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "job.json"
    journal = JobJournal.create(path, _fingerprint(tmp_path))

    def publish_then_fail(destination, payload) -> None:
        destination.write_text(json.dumps(payload), encoding="utf-8")
        raise OSError("synthetic parent fsync crash")

    monkeypatch.setattr(
        "raster_upscale.jobs.journal.write_json_atomic", publish_then_fail
    )
    record = journal.start()

    assert record.state is JobState.RUNNING
    assert load_job_journal(path).revision == 1


def test_run_rejects_job_fingerprint_from_a_different_preflight(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (5, 4), (1, 2, 3)).save(source)
    fingerprint = _fingerprint(tmp_path, seed=42)

    with pytest.raises(ValueError, match="does not match preflight_plan_hash"):
        RunOrchestrator().run(
            model_id="lanczos",
            source_path=source,
            output_root=tmp_path / "runs",
            scale=2.0,
            target_width=None,
            target_height=None,
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            context={"preflight_plan_hash": "f" * 64},
            generate_report=False,
            job_fingerprint=fingerprint,
        )

    assert not (tmp_path / "runs").exists()


def test_run_interruption_publishes_resumable_journal_and_evidence(tmp_path: Path) -> None:
    source = tmp_path / "cancel-source.png"
    Image.new("RGB", (5, 4), (1, 2, 3)).save(source)
    plan = build_run_plan(
        model_id="lanczos",
        source_path=source,
        output_root=tmp_path / "cancel-runs",
        scale=2.0,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        reference_path=None,
    )
    cancellation = CancellationToken()

    def cancel_after_prepare(update) -> None:
        if update.phase == "prepare" and update.current == 1:
            cancellation.cancel("fixture stop", source="test")

    with pytest.raises(JobInterrupted, match="fixture stop") as raised:
        RunOrchestrator().run(
            model_id="lanczos",
            source_path=source,
            output_root=tmp_path / "cancel-runs",
            scale=2.0,
            target_width=None,
            target_height=None,
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            context={"preflight_plan_hash": plan.plan_hash},
            generate_report=False,
            job_fingerprint=build_job_fingerprint(plan),
            progress=cancel_after_prepare,
            cancellation=cancellation,
        )

    run_directory = Path(raised.value.details["run_directory"])
    journal = load_job_journal(run_directory / "job.json")
    run = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    assert journal.state is JobState.INTERRUPTED
    assert journal.transitions[-1].details["source"] == "test"
    assert run["status"] == "failed"
    assert run["error"]["type"] == "JobInterrupted"
    assert run["error"]["traceback_path"] is None
