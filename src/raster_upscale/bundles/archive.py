from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import uuid
import zipfile
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from raster_upscale import __version__
from raster_upscale.benchmark.schema import BenchmarkSessionRecord, CaseBenchmarkStatus
from raster_upscale.bundles.schema import (
    BundleFileRecord,
    EvidenceBundleManifest,
    SessionAuditRecord,
)
from raster_upscale.image.io import sha256_file
from raster_upscale.runs.schema import RunRecord, RunStatus
from raster_upscale.storage import publish_file_atomic


class BundleError(ValueError):
    """Raised when a benchmark evidence bundle is invalid or unsafe."""


_WINDOWS_ABSOLUTE = re.compile(r"^[A-Za-z]:[\\/]")
_QUOTED_ABSOLUTE_PATH = re.compile(
    r"(?P<quote>[\"'])(?P<path>(?:[A-Za-z]:[\\/]|/)[^\"'\r\n]+)(?P=quote)"
)
_UNQUOTED_ABSOLUTE_PATH = re.compile(
    r"(?<![A-Za-z0-9:/\\])(?P<path>(?:[A-Za-z]:[\\/]|/)[^\s\"'<>]+)"
)

# Hard limits for untrusted evidence ZIPs (zip-bomb / memory-exhaustion mitigation).
DEFAULT_MAX_MEMBER_BYTES = 512 * 1024 * 1024  # 512 MiB per file
DEFAULT_MAX_TOTAL_UNCOMPRESSED_BYTES = 4 * 1024 * 1024 * 1024  # 4 GiB total
DEFAULT_MAX_MEMBER_COUNT = 50_000
_HASH_CHUNK_SIZE = 1024 * 1024


