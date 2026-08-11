from __future__ import annotations

import json
import pickletools
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, BinaryIO

from raster_upscale.image.io import sha256_file
from raster_upscale.manifests.schema import AdapterKind, ArtifactSpec, ModelManifest

_PICKLE_SUFFIXES = frozenset({".ckpt", ".pkl", ".pt", ".pth"})
_MAX_SCANNER_PAYLOAD_BYTES = 64 * 1024 * 1024
_MAX_SAFETENSORS_HEADER_BYTES = 100 * 1024 * 1024


class ModelSecurityError(RuntimeError):
    """Raised before a checkpoint crosses a deserialization boundary."""


@dataclass(frozen=True)
class ArtifactSecurityAssessment:
    schema_version: int
    serialization: str
    risk: str
    scanner: str
    scan_status: str
    findings: tuple[str, ...]
    sha256: str
    size_bytes: int
    expected_sha256: str | None
    expected_size_bytes: int | None
    integrity_status: str
    network_access: str
    isolation_backend: str | None
    trust_decision: str

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["findings"] = list(self.findings)
        return payload


def assess_model_artifact(
    path: Path,
    manifest: ModelManifest,
    *,
    isolation_backend: str | None = None,
    artifact: ArtifactSpec | None = None,
) -> ArtifactSecurityAssessment:
    """Hash, size-check and statically inspect a model before any model loader sees it."""

    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise ModelSecurityError(f"Model checkpoint does not exist: {resolved}")
    artifact = artifact or manifest.checkpoint
    serialization = _serialization_for(resolved, artifact)
    actual_size = resolved.stat().st_size
    actual_hash = sha256_file(resolved)
    expected_hash = artifact.sha256.lower() if artifact and artifact.sha256 else None
    expected_size = artifact.size_bytes if artifact else None
    if expected_size is not None and actual_size != expected_size:
        raise ModelSecurityError(
            f"Checkpoint size for '{manifest.id}' does not match its pinned manifest: "
            f"expected {expected_size}, got {actual_size}"
        )
    if expected_hash is not None and actual_hash != expected_hash:
        raise ModelSecurityError(
            f"Checkpoint hash for '{manifest.id}' does not match its pinned manifest: "
            f"expected {expected_hash}, got {actual_hash}"
        )

    if serialization == "safetensors":
        findings = _scan_safetensors(resolved)
        return ArtifactSecurityAssessment(
            schema_version=1,
            serialization=serialization,
            risk="data-only",
            scanner="safetensors-header-v1",
            scan_status="passed",
            findings=findings,
            sha256=actual_hash,
            size_bytes=actual_size,
            expected_sha256=expected_hash,
            expected_size_bytes=expected_size,
            integrity_status="pinned" if expected_hash else "computed-unpinned",
            network_access="not-applicable",
            isolation_backend=None,
            trust_decision="preferred",
        )

    if serialization == "pickle":
        findings = _scan_pickle_container(resolved)
        worker = manifest.external_worker
        if manifest.adapter is not AdapterKind.EXTERNAL or worker is None:
            raise ModelSecurityError(
                f"Unsafe serialized checkpoint '{resolved.suffix}' is refused in the "
                "application process; convert it to safetensors or use a quarantined worker"
            )
        if not expected_hash or expected_size is None:
            raise ModelSecurityError(
                f"Unsafe serialized checkpoint for '{manifest.id}' requires both sha256 and "
                "size_bytes in its manifest before loading"
            )
        if worker.network_access != "deny":
            raise ModelSecurityError(
                f"Unsafe serialized checkpoint for '{manifest.id}' requires a worker with "
                "network_access: deny"
            )
        if isolation_backend is None:
            raise ModelSecurityError(
                f"Unsafe serialized checkpoint for '{manifest.id}' requires an available "
                "OS network-isolation backend"
            )
        return ArtifactSecurityAssessment(
            schema_version=1,
            serialization=serialization,
            risk="executable-deserialization",
            scanner="pickle-opcode-inventory-v1",
            scan_status="passed",
            findings=findings,
            sha256=actual_hash,
            size_bytes=actual_size,
            expected_sha256=expected_hash,
            expected_size_bytes=expected_size,
            integrity_status="pinned",
            network_access="denied",
            isolation_backend=isolation_backend,
            trust_decision="quarantined",
        )

    raise ModelSecurityError(
        f"Unsupported model serialization for '{resolved.name}'; use a safetensors artifact "
        "or declare a pinned pickle checkpoint for a quarantined external worker"
    )


