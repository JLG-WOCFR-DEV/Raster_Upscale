from __future__ import annotations

import platform
import shutil


def network_isolation_backend() -> str | None:
    system = platform.system()
    if system == "Darwin" and shutil.which("sandbox-exec"):
        return "macos-sandbox-exec"
    if system == "Linux" and shutil.which("bwrap"):
        return "linux-bubblewrap"
    return None


def isolate_worker_command(command: list[str], *, network_access: str) -> tuple[list[str], str | None]:
    if network_access == "allow":
        return command, None
    backend = network_isolation_backend()
    if backend == "macos-sandbox-exec":
        profile = "(version 1)(allow default)(deny network*)"
        return ["sandbox-exec", "-p", profile, *command], backend
    if backend == "linux-bubblewrap":
        return [
            "bwrap",
            "--die-with-parent",
            "--unshare-net",
            "--bind",
            "/",
            "/",
            "--",
            *command,
        ], backend
    raise RuntimeError(
        "network_access: deny requires sandbox-exec on macOS or bubblewrap on Linux"
    )
