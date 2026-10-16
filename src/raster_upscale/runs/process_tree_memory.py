from __future__ import annotations

import json
import math
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil  # type: ignore[import-untyped]  # Runtime dependency has no bundled stubs.


def process_tree_sample(root: psutil.Process, created_at: float) -> dict[str, Any]:
    """Sample RSS without treating vanished/inaccessible processes as zero usage."""
    errors: list[dict[str, Any]] = []
    processes: list[dict[str, Any]] = []
    candidates: list[psutil.Process] = []
    try:
        current_root = psutil.Process(root.pid)
        if current_root.create_time() != created_at:
            raise psutil.NoSuchProcess(root.pid, msg="root PID was reused")
        candidates = [current_root, *current_root.children(recursive=True)]
    except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
        errors.append({"pid": root.pid, "error": type(exc).__name__})
    for process in candidates:
        try:
            with process.oneshot():
                processes.append(
                    {
                        "pid": process.pid,
                        "ppid": process.ppid(),
                        "created_at": process.create_time(),
                        "rss_bytes": process.memory_info().rss,
                    }
                )
        except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
            errors.append({"pid": process.pid, "error": type(exc).__name__})
    return {
        "at_utc": datetime.now(timezone.utc).isoformat(),  # noqa: UP017
        "monotonic_seconds": time.monotonic(),
        "root_pid": root.pid,
        "processes": processes,
        "rss_sum_bytes": sum(process["rss_bytes"] for process in processes),
        "complete": not errors,
        "errors": errors,
    }


class ProcessTreeMemorySampler:
    """An external campaign observer, separate from the app's parent-only sampler.

    RSS includes shared pages more than once. It is sampled host process memory,
    not MLX allocation or a guaranteed absolute peak. Each JSONL line is fsynced.
    """

    def __init__(
        self,
        root_pid: int,
        path: Path,
        interval_seconds: float = 0.1,
        rss_limit_bytes: int | None = None,
    ) -> None:
        if not math.isfinite(interval_seconds) or interval_seconds <= 0:
            raise ValueError("memory sampling interval must be positive and finite")
        self.root = psutil.Process(root_pid)
        self.created_at = self.root.create_time()
        self.path = path
        self.interval = interval_seconds
        if rss_limit_bytes is not None and rss_limit_bytes <= 0:
            raise ValueError("RSS limit must be positive")
        self.rss_limit_bytes = rss_limit_bytes
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._latest: dict[str, Any] | None = None
        self._peak: int | None = None
        self._samples = 0
        self._incomplete = 0
        self._observer_error: str | None = None
        self._over_limit = 0
        self._limit_reached = False
        self._observed: dict[tuple[int, float], dict[str, Any]] = {}

    def __enter__(self) -> ProcessTreeMemorySampler:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive creation preserves earlier attempts instead of overwriting them.
        with self.path.open("x", encoding="utf-8"):
            pass
        self._sample_once()
        self._thread = threading.Thread(target=self._run, name="process-tree-rss", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=max(2.0, self.interval * 4))
            if self._thread.is_alive():
                self._observer_error = "memory sampler did not stop within its join budget"

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "interval_seconds": self.interval,
                "sample_count": self._samples,
                "incomplete_samples": self._incomplete,
                "peak_rss_sum_bytes": self._peak,
                "latest": self._latest,
                "observer_error": self._observer_error,
                "rss_limit_bytes": self.rss_limit_bytes,
                "rss_over_limit_consecutive": self._over_limit,
                "rss_limit_reached": self._limit_reached,
                "observed_processes": list(self._observed.values()),
                "definition": "Sampled sum of root and descendant RSS; shared pages may be counted multiple times; separate from MLX metrics.",
            }

    def _sample_once(self) -> None:
        sample = process_tree_sample(self.root, self.created_at)
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(sample, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        with self._lock:
            self._latest = sample
            self._samples += 1
            self._incomplete += not sample["complete"]
            if sample["processes"]:
                self._peak = max(self._peak or 0, sample["rss_sum_bytes"])
            self._over_limit = (
                self._over_limit + 1
                if self.rss_limit_bytes is not None
                and sample["rss_sum_bytes"] > self.rss_limit_bytes
                else 0
            )
            self._limit_reached |= self._over_limit >= 3
            for process in sample["processes"]:
                self._observed[(process["pid"], process["created_at"])] = process

    def _run(self) -> None:
        deadline = time.monotonic() + self.interval
        try:
            while not self._stop.wait(max(0.0, deadline - time.monotonic())):
                self._sample_once()
                deadline = max(deadline + self.interval, time.monotonic())
        except Exception as exc:
            with self._lock:
                self._observer_error = f"{type(exc).__name__}: {exc}"