def audit_benchmark_session(session_directory: Path) -> SessionAuditRecord:
    root = session_directory.resolve()
    audit = SessionAuditRecord()
    session_path = root / "session.json"
    if not session_path.is_file():
        audit.errors.append(f"Missing session.json in {root}")
        return audit
    try:
        session = BenchmarkSessionRecord.model_validate_json(
            session_path.read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        audit.errors.append(f"Invalid session.json: {exc}")
        return audit
    audit.session_id = session.session_id
    if not session.completed_at:
        audit.errors.append("Benchmark session has no completed_at timestamp")

    for result in session.results:
        if result.status is CaseBenchmarkStatus.FAILED:
            audit.failed_runs += 1
            audit.warnings.append(f"Case {result.case_id} failed: {result.error or 'unknown error'}")
            continue
        audit.successful_runs += 1
        if not result.run_directory:
            audit.errors.append(f"Successful case {result.case_id} has no run_directory")
            continue
        try:
            run_directory = _safe_child(root, result.run_directory)
        except BundleError as exc:
            audit.errors.append(str(exc))
            continue
        run_path = run_directory / "run.json"
        if not run_path.is_file():
            audit.errors.append(f"Missing run.json for case {result.case_id}")
            continue
        try:
            run = RunRecord.model_validate_json(run_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            audit.errors.append(f"Invalid run.json for case {result.case_id}: {exc}")
            continue
        if run.status is not RunStatus.SUCCEEDED:
            audit.errors.append(f"Run {run.run_id} is not marked succeeded")
        if result.run_id and run.run_id != result.run_id:
            audit.errors.append(f"Run id mismatch for case {result.case_id}")
        if run.request.model_id != session.model_id:
            audit.errors.append(f"Model id mismatch for run {run.run_id}")
        for artifact_name, relative in run.artifacts.items():
            try:
                artifact = _safe_child(run_directory, relative)
            except BundleError as exc:
                audit.errors.append(f"Run {run.run_id} artifact {artifact_name}: {exc}")
                continue
            audit.checked_artifacts += 1
            if not artifact.is_file():
                audit.errors.append(
                    f"Run {run.run_id} missing artifact {artifact_name}: {relative}"
                )
        _verify_recorded_image_hash(
            audit,
            run_directory,
            run,
            record_section=run.input,
            metadata_key="normalized",
            artifact_key="input_normalized",
            label="input",
        )
        _verify_recorded_image_hash(
            audit,
            run_directory,
            run,
            record_section=run.reference,
            metadata_key="normalized",
            artifact_key="reference_normalized",
            label="reference",
        )
        _verify_recorded_image_hash(
            audit,
            run_directory,
            run,
            record_section=run.output,
            metadata_key=None,
            artifact_key="output",
            label="output",
        )
    return audit


def _collect_declared_session_files(
    root: Path,
    *,
    allow_incomplete: bool = False,
) -> list[PurePosixPath]:
    session_path = root / "session.json"
    _assert_regular_source_file(root, session_path)
    try:
        session = BenchmarkSessionRecord.model_validate_json(
            session_path.read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        raise BundleError(f"Invalid declared session record {session_path}: {exc}") from exc
    declared: set[PurePosixPath] = set()

    def include(relative: str, *, required: bool = True) -> Path | None:
        normalized = relative.replace("\\", "/")
        _validate_archive_name(normalized)
        rel = PurePosixPath(normalized)
        candidate = root.joinpath(*rel.parts)
        if not candidate.exists() and not candidate.is_symlink():
            if allow_incomplete or not required:
                return None
            raise BundleError(f"Declared session file does not exist: {normalized}")
        _assert_regular_source_file(root, candidate)
        declared.add(rel)
        return candidate

    include("session.json")
    for relative in session.artifacts.values():
        include(relative)

    for result in session.results:
        if not result.run_directory:
            continue
        run_prefix = result.run_directory.replace("\\", "/").rstrip("/")
        run_path = include(f"{run_prefix}/run.json")
        if run_path is None:
            continue
        try:
            run = RunRecord.model_validate_json(run_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            if allow_incomplete:
                continue
            raise BundleError(f"Invalid declared run record {run_path}: {exc}") from exc
        for relative in run.artifacts.values():
            include(f"{run_prefix}/{relative}")
        # 0.5 run records predate declaration of this immutable snapshot.
        include(f"{run_prefix}/model-manifest.yaml", required=False)

    for relative in (
        "model-session/worker-session/load-command.json",
        "model-session/worker-session/stdout.txt",
        "model-session/worker-session/stdout.txt.1",
        "model-session/worker-session/stderr.txt",
        "model-session/worker-session/stderr.txt.1",
    ):
        include(relative, required=False)
    return sorted(declared, key=lambda item: item.as_posix())


def _assert_regular_source_file(root: Path, path: Path) -> None:
    try:
        relative = path.relative_to(root)
    except ValueError as exc:
        raise BundleError(f"Source file escapes session directory: {path}") from exc
    current = root
    for index, part in enumerate(relative.parts):
        current = current / part
        try:
            mode = current.lstat().st_mode
        except OSError as exc:
            raise BundleError(f"Could not inspect declared source file {current}: {exc}") from exc
        if stat.S_ISLNK(mode):
            raise BundleError(f"Declared source path contains a symlink: {current}")
        if index < len(relative.parts) - 1 and not stat.S_ISDIR(mode):
            raise BundleError(f"Declared source parent is not a directory: {current}")
    if not stat.S_ISREG(path.lstat().st_mode):
        raise BundleError(f"Declared source is not a regular file: {path}")


def _copy_declared_session_files(
    source: Path,
    destination: Path,
    declared: list[PurePosixPath],
) -> None:
    destination.mkdir(parents=True, exist_ok=False)
    for relative in declared:
        source_path = source.joinpath(*relative.parts)
        _assert_regular_source_file(source, source_path)
        target = destination.joinpath(*relative.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_path, target, follow_symlinks=False)


def create_session_bundle(
    *,
    session_directory: Path,
    output_path: Path,
    redact_structured_paths: bool = True,
    allow_incomplete: bool = False,
    overwrite: bool = False,
) -> tuple[EvidenceBundleManifest, Path]:
    requested_source = session_directory.expanduser()
    if requested_source.is_symlink():
        raise BundleError(f"Session directory must not be a symlink: {requested_source}")
    source = requested_source.resolve()
    declared_files = _collect_declared_session_files(
        source,
        allow_incomplete=allow_incomplete,
    )
    audit = audit_benchmark_session(source)
    if audit.errors and not allow_incomplete:
        raise BundleError("Session audit failed:\n" + "\n".join(audit.errors))
    if audit.session_id is None:
        raise BundleError("Session id could not be determined")

    destination = output_path.expanduser().absolute()
    if destination.suffix.lower() != ".zip":
        destination = destination.with_suffix(".zip")
    if destination.is_symlink():
        raise BundleError(f"Bundle destination must not be a symlink: {destination}")
    if destination.exists() and not overwrite:
        raise BundleError(f"Bundle already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="raster-upscale-bundle-") as temporary:
        staging_root = Path(temporary)
        staged_session = staging_root / "session"
        _copy_declared_session_files(source, staged_session, declared_files)
        _remove_model_weights(staged_session)
        if redact_structured_paths:
            _redact_structured_files(staged_session)

        file_records = [
            BundleFileRecord(
                path=path.relative_to(staging_root).as_posix(),
                size_bytes=path.stat().st_size,
                sha256=sha256_file(path),
                role=_classify_file(path),
            )
            for path in sorted(staged_session.rglob("*"))
            if path.is_file()
        ]
        manifest = EvidenceBundleManifest(
            bundle_id=_make_bundle_id(),
            created_at=datetime.now(UTC),
            raster_upscale_version=__version__,
            session_id=audit.session_id,
            structured_paths_redacted=redact_structured_paths,
            redaction_scope=(
                "Absolute filesystem paths in JSON, JSONL, YAML and YML values were replaced. "
                "Free-form logs may still contain local paths."
                if redact_structured_paths
                else "No path redaction was applied."
            ),
            audit=audit,
            files=file_records,
        )
        manifest_bytes = json.dumps(
            manifest.model_dump(mode="json"), indent=2, ensure_ascii=False
        ).encode("utf-8")
        descriptor, temporary_name = tempfile.mkstemp(
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".part",
        )
        os.close(descriptor)
        temporary_archive = Path(temporary_name)
        try:
            with zipfile.ZipFile(
                temporary_archive,
                mode="w",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=6,
            ) as archive:
                archive.writestr("bundle-manifest.json", manifest_bytes)
                for record in file_records:
                    archive.write(staging_root / record.path, arcname=record.path)
            verify_session_bundle(temporary_archive)
            if destination.exists() and not overwrite:
                raise BundleError(f"Bundle already exists: {destination}")
            publish_file_atomic(temporary_archive, destination)
        finally:
            temporary_archive.unlink(missing_ok=True)
    return manifest, destination


def verify_session_bundle(
    path: Path,
    *,
    max_member_bytes: int = DEFAULT_MAX_MEMBER_BYTES,
    max_total_uncompressed_bytes: int = DEFAULT_MAX_TOTAL_UNCOMPRESSED_BYTES,
    max_member_count: int = DEFAULT_MAX_MEMBER_COUNT,
) -> EvidenceBundleManifest:
    archive_path = path.resolve()
    if not archive_path.is_file():
        raise BundleError(f"Bundle does not exist: {archive_path}")
    try:
        with zipfile.ZipFile(archive_path, "r") as archive:
            members = archive.infolist()
            names = [member.filename for member in members]
            if len(names) > max_member_count:
                raise BundleError(
                    f"Bundle has too many members ({len(names)} > {max_member_count})"
                )
            if len(names) != len(set(names)):
                raise BundleError("Bundle contains duplicate archive member names")
            for member in members:
                _validate_archive_name(member.filename)
                _validate_archive_member_type(member)
            if "bundle-manifest.json" not in names:
                raise BundleError("Bundle is missing bundle-manifest.json")
            _assert_member_size_limits(
                archive,
                "bundle-manifest.json",
                max_member_bytes=max_member_bytes,
            )
            manifest = EvidenceBundleManifest.model_validate_json(
                archive.read("bundle-manifest.json")
            )
            declared = {record.path: record for record in manifest.files}
            actual = {
                name
                for name in names
                if name != "bundle-manifest.json" and not name.endswith("/")
            }
            if actual != set(declared):
                missing = sorted(set(declared) - actual)
                extra = sorted(actual - set(declared))
                details = []
                if missing:
                    details.append("missing: " + ", ".join(missing))
                if extra:
                    details.append("undeclared: " + ", ".join(extra))
                raise BundleError("Bundle file manifest mismatch (" + "; ".join(details) + ")")
            total_declared = sum(record.size_bytes for record in declared.values())
            if total_declared > max_total_uncompressed_bytes:
                raise BundleError(
                    f"Bundle declared uncompressed size {total_declared} exceeds limit "
                    f"{max_total_uncompressed_bytes}"
                )
            cumulative = 0
            for name, record in declared.items():
                if record.size_bytes > max_member_bytes:
                    raise BundleError(
                        f"Declared size for {name} exceeds per-member limit "
                        f"({record.size_bytes} > {max_member_bytes})"
                    )
                _assert_member_size_limits(
                    archive,
                    name,
                    max_member_bytes=max_member_bytes,
                    expected_size=record.size_bytes,
                )
                size, digest = _hash_member_streaming(
                    archive,
                    name,
                    max_bytes=max_member_bytes,
                )
                if size != record.size_bytes:
                    raise BundleError(f"Size mismatch for {name}")
                if digest != record.sha256:
                    raise BundleError(f"SHA-256 mismatch for {name}")
                cumulative += size
                if cumulative > max_total_uncompressed_bytes:
                    raise BundleError(
                        f"Bundle uncompressed size exceeds limit "
                        f"{max_total_uncompressed_bytes}"
                    )
            session_member = "session/session.json"
            if session_member not in actual:
                raise BundleError("Bundle is missing session/session.json")
            session_payload, _ = _read_member_capped(
                archive,
                session_member,
                max_bytes=max_member_bytes,
            )
            BenchmarkSessionRecord.model_validate_json(session_payload)
            return manifest
    except zipfile.BadZipFile as exc:
        raise BundleError(f"Invalid ZIP bundle: {exc}") from exc


def extract_session_bundle(
    *,
    bundle_path: Path,
    output_directory: Path,
    overwrite: bool = False,
    max_member_bytes: int = DEFAULT_MAX_MEMBER_BYTES,
    max_total_uncompressed_bytes: int = DEFAULT_MAX_TOTAL_UNCOMPRESSED_BYTES,
    max_member_count: int = DEFAULT_MAX_MEMBER_COUNT,
) -> tuple[EvidenceBundleManifest, Path]:
    manifest = verify_session_bundle(
        bundle_path,
        max_member_bytes=max_member_bytes,
        max_total_uncompressed_bytes=max_total_uncompressed_bytes,
        max_member_count=max_member_count,
    )
    destination = output_directory.expanduser().absolute()
    if destination.is_symlink():
        raise BundleError(f"Extraction destination must not be a symlink: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    _recover_directory_swap(destination)
    if destination.exists() and not destination.is_dir():
        raise BundleError(f"Extraction destination is not a directory: {destination}")
    if destination.exists() and any(destination.iterdir()) and not overwrite:
        raise BundleError(f"Extraction directory is not empty: {destination}")
    with tempfile.TemporaryDirectory(
        prefix=f".{destination.name}.extracting-",
        dir=destination.parent,
    ) as temporary:
        staging = Path(temporary) / "payload"
        staging.mkdir()
        with zipfile.ZipFile(bundle_path.resolve(), "r") as archive:
            _extract_archive_members(
                archive,
                staging,
                max_member_bytes=max_member_bytes,
                max_total_uncompressed_bytes=max_total_uncompressed_bytes,
            )
        _replace_directory_transactionally(staging, destination)
    return manifest, destination


def extract_untrusted_zip(
    archive_path: Path,
    destination: Path,
    *,
    max_member_bytes: int = DEFAULT_MAX_MEMBER_BYTES,
    max_total_uncompressed_bytes: int = DEFAULT_MAX_TOTAL_UNCOMPRESSED_BYTES,
    max_member_count: int = DEFAULT_MAX_MEMBER_COUNT,
) -> Path:
    """Extract an untrusted ZIP into a new directory after a full safety preflight."""
    source = archive_path.resolve()
    target = destination.expanduser().absolute()
    if not source.is_file():
        raise BundleError(f"Archive does not exist: {source}")
    if target.exists() or target.is_symlink():
        raise BundleError(f"Extraction destination already exists: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(source, "r") as archive:
            members = archive.infolist()
            names = [member.filename for member in members]
            if len(members) > max_member_count:
                raise BundleError(
                    f"Archive has too many members ({len(members)} > {max_member_count})"
                )
            if len(names) != len(set(names)):
                raise BundleError("Archive contains duplicate member names")

            declared_total = 0
            for member in members:
                _validate_archive_name(member.filename)
                _validate_archive_member_type(member)
                if member.file_size > max_member_bytes:
                    raise BundleError(
                        f"Archive member {member.filename} uncompressed size "
                        f"{member.file_size} exceeds limit {max_member_bytes}"
                    )
                declared_total += member.file_size
                if declared_total > max_total_uncompressed_bytes:
                    raise BundleError(
                        "Archive declared uncompressed size exceeds limit "
                        f"{max_total_uncompressed_bytes}"
                    )

            with tempfile.TemporaryDirectory(
                prefix=f".{target.name}.extracting-",
                dir=target.parent,
            ) as temporary:
                staging = Path(temporary) / "payload"
                staging.mkdir()
                _extract_archive_members(
                    archive,
                    staging,
                    max_member_bytes=max_member_bytes,
                    max_total_uncompressed_bytes=max_total_uncompressed_bytes,
                )
                staging.replace(target)
    except zipfile.BadZipFile as exc:
        raise BundleError(f"Invalid ZIP archive: {exc}") from exc
    return target


def _extract_archive_members(
    archive: zipfile.ZipFile,
    destination: Path,
    *,
    max_member_bytes: int,
    max_total_uncompressed_bytes: int,
) -> None:
    written = 0
    for member in archive.infolist():
        _validate_archive_name(member.filename)
        _validate_archive_member_type(member)
        target = _safe_child(destination, member.filename)
        if member.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        written += _extract_member_capped(
            archive,
            member,
            target,
            max_bytes=max_member_bytes,
        )
        if written > max_total_uncompressed_bytes:
            raise BundleError(
                "Archive extraction exceeded uncompressed size limit "
                f"{max_total_uncompressed_bytes}"
            )


def _rollback_directory(destination: Path) -> Path:
    return destination.with_name(f".{destination.name}.rollback")


def _recover_directory_swap(destination: Path) -> None:
    rollback = _rollback_directory(destination)
    if not rollback.exists() and not rollback.is_symlink():
        return
    if rollback.is_symlink():
        raise BundleError(f"Unsafe extraction rollback path is a symlink: {rollback}")
    if destination.exists():
        if rollback.is_dir():
            shutil.rmtree(rollback)
        else:
            rollback.unlink()
        return
    rollback.replace(destination)


def _replace_directory_transactionally(staging: Path, destination: Path) -> None:
    rollback = _rollback_directory(destination)
    if rollback.exists() or rollback.is_symlink():
        raise BundleError(f"Extraction rollback path already exists: {rollback}")
    if not destination.exists():
        staging.replace(destination)
        return
    destination.replace(rollback)
    try:
        staging.replace(destination)
    except BaseException:
        rollback.replace(destination)
        raise
    with suppress(OSError):
        shutil.rmtree(rollback)
        # The new destination is complete. A later extraction will clean this controlled
        # rollback directory before attempting another swap.


def _verify_recorded_image_hash(
    audit: SessionAuditRecord,
    run_directory: Path,
    run: RunRecord,
    *,
    record_section: dict[str, Any] | None,
    metadata_key: str | None,
    artifact_key: str,
    label: str,
) -> None:
    if record_section is None or artifact_key not in run.artifacts:
        return
    metadata = record_section if metadata_key is None else record_section.get(metadata_key)
    if not isinstance(metadata, dict) or not isinstance(metadata.get("sha256"), str):
        audit.warnings.append(f"Run {run.run_id} has no recorded {label} SHA-256")
        return
    try:
        path = _safe_child(run_directory, run.artifacts[artifact_key])
    except BundleError as exc:
        audit.errors.append(f"Run {run.run_id} {label}: {exc}")
        return
    if path.is_file() and sha256_file(path) != metadata["sha256"]:
        audit.errors.append(f"Run {run.run_id} {label} SHA-256 mismatch")


def _remove_model_weights(root: Path) -> None:
    weight_suffixes = {".ckpt", ".safetensors", ".pt", ".pth", ".onnx", ".gguf"}
    for path in list(root.rglob("*")):
        if path.is_file() and path.suffix.lower() in weight_suffixes:
            path.unlink()


def _redact_structured_files(root: Path) -> None:
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        try:
            if suffix == ".json":
                payload = json.loads(path.read_text(encoding="utf-8"))
                path.write_text(
                    json.dumps(_redact_value(payload), indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
            elif suffix == ".jsonl":
                lines = []
                for line in path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    lines.append(json.dumps(_redact_value(json.loads(line)), ensure_ascii=False))
                path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
            elif suffix in {".yaml", ".yml"}:
                payload = yaml.safe_load(path.read_text(encoding="utf-8"))
                path.write_text(
                    yaml.safe_dump(_redact_value(payload), sort_keys=False, allow_unicode=True),
                    encoding="utf-8",
                )
        except (OSError, ValueError, yaml.YAMLError) as exc:
            relative = path.relative_to(root).as_posix()
            raise BundleError(f"Could not redact structured file {relative}: {exc}") from exc


def _redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _redact_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, str):
        if _looks_like_absolute_path(value):
            return _redacted_path(value)
        return _redact_embedded_paths(value)
    return value


def _redacted_path(value: str) -> str:
    normalized = value.replace("\\", "/").rstrip("/")
    basename = normalized.rsplit("/", 1)[-1] or "root"
    return f"redacted://local/{basename}"


def _redact_embedded_paths(value: str) -> str:
    def replace_quoted(match: re.Match[str]) -> str:
        quote = match.group("quote")
        return f"{quote}{_redacted_path(match.group('path'))}{quote}"

    def replace_unquoted(match: re.Match[str]) -> str:
        raw = match.group("path")
        path = raw.rstrip(".,;:)]}")
        trailing = raw[len(path) :]
        return _redacted_path(path) + trailing

    redacted = _QUOTED_ABSOLUTE_PATH.sub(replace_quoted, value)
    return _UNQUOTED_ABSOLUTE_PATH.sub(replace_unquoted, redacted)


def _looks_like_absolute_path(value: str) -> bool:
    if value.startswith(("http://", "https://", "redacted://", "file://")):
        return False
    return value.startswith("/") or bool(_WINDOWS_ABSOLUTE.match(value))


def _classify_file(path: Path) -> str:
    name = path.name.lower()
    suffix = path.suffix.lower()
    if name == "session.json":
        return "session-record"
    if name == "run.json":
        return "run-record"
    if name == "model-manifest.yaml":
        return "model-manifest"
    if suffix in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}:
        return "image"
    if suffix == ".html":
        return "report"
    if suffix in {".log", ".txt", ".jsonl"}:
        return "log"
    if suffix in {".json", ".csv", ".yaml", ".yml"}:
        return "data"
    return "other"


def _validate_archive_name(name: str) -> None:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise BundleError(f"Unsafe archive member path: {name}")


def _validate_archive_member_type(member: zipfile.ZipInfo) -> None:
    unix_mode = (member.external_attr >> 16) & 0xFFFF
    file_type = stat.S_IFMT(unix_mode)
    if file_type and not (stat.S_ISREG(unix_mode) or stat.S_ISDIR(unix_mode)):
        raise BundleError(f"Archive member is not a regular file or directory: {member.filename}")
    if member.is_dir() and file_type not in {0, stat.S_IFDIR}:
        raise BundleError(f"Archive directory has an invalid type: {member.filename}")
    if not member.is_dir() and file_type == stat.S_IFDIR:
        raise BundleError(f"Archive file has an invalid directory type: {member.filename}")


def _assert_member_size_limits(
    archive: zipfile.ZipFile,
    name: str,
    *,
    max_member_bytes: int,
    expected_size: int | None = None,
) -> None:
    info = archive.getinfo(name)
    # Prefer the declared uncompressed size when present; still enforce streaming caps.
    if info.file_size > max_member_bytes:
        raise BundleError(
            f"Archive member {name} uncompressed size {info.file_size} exceeds limit "
            f"{max_member_bytes}"
        )
    if expected_size is not None and info.file_size not in {0, expected_size}:
        # Some writers leave file_size as 0 with data descriptors; allow that path
        # and rely on streaming verification below.
        raise BundleError(
            f"Archive header size for {name} ({info.file_size}) does not match "
            f"declared size {expected_size}"
        )


def _hash_member_streaming(
    archive: zipfile.ZipFile,
    name: str,
    *,
    max_bytes: int,
) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with archive.open(name, "r") as stream:
        while True:
            chunk = stream.read(_HASH_CHUNK_SIZE)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                raise BundleError(
                    f"Archive member {name} exceeded per-member limit while reading "
                    f"({size} > {max_bytes})"
                )
            digest.update(chunk)
    return size, digest.hexdigest()


def _read_member_capped(
    archive: zipfile.ZipFile,
    name: str,
    *,
    max_bytes: int,
) -> tuple[bytes, int]:
    chunks: list[bytes] = []
    size = 0
    with archive.open(name, "r") as stream:
        while True:
            chunk = stream.read(_HASH_CHUNK_SIZE)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                raise BundleError(
                    f"Archive member {name} exceeded per-member limit while reading "
                    f"({size} > {max_bytes})"
                )
            chunks.append(chunk)
    return b"".join(chunks), size


def _extract_member_capped(
    archive: zipfile.ZipFile,
    member: zipfile.ZipInfo,
    target: Path,
    *,
    max_bytes: int,
) -> int:
    size = 0
    with archive.open(member, "r") as source, target.open("wb") as stream:
        while True:
            chunk = source.read(_HASH_CHUNK_SIZE)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                raise BundleError(
                    f"Archive member {member.filename} exceeded per-member limit while "
                    f"extracting ({size} > {max_bytes})"
                )
            stream.write(chunk)
    return size


def _safe_child(root: Path, relative: str) -> Path:
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise BundleError(f"Path escapes its declared root: {relative}") from exc
    return candidate


def _make_bundle_id() -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{timestamp}_evidence_{uuid.uuid4().hex[:8]}"
