from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass

import psutil


@dataclass(frozen=True)
class MemorySample:
    start_mb: float
    peak_mb: float
    end_mb: float


class MemorySampler:
    def __init__(self, interval_seconds: float = 0.025) -> None:
        self._interval = interval_seconds
        self._process = psutil.Process(os.getpid())
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._start = self._rss_mb()
        self._peak = self._start

    def __enter__(self) -> MemorySampler:
        self._thread = threading.Thread(target=self._sample, name="memory-sampler", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=max(0.25, self._interval * 4))
        self._peak = max(self._peak, self._rss_mb())

    def result(self) -> MemorySample:
        end = self._rss_mb()
        return MemorySample(start_mb=self._start, peak_mb=max(self._peak, end), end_mb=end)

    def _sample(self) -> None:
        while not self._stop.is_set():
            self._peak = max(self._peak, self._rss_mb())
            time.sleep(self._interval)

    def _rss_mb(self) -> float:
        return self._process.memory_info().rss / (1024 * 1024)
