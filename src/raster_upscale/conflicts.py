from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class ConflictError(ValueError):
    """Raised when a destination policy cannot be applied unambiguously."""


class ConflictPolicy(StrEnum):
    FAIL = "fail"
    SKIP = "skip"
    RENAME = "rename"
    OVERWRITE = "overwrite"


class ConflictAction(StrEnum):
    USE = "use"
    SKIP = "skip"
    RENAME = "rename"
    OVERWRITE = "overwrite"


@dataclass(frozen=True)
class ConflictResolution:
    requested: Path
    destination: Path
    policy: ConflictPolicy
    action: ConflictAction

    @property
    def skipped(self) -> bool:
        return self.action is ConflictAction.SKIP

    @property
    def overwrites(self) -> bool:
        return self.action is ConflictAction.OVERWRITE


def normalize_conflict_policy(
    policy: ConflictPolicy,
    *,
    legacy_overwrite: bool,
) -> ConflictPolicy:
    if not legacy_overwrite:
        return policy
    if policy not in {ConflictPolicy.FAIL, ConflictPolicy.OVERWRITE}:
        raise ConflictError(
            "--overwrite cannot be combined with --on-conflict "
            f"{policy.value}; choose one policy"
        )
    return ConflictPolicy.OVERWRITE


def resolve_destination(path: Path, *, policy: ConflictPolicy) -> ConflictResolution:
    requested = path.expanduser().absolute()
    occupied = requested.exists() or requested.is_symlink()
    if not occupied:
        return ConflictResolution(requested, requested, policy, ConflictAction.USE)
    if policy is ConflictPolicy.FAIL:
        raise ConflictError(f"Destination already exists: {requested}")
    if policy is ConflictPolicy.SKIP:
        return ConflictResolution(requested, requested, policy, ConflictAction.SKIP)
    if policy is ConflictPolicy.OVERWRITE:
        return ConflictResolution(requested, requested, policy, ConflictAction.OVERWRITE)
    destination = _next_available_name(requested)
    return ConflictResolution(requested, destination, policy, ConflictAction.RENAME)


def _next_available_name(path: Path) -> Path:
    suffix = "".join(path.suffixes)
    base = path.name.removesuffix(suffix) if suffix else path.name
    for index in range(2, 10_000):
        candidate = path.with_name(f"{base}-{index}{suffix}")
        if not candidate.exists() and not candidate.is_symlink():
            return candidate
    raise ConflictError(f"Could not allocate a conflict-free name beside {path}")
