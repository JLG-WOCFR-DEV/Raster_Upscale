from __future__ import annotations

import math
import signal
import subprocess
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime, timezone  # Python 3.10 worker compatibility.
from pathlib import Path
from typing import Any

import psutil  # type: ignore[import-untyped]  # Runtime dependency has no bundled stubs.

from raster_upscale.runs.process_tree_memory import ProcessTreeMemorySampler
from raster_upscale.storage import write_json_atomic


class CampaignInterference(RuntimeError):
    def __init__(self, pids: list[int]) -> None:
        super().__init__(f"environnement perturbé : autre inférence du Lab active (PID {pids})")
        self.pids = pids


def macos_pressure_level() -> int:
    """The read-only sysctl returns dispatch masks: 1 normal, 2 warn, 4 critical.

    XNU kern_memorystatus_notify.c converts its internal 0/1/2/3 enum here;
    do not mistake internal value 3 for this sysctl's critical mask.
    """
    value = int(
        subprocess.check_output(
            ["/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
            text=True,
            timeout=2,
        ).strip()
    )
    if value not in (1, 2, 4):
        raise ValueError(f"unknown macOS pressure mask: {value}")
    return value


def _same_live_process(item: dict[str, Any]) -> psutil.Process | None:
    try:
        process = psutil.Process(item["pid"])
        if process.create_time() == item["created_at"] and process.status() != psutil.STATUS_ZOMBIE:
            return process
    except psutil.NoSuchProcess:
        return None
    return None


def _stop_owned_processes(
    process: subprocess.Popen[Any], observed: list[dict[str, Any]]
) -> list[int]:
    known = {(item["pid"], item["created_at"]): item for item in observed}
    if process.poll() is None:
        try:
            root = psutil.Process(process.pid)
            for candidate in [root, *root.children(recursive=True)]:
                known[(candidate.pid, candidate.create_time())] = {
                    "pid": candidate.pid,
                    "created_at": candidate.create_time(),
                }
        except psutil.NoSuchProcess:
            pass
    observed = list(known.values())
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
        with suppress(subprocess.TimeoutExpired):
            process.wait(timeout=2)
    # Include descendants observed before the owner exited and they were reparented.
    for item in reversed(observed):
        candidate = _same_live_process(item)
        if candidate is not None:
            with suppress(psutil.NoSuchProcess):
                candidate.terminate()
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=2)
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        survivors = [
            candidate for item in observed if (candidate := _same_live_process(item)) is not None
        ]
        if not survivors:
            return []
        for candidate in survivors:
            with suppress(psutil.NoSuchProcess):
                candidate.kill()
        threading.Event().wait(0.02)
    return [
        candidate.pid for item in observed if (candidate := _same_live_process(item)) is not None
    ]


def run_timed_process(
    *,
    argv: list[str],
    environment: dict[str, str],
    working_directory: Path,
    output_directory: Path,
    budget_seconds: float,
    rss_limit_bytes: int,
    pressure_reader: Callable[[], int] | None = None,
) -> dict[str, Any]:
    """Run one measurement, preserving partial journals and enforcing host budgets.

    No retries, no inference concurrency, no percentile calculation. Callers own
    campaign identity, preflight, ordering, and the decision to skip larger sizes.
    """
    if not math.isfinite(budget_seconds) or budget_seconds <= 0 or rss_limit_bytes <= 0:
        raise ValueError("campaign budgets must be positive and finite")
    if pressure_reader is not None and pressure_reader() == 4:
        raise RuntimeError("critical memory pressure before launch")
    output_directory.mkdir(parents=True, exist_ok=False)
    result: dict[str, Any] = {
        "schema_version": 1,
        "argv": argv,
        "budget_seconds": budget_seconds,
        "rss_limit_bytes": rss_limit_bytes,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),  # noqa: UP017
        "status": "running",
        "stop_reason": None,
        "pressure_samples": [],
        "memory": None,
        "memory_error": None,
        "exit_code": None,
    }
    receipt = output_directory / "process.json"
    write_json_atomic(receipt, result)
    started = time.monotonic()
    with (
        (output_directory / "stdout.log").open("w") as stdout,
        (output_directory / "stderr.log").open("w") as stderr,
    ):
        process = subprocess.Popen(
            argv,
            cwd=working_directory,
            env=environment,
            stdout=stdout,
            stderr=stderr,
            # Keep the measurement and its worker inside Portly's supervised group.
            # Our own timeout cleanup targets PID/creation-time identities only.
            start_new_session=False,
        )
        monitor: ProcessTreeMemorySampler | None = None
        try:
            monitor = ProcessTreeMemorySampler(
                process.pid, output_directory / "rss.jsonl", rss_limit_bytes=rss_limit_bytes
            )
            with monitor:
                next_pressure = started
                while process.poll() is None:
                    now = time.monotonic()
                    memory = monitor.snapshot()
                    if memory["observer_error"]:
                        result["stop_reason"] = "memory_observer_failed"
                    elif memory["rss_limit_reached"]:
                        result["stop_reason"] = "rss_above_80_percent_for_three_samples"
                    elif now - started >= budget_seconds:
                        result["stop_reason"] = "process_budget_exhausted"
                    if pressure_reader is not None and now >= next_pressure:
                        pressure = pressure_reader()
                        result["pressure_samples"].append(
                            {"elapsed_seconds": now - started, "dispatch_mask": pressure}
                        )
                        next_pressure = now + 1
                        if pressure == 4:
                            result["stop_reason"] = "critical_macos_memory_pressure"
                    if result["stop_reason"]:
                        result["stop_requested_after_seconds"] = time.monotonic() - started
                        write_json_atomic(receipt, result)
                        break
                    threading.Event().wait(0.02)
        except BaseException as exc:
            result["stop_reason"] = result["stop_reason"] or (
                "environment_perturbed"
                if isinstance(exc, CampaignInterference)
                else "observer_or_owner_interrupted"
            )
            if isinstance(exc, CampaignInterference):
                result["foreign_inference_pids"] = exc.pids
            result["memory_error"] = f"{type(exc).__name__}: {exc}"
            if not isinstance(exc, Exception):
                result["owner_interrupted"] = True
        finally:
            observed = monitor.snapshot()["observed_processes"] if monitor else []
            remaining = [
                item
                for item in observed
                if item["pid"] != process.pid and _same_live_process(item) is not None
            ]
            if remaining and process.poll() is not None and not result["stop_reason"]:
                result["stop_reason"] = "owned_descendants_left_running"
            if process.poll() is None or result["stop_reason"]:
                survivors = _stop_owned_processes(process, observed)
                result["surviving_owned_pids"] = survivors
            else:
                process.wait()
            result["exit_code"] = process.returncode
            result["memory"] = monitor.snapshot() if monitor else None
            result["wall_seconds_including_cleanup"] = time.monotonic() - started
            result["completed_at_utc"] = datetime.now(timezone.utc).isoformat()  # noqa: UP017
            result["status"] = (
                "stopped"
                if result["stop_reason"]
                else "succeeded"
                if process.returncode == 0
                else "failed"
            )
            write_json_atomic(receipt, result)
    if result.get("owner_interrupted"):
        raise KeyboardInterrupt("campaign owner interrupted; receipt preserved")
    return result
