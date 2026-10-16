"""Bail partagé pendant toute la vie d’un worker installé et géré."""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def managed_worker_lease() -> Iterator[None]:
    # Resolve only the binary's own location, never an environment-provided
    # arbitrary root. External and development interpreters stay independent.
    executable = Path(sys.executable).resolve()
    try:
        instance = executable.parents[2]
        root = instance.parents[1]
    except IndexError:
        yield
        return
    if (
        not re.fullmatch(r"seedvr2-[0-9a-f]{32}", instance.name)
        or instance.parent.name != "instances"
        or executable.relative_to(instance).as_posix() != "python/bin/python3.12"
    ):
        yield
        return
    import fcntl

    from raster_upscale.runtimes.seedvr2 import RuntimeInstallError, status

    descriptor = os.open(root / "operation.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeInstallError(
                "installation ou retrait SeedVR2 en cours ; réessaie après sa fin"
            ) from error
        selected = status(root)
        if not selected["runtime_ready"] or selected["instance_id"] != instance.name:
            raise RuntimeInstallError(
                "runtime géré inactif ou modifié ; relancer le traitement depuis l’app"
            )
        yield
    finally:
        os.close(descriptor)
