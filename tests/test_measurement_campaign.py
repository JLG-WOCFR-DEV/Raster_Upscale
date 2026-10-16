from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import psutil
import pytest

from raster_upscale.measurement.campaign import (
    CampaignInterference,
    macos_pressure_level,
    run_timed_process,
)


def _run(tmp_path: Path, code: str, **overrides: object) -> dict:
    options = dict(
        argv=[sys.executable, "-u", "-c", code],
        environment=dict(os.environ),
        working_directory=tmp_path,
        output_directory=tmp_path / "attempt",
        budget_seconds=3.0,
        rss_limit_bytes=1024**3,
    )
    options.update(overrides)
    return run_timed_process(**options)  # type: ignore[arg-type]


def test_campaign_records_success_without_estimating_percentiles(tmp_path: Path) -> None:
    result = _run(tmp_path, "import os, time; print(os.getpgrp()); time.sleep(0.2)")
    assert result["status"] == "succeeded"
    assert result["exit_code"] == 0
    assert result["stop_reason"] is None
    assert result["memory"]["sample_count"] >= 1
    assert (tmp_path / "attempt/stdout.log").read_text().strip() == str(os.getpgrp())
    assert "p95" not in json.dumps(result)


def test_campaign_enforces_a_wall_budget_and_keeps_partial_output(tmp_path: Path) -> None:
    result = _run(
        tmp_path,
        "import time; print('first sample already saved'); time.sleep(30)",
        budget_seconds=0.3,
    )
    assert result["status"] == "stopped"
    assert result["stop_reason"] == "process_budget_exhausted"
    assert result["stop_requested_after_seconds"] >= 0.3
    assert result["surviving_owned_pids"] == []
    assert "first sample already saved" in (tmp_path / "attempt/stdout.log").read_text()
    assert json.loads((tmp_path / "attempt/process.json").read_text())["status"] == "stopped"


def test_campaign_stops_after_three_sampled_rss_breaches(tmp_path: Path) -> None:
    result = _run(
        tmp_path,
        "import time; data=bytearray(16*1024*1024); time.sleep(30)",
        rss_limit_bytes=1024**2,
    )
    assert result["stop_reason"] == "rss_above_80_percent_for_three_samples"
    assert result["memory"]["rss_limit_reached"] is True
    assert result["memory"]["sample_count"] >= 3
    assert result["surviving_owned_pids"] == []


def test_campaign_stops_on_critical_pressure_and_preserves_readings(tmp_path: Path) -> None:
    levels = iter([1, 4])
    result = _run(tmp_path, "import time; time.sleep(30)", pressure_reader=lambda: next(levels))
    assert result["stop_reason"] == "critical_macos_memory_pressure"
    assert result["pressure_samples"][0]["dispatch_mask"] == 4


def test_campaign_refuses_critical_pressure_before_launch(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="critical memory pressure before launch"):
        _run(tmp_path, "raise AssertionError('must not run')", pressure_reader=lambda: 4)
    assert not (tmp_path / "attempt").exists()


def test_campaign_marks_foreign_inference_as_perturbed_and_stops_its_own_process(
    tmp_path: Path,
) -> None:
    calls = 0

    def observed() -> int:
        nonlocal calls
        calls += 1
        if calls > 1:
            raise CampaignInterference([987654])
        return 1

    result = _run(tmp_path, "import time; time.sleep(30)", pressure_reader=observed)
    assert result["status"] == "stopped"
    assert result["stop_reason"] == "environment_perturbed"
    assert result["foreign_inference_pids"] == [987654]
    assert result["surviving_owned_pids"] == []


def test_campaign_timeout_stops_its_known_descendant_after_owner_exit(tmp_path: Path) -> None:
    code = """
import subprocess, sys, time
from pathlib import Path
child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
Path('child.pid').write_text(str(child.pid))
time.sleep(30)
"""
    result = _run(tmp_path, code, budget_seconds=0.4)
    child_pid = int((tmp_path / "child.pid").read_text())
    assert result["stop_reason"] == "process_budget_exhausted"
    assert result["surviving_owned_pids"] == []
    try:
        child = psutil.Process(child_pid)
        assert child.status() == psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        pass


def test_campaign_stops_on_observer_failure_instead_of_claiming_a_zero_peak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failed(self: object) -> None:
        raise OSError("controlled RSS journal failure")

    monkeypatch.setattr(
        "raster_upscale.runs.process_tree_memory.ProcessTreeMemorySampler._sample_once", failed
    )
    result = _run(tmp_path, "import time; time.sleep(30)")
    assert result["status"] == "stopped"
    assert "controlled RSS journal failure" in result["memory_error"]
    assert result["memory"]["peak_rss_sum_bytes"] is None
    assert result["surviving_owned_pids"] == []


def test_pressure_sysctl_uses_dispatch_values_not_internal_enum(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("subprocess.check_output", lambda *args, **kwargs: "4\n")
    assert macos_pressure_level() == 4
    monkeypatch.setattr("subprocess.check_output", lambda *args, **kwargs: "3\n")
    with pytest.raises(ValueError, match="unknown macOS pressure mask"):
        macos_pressure_level()