def scan_safetensors_file(path: Path) -> tuple[str, ...]:
    """Public scanner used by the managed cache before installation."""

    return _scan_safetensors(path)


def _serialization_for(path: Path, artifact: ArtifactSpec | None) -> str:
    inferred = "safetensors" if path.suffix.lower() == ".safetensors" else (
        "pickle" if path.suffix.lower() in _PICKLE_SUFFIXES else "other"
    )
    declared = artifact.serialization if artifact else None
    if declared and declared != inferred:
        raise ModelSecurityError(
            f"Declared serialization {declared!r} does not match checkpoint {path.name!r} "
            f"({inferred!r})"
        )
    return declared or inferred


def _scan_safetensors(path: Path) -> tuple[str, ...]:
    size = path.stat().st_size
    if size < 10:
        raise ModelSecurityError("Invalid safetensors file: missing header")
    with path.open("rb") as stream:
        header_size = int.from_bytes(stream.read(8), byteorder="little", signed=False)
        if header_size < 2 or header_size > _MAX_SAFETENSORS_HEADER_BYTES:
            raise ModelSecurityError(
                f"Invalid safetensors header length: {header_size} bytes"
            )
        if 8 + header_size > size:
            raise ModelSecurityError("Invalid safetensors file: truncated header")
        try:
            header = json.loads(stream.read(header_size))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ModelSecurityError(f"Invalid safetensors JSON header: {exc}") from exc
    if not isinstance(header, dict):
        raise ModelSecurityError("Invalid safetensors header: expected a JSON object")
    tensor_count = sum(name != "__metadata__" for name in header)
    return (f"tensor_count={tensor_count}", f"header_bytes={header_size}")


def _scan_pickle_container(path: Path) -> tuple[str, ...]:
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                candidates = [name for name in archive.namelist() if name.endswith("data.pkl")]
                if len(candidates) != 1:
                    raise ModelSecurityError(
                        "Torch checkpoint scanner expected exactly one data.pkl member"
                    )
                info = archive.getinfo(candidates[0])
                if info.file_size > _MAX_SCANNER_PAYLOAD_BYTES:
                    raise ModelSecurityError("Pickle metadata exceeds the scanner size limit")
                with archive.open(info) as stream:
                    return _inventory_pickle(stream)
        if path.stat().st_size > _MAX_SCANNER_PAYLOAD_BYTES:
            raise ModelSecurityError("Pickle payload exceeds the scanner size limit")
        with path.open("rb") as stream:
            return _inventory_pickle(stream)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        raise ModelSecurityError(f"Could not scan pickle checkpoint: {exc}") from exc


def _inventory_pickle(stream: BinaryIO) -> tuple[str, ...]:
    globals_seen: set[str] = set()
    opcode_count = 0
    try:
        for opcode, argument, _position in pickletools.genops(stream):
            opcode_count += 1
            if opcode.name in {"GLOBAL", "STACK_GLOBAL"}:
                globals_seen.add(str(argument or "<stack-global>"))
    except ValueError as exc:
        raise ModelSecurityError(f"Invalid pickle stream: {exc}") from exc
    findings = [f"opcode_count={opcode_count}", f"global_count={len(globals_seen)}"]
    findings.extend(f"global={name}" for name in sorted(globals_seen)[:32])
    return tuple(findings)
