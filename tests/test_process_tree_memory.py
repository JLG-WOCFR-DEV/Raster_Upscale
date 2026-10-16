from __future__ import annotations

import json
import os
import selectors
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import pytest

from raster_upscale.runs.process_tree_memory import (
    ProcessTreeMemorySampler,
    process_tree_sample,
)


def test_process_tree_sampler_observes_a_known_allocating_descendant(tmp_path: Path) -> None:
    code = """
import subprocess, sys
child = subprocess.Popen([sys.executable, '-u', '-c',
    'import time; data=bytearray(24*1024*1024); print("ready", flush=True); time.sleep(30)'],
    stdout=subprocess.PIPE, text=True)
try:
    assert child.stdout.readline().strip() == 'ready'
    print(child.pid, flush=True)
    sys.stdin.readline()
finally:
    child.terminate()
    child.wait(timeout=5)
"""
    process = subprocess.Popen(
        [sys.executable, "-u", "-c", code],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        assert process.stdout is not None
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            assert selector.select(timeout=10), "known allocation did not become ready"
            child_pid = int(process.stdout.readline())
        path = tmp_path / "rss.jsonl"
        with ProcessTreeMemorySampler(process.pid, path) as monitor:
            deadline = time.monotonic() + 3
            while monitor.snapshot()["sample_count"] < 2 and time.monotonic() < deadline:
                threading.Event().wait(0.02)
            result = monitor.snapshot()
            assert result["sample_count"] >= 2
            assert result["observer_error"] is None
            assert result["peak_rss_sum_bytes"] >= 24 * 1024**2
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        known = next(item for item in rows[0]["processes"] if item["pid"] == child_pid)
        assert known["ppid"] == process.pid
        assert known["rss_bytes"] >= 24 * 1024**2
        assert rows[0]["root_pid"] == process.pid
        assert rows[0]["complete"] is True
        assert all(
            row["rss_sum_bytes"] == sum(item["rss_bytes"] for item in row["processes"])
            for row in rows
        )
        assert process.stdin is not None
        process.stdin.write("\n")
        process.stdin.flush()
        assert process.wait(timeout=5) == 0
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)


def test_missing_or_reused_root_is_explicitly_incomplete() -> None:
    root = psutil.Process(os.getpid())
    sample = process_tree_sample(root, -1)
    assert sample["complete"] is False
    assert sample["processes"] == []
    assert sample["errors"] == [{"pid": root.pid, "error": "NoSuchProcess"}]


def test_inaccessible_tree_is_not_reported_as_a_complete_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = psutil.Process(os.getpid())

    def denied(self: psutil.Process, recursive: bool = False) -> list[psutil.Process]:
        raise psutil.AccessDenied(self.pid)

    monkeypatch.setattr(psutil.Process, "children", denied)
    sample = process_tree_sample(root, root.create_time())
    assert sample["complete"] is False
    assert sample["errors"] == [{"pid": root.pid, "error": "AccessDenied"}]


@pytest.mark.parametrize("interval", [0, -1, float("nan"), float("inf")])
def test_process_tree_sampler_rejects_invalid_intervals(tmp_path: Path, interval: float) -> None:
    with pytest.raises(ValueError, match="positive and finite"):
        ProcessTreeMemorySampler(os.getpid(), tmp_path / "rss.jsonl", interval)


def test_process_tree_sampler_never_overwrites_an_earlier_attempt(tmp_path: Path) -> None:
    path = tmp_path / "rss.jsonl"
    path.write_text("previous attempt\n")
    with pytest.raises(FileExistsError), ProcessTreeMemorySampler(os.getpid(), path):
        pass
    assert path.read_text() == "previous attempt\n"


def test_rss_guard_requires_three_consecutive_samples_and_latches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    values = iter([110, 110, 90, 110, 110, 110, 50])

    def sampled(root: psutil.Process, created: float) -> dict:
        rss = next(values)
        return {
            "processes": [{"pid": root.pid, "created_at": created, "rss_bytes": rss}],
            "rss_sum_bytes": rss,
            "complete": True,
        }

    monkeypatch.setattr("raster_upscale.runs.process_tree_memory.process_tree_sample", sampled)
    monitor = ProcessTreeMemorySampler(os.getpid(), tmp_path / "rss.jsonl", rss_limit_bytes=100)
    for _ in range(5):
        monitor._sample_once()
        assert monitor.snapshot()["rss_limit_reached"] is False
    monitor._sample_once()
    assert monitor.snapshot()["rss_limit_reached"] is True
    monitor._sample_once()
    assert monitor.snapshot()["rss_limit_reached"] is True
