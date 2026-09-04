from __future__ import annotations

import codecs
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import unicodedata
import uuid
import zipfile
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from raster_upscale import __version__
from raster_upscale.benchmark.commercial_evidence import verify_commercial_snapshot
from raster_upscale.benchmark.commercial_snapshot import (
    MAX_IMAGE_BYTES,
    MAX_JSON_BYTES,
    local_artifact,
)
from raster_upscale.benchmark.schema import BenchmarkSessionRecord, CaseBenchmarkStatus
from raster_upscale.bundles.schema import (
    BundleFilePrivacyRecord,
    BundleFileRecord,
    BundlePrivacyProfile,
    BundlePrivacySummary,
    EvidenceBundleManifest,
    SessionAuditRecord,
)
from raster_upscale.image.io import sha256_file
from raster_upscale.jobs.journal import JobJournalError, load_job_journal
from raster_upscale.jobs.schema import JobJournalRecord, JobState
from raster_upscale.measurement import HardwareReceiptRecord
from raster_upscale.runs.measurement_validation import (
    validate_measurement_qualification_contract,
)
from raster_upscale.runs.schema import RunRecord, RunStatus
from raster_upscale.storage import publish_file_atomic, write_json_atomic


class BundleError(ValueError):
    """Raised when a benchmark evidence bundle is invalid or unsafe."""


_WINDOWS_ABSOLUTE = re.compile(r"^[A-Za-z]:[\\/]")
_WINDOWS_FORBIDDEN_ARCHIVE_CHARS = frozenset('<>:"|?*')
_WINDOWS_RESERVED_ARCHIVE_COMPONENTS = frozenset(
    {"con", "prn", "aux", "nul", "conin$", "conout$"}
    | {f"com{index}" for index in range(1, 10)}
    | {f"lpt{index}" for index in range(1, 10)}
    | {f"com{index}" for index in "¹²³"}
    | {f"lpt{index}" for index in "¹²³"}
)
_QUOTED_ABSOLUTE_PATH = re.compile(
    r"(?P<quote>[\"'])(?P<path>(?:[A-Za-z]:[\\/]|/)[^\"'\r\n]+)(?P=quote)"
)
_UNQUOTED_ABSOLUTE_PATH = re.compile(
    r"(?<![A-Za-z0-9:/\\])(?P<path>(?:[A-Za-z]:[\\/]|/)[^\s\"'<>]+)"
)
_FILE_URI = re.compile(r"file://(?:localhost)?(?P<path>/[^\s\"'<>]+)", re.IGNORECASE)
_SECRET_FIELD_NAME = re.compile(
    r"^(?:password|passwd|token|secret|api[_-]?key|apikey|authorization|cookie|credential|"
    r"access[_-]token|refresh[_-]token|client[_-]secret|aws[_-]secret[_-]access[_-]key|"
    r"github[_-]token|gh[_-]token|hf[_-]token|hugging[_-]face[_-]hub[_-]token)$",
    re.IGNORECASE,
)
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(?P<name>(?:aws|github|gh|hf|hugging_face)?[_-]?(?:access[_-]?)?(?:api[_-]?)?(?:token|password|passwd|secret|key))\b"
    r"(?P<separator>\s*[:=]\s*)(?P<quote>[\"']?)(?P<value>[^\s,;\"'<>}{]+)(?P=quote)"
)
_BEARER_SECRET = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}")
_PREFIXED_SECRET = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{8,}|hf_[A-Za-z0-9]{8,}|sk-[A-Za-z0-9_-]{8,})\b"
)
_STRUCTURED_SUFFIXES = frozenset({".json", ".jsonl", ".yaml", ".yml"})
_STRICT_TEXT_SUFFIXES = frozenset(
    {".json", ".jsonl", ".yaml", ".yml", ".txt", ".log", ".html", ".csv"}
)

# Hard limits for untrusted evidence ZIPs (zip-bomb / memory-exhaustion mitigation).
DEFAULT_MAX_MEMBER_BYTES = 512 * 1024 * 1024  # 512 MiB per file
DEFAULT_MAX_TOTAL_UNCOMPRESSED_BYTES = 4 * 1024 * 1024 * 1024  # 4 GiB total
DEFAULT_MAX_MEMBER_COUNT = 50_000
_HASH_CHUNK_SIZE = 1024 * 1024


def _source_schema_version(payload: str | bytes) -> int:
    """Return the on-disk version before Pydantic migrations are applied."""

    try:
        raw = json.loads(payload)
    except (TypeError, ValueError):
        return 0
    version = raw.get("schema_version") if isinstance(raw, dict) else None
    return version if isinstance(version, int) and not isinstance(version, bool) else 0


def audit_benchmark_session(session_directory: Path) -> SessionAuditRecord:
    root = session_directory.resolve()
    audit = SessionAuditRecord()
    session_path = root / "session.json"
    if not session_path.is_file():
        audit.errors.append(f"Missing session.json in {root}")
        return audit
    try:
        raw_session = session_path.read_text(encoding="utf-8")
        session = BenchmarkSessionRecord.model_validate_json(raw_session)
    except (OSError, ValueError) as exc:
        audit.errors.append(f"Invalid session.json: {exc}")
        return audit
    source_session_version = _source_schema_version(raw_session)
    require_embedded_contracts = (
        source_session_version >= 6
        and session.model_session.get("kind") != "external-import"
    )
    audit.session_id = session.session_id
    if not session.completed_at:
        audit.errors.append("Benchmark session has no completed_at timestamp")
    job_info = session.model_session.get("job")
    if isinstance(job_info, dict) and job_info.get("journal"):
        try:
            job_path = _safe_child(root, str(job_info["journal"]))
            job = load_job_journal(job_path)
            if job.fingerprint.value != job_info.get("fingerprint"):
                audit.errors.append("Benchmark job fingerprint does not match session.json")
            if job.state not in {JobState.SUCCEEDED, JobState.PARTIAL}:
                audit.errors.append(f"Benchmark job is not complete: {job.state.value}")
        except (BundleError, JobJournalError) as exc:
            audit.errors.append(f"Invalid benchmark job journal: {exc}")

    for result in session.results:
        if result.status is CaseBenchmarkStatus.FAILED:
            audit.failed_runs += 1
            audit.warnings.append(f"Case {result.case_id} failed: {result.error or 'unknown error'}")
            if not result.run_directory:
                continue
        else:
            audit.successful_runs += 1
            if not result.run_id:
                audit.errors.append(f"Successful case {result.case_id} has no run id")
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
        if result.status is CaseBenchmarkStatus.FAILED:
            if run.status is not RunStatus.FAILED:
                audit.errors.append(
                    f"Run {run.run_id} for failed case {result.case_id} is not marked failed"
                )
            if result.run_id and run.run_id != result.run_id:
                audit.errors.append(f"Run id mismatch for case {result.case_id}")
            continue
        if run.status is not RunStatus.SUCCEEDED:
            audit.errors.append(f"Run {run.run_id} is not marked succeeded")
        if run.run_id != result.run_id:
            audit.errors.append(f"Run id mismatch for case {result.case_id}")
        if run.request.model_id != session.model_id:
            audit.errors.append(f"Model id mismatch for run {run.run_id}")
        try:
            _verify_session_run_measurement_contract(
                session,
                run,
                require_embedded_model_session_contracts=require_embedded_contracts,
            )
        except BundleError as exc:
            audit.errors.append(str(exc))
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
        _verify_named_artifact_hash(
            audit,
            run_directory,
            run,
            artifact_key="postprocess_diagnostics",
            metric_key="postprocess_diagnostics_sha256",
            label="postprocess diagnostics",
        )
    try:
        verify_commercial_snapshot(
            session,
            read_bytes=lambda relative: local_artifact(
                root, relative, max_bytes=MAX_JSON_BYTES
            ).read_bytes(),
            file_sha256=lambda relative: sha256_file(
                local_artifact(root, relative, max_bytes=MAX_IMAGE_BYTES)
            ),
        )
    except (OSError, ValueError) as exc:
        audit.errors.append(f"Invalid commercial snapshot: {exc}")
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
    job_info = session.model_session.get("job")
    if isinstance(job_info, dict) and job_info.get("journal"):
        include(str(job_info["journal"]))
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
    privacy: BundlePrivacyProfile | str = BundlePrivacyProfile.STRUCTURED,
    redact_structured_paths: bool | None = None,
    allow_incomplete: bool = False,
    overwrite: bool = False,
) -> tuple[EvidenceBundleManifest, Path]:
    profile = BundlePrivacyProfile(privacy)
    if redact_structured_paths is not None:
        profile = (
            BundlePrivacyProfile.STRUCTURED
            if redact_structured_paths
            else BundlePrivacyProfile.NONE
        )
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
        privacy_records = _apply_privacy_profile(staged_session, profile)
        _refresh_postprocess_hashes(staged_session)

        file_records = [
            BundleFileRecord(
                path=path.relative_to(staging_root).as_posix(),
                size_bytes=path.stat().st_size,
                sha256=sha256_file(path),
                role=_classify_file(path),
                privacy=privacy_records[path.relative_to(staged_session).as_posix()],
            )
            for path in sorted(staged_session.rglob("*"))
            if path.is_file()
        ]
        protected_audit = _protect_audit(audit, profile)
        manifest = EvidenceBundleManifest(
            bundle_id=_make_bundle_id(),
            created_at=datetime.now(UTC),
            raster_upscale_version=__version__,
            session_id=audit.session_id,
            structured_paths_redacted=profile is not BundlePrivacyProfile.NONE,
            privacy_profile=profile,
            privacy_summary=_privacy_summary(file_records),
            redaction_scope=_privacy_scope(profile),
            audit=protected_audit,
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
            _validate_archive_members(
                members,
                container="Bundle",
                allow_directories=False,
            )
            for member in members:
                _validate_archive_member_type(member)
            if "bundle-manifest.json" not in names:
                raise BundleError("Bundle is missing bundle-manifest.json")
            _assert_member_size_limits(
                archive,
                "bundle-manifest.json",
                max_member_bytes=max_member_bytes,
            )
            raw_manifest = archive.read("bundle-manifest.json")
            try:
                source_manifest_version = int(json.loads(raw_manifest)["schema_version"])
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                raise BundleError(f"Invalid bundle manifest version: {exc}") from exc
            try:
                manifest = EvidenceBundleManifest.model_validate_json(raw_manifest)
            except ValueError as exc:
                raise BundleError(f"Invalid bundle manifest: {exc}") from exc
            declared = {record.path: record for record in manifest.files}
            if len(declared) != len(manifest.files):
                raise BundleError("Bundle manifest contains duplicate file paths")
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
            _verify_privacy_receipts(
                archive,
                manifest,
                enforce_receipts=source_manifest_version >= 3,
                max_member_bytes=max_member_bytes,
            )
            session_member = "session/session.json"
            if session_member not in actual:
                raise BundleError("Bundle is missing session/session.json")
            session_payload, _ = _read_member_capped(
                archive,
                session_member,
                max_bytes=max_member_bytes,
            )
            try:
                session = BenchmarkSessionRecord.model_validate_json(session_payload)
            except ValueError as exc:
                raise BundleError(f"Invalid session/session.json: {exc}") from exc
            if session.session_id != manifest.session_id:
                raise BundleError("Bundle session id does not match bundle-manifest.json")
            successful_runs = sum(
                result.status is CaseBenchmarkStatus.SUCCEEDED
                for result in session.results
            )
            failed_runs = sum(
                result.status is CaseBenchmarkStatus.FAILED for result in session.results
            )
            if (
                manifest.audit.successful_runs != successful_runs
                or manifest.audit.failed_runs != failed_runs
            ):
                raise BundleError("Bundle audit run counts do not match session results")
            _verify_bundle_session_consistency(
                archive,
                session,
                declared,
                source_session_version=_source_schema_version(session_payload),
                max_member_bytes=max_member_bytes,
            )
            job_member = "session/job.json"
            if job_member in actual:
                job_payload, _ = _read_member_capped(
                    archive,
                    job_member,
                    max_bytes=max_member_bytes,
                )
                JobJournalRecord.model_validate_json(job_payload)
            return manifest
    except zipfile.BadZipFile as exc:
        raise BundleError(f"Invalid ZIP bundle: {exc}") from exc


def _verify_bundle_session_consistency(
    archive: zipfile.ZipFile,
    session: BenchmarkSessionRecord,
    declared: dict[str, BundleFileRecord],
    *,
    source_session_version: int,
    max_member_bytes: int,
) -> None:
    """Cross-check received run records against the files they declare.

    The outer manifest protects transport integrity relative to itself. These checks also
    enforce the hashes embedded in run.json, so replacing a primary image and merely
    rewriting bundle-manifest.json does not remain internally valid.
    """

    require_embedded_contracts = (
        source_session_version >= 6
        and session.model_session.get("kind") != "external-import"
    )
    for result in session.results:
        if not result.run_directory:
            if result.status is CaseBenchmarkStatus.FAILED:
                continue
            raise BundleError(f"Successful case {result.case_id} has no run directory")
        run_prefix = _bundle_member_path("session", result.run_directory)
        run_member = _bundle_member_path(run_prefix, "run.json")
        if run_member not in declared:
            raise BundleError(f"Bundle is missing run.json for case {result.case_id}")
        run_payload, _ = _read_member_capped(
            archive,
            run_member,
            max_bytes=max_member_bytes,
        )
        try:
            run = RunRecord.model_validate_json(run_payload)
        except ValueError as exc:
            raise BundleError(f"Invalid run.json for case {result.case_id}: {exc}") from exc
        if result.status is CaseBenchmarkStatus.FAILED:
            if run.status is not RunStatus.FAILED:
                raise BundleError(
                    f"Run {run.run_id} for failed case {result.case_id} is not marked failed"
                )
            if result.run_id and run.run_id != result.run_id:
                raise BundleError(f"Run id mismatch for case {result.case_id}")
            continue
        if not result.run_id:
            raise BundleError(f"Successful case {result.case_id} has no run id")
        if run.status is not RunStatus.SUCCEEDED:
            raise BundleError(f"Run {run.run_id} is not marked succeeded")
        if run.run_id != result.run_id:
            raise BundleError(f"Run id mismatch for case {result.case_id}")
        if run.request.model_id != session.model_id:
            raise BundleError(f"Model id mismatch for run {run.run_id}")
        external_import = run.model_manifest.get("family") == "external-import"
        if run.context.get("case_id") is None and not external_import:
            raise BundleError(f"Run {run.run_id} has no case id")
        if run.context.get("case_id") is not None and run.context.get("case_id") != result.case_id:
            raise BundleError(f"Case id mismatch for run {run.run_id}")
        if run.context.get("family") is None and not external_import:
            raise BundleError(f"Run {run.run_id} has no case family")
        if run.context.get("family") is not None and run.context.get("family") != result.family:
            raise BundleError(f"Case family mismatch for run {run.run_id}")
        expected_quality = run.quality_metrics
        if external_import:
            expected_quality = {
                key: value
                for key, value in run.quality_metrics.items()
                if not isinstance(value, (dict, list))
            }
        if expected_quality != result.quality_metrics:
            raise BundleError(f"Quality metrics mismatch for run {run.run_id}")
        imported_bookkeeping_only = (
            external_import
            and "commercial_import_receipt" in session.artifacts
            and session.model_session.get("timing_scope")
            == "import-only; commercial inference unmeasured"
        )
        expected_total = None if imported_bookkeeping_only else run.timings.total_seconds
        if expected_total != result.total_seconds:
            raise BundleError(f"Total timing mismatch for run {run.run_id}")
        _verify_session_run_measurement_contract(
            session,
            run,
            require_embedded_model_session_contracts=require_embedded_contracts,
        )

        for name, relative in run.artifacts.items():
            member = _bundle_member_path(run_prefix, relative)
            if member not in declared:
                raise BundleError(
                    f"Run {run.run_id} missing declared artifact {name}: {relative}"
                )

        _verify_bundle_recorded_image_hash(
            declared,
            run_prefix,
            run,
            record_section=run.input,
            metadata_key="normalized",
            artifact_key="input_normalized",
            label="input",
        )
        _verify_bundle_recorded_image_hash(
            declared,
            run_prefix,
            run,
            record_section=run.reference,
            metadata_key="normalized",
            artifact_key="reference_normalized",
            label="reference",
        )
        _verify_bundle_recorded_image_hash(
            declared,
            run_prefix,
            run,
            record_section=run.output,
            metadata_key=None,
            artifact_key="output",
            label="output",
        )
        _verify_bundle_named_artifact_hash(
            declared,
            run_prefix,
            run,
            artifact_key="postprocess_diagnostics",
            metric_key="postprocess_diagnostics_sha256",
            label="postprocess diagnostics",
        )

    def commercial_document(relative: str) -> bytes:
        member = _bundle_member_path("session", relative)
        if member not in declared:
            raise BundleError(f"Missing commercial snapshot artifact: {relative}")
        payload, _ = _read_member_capped(
            archive, member, max_bytes=min(MAX_JSON_BYTES, max_member_bytes)
        )
        return payload

    def commercial_hash(relative: str) -> str:
        member = _bundle_member_path("session", relative)
        if member not in declared:
            raise BundleError(f"Missing commercial snapshot artifact: {relative}")
        return declared[member].sha256

    try:
        verify_commercial_snapshot(
            session, read_bytes=commercial_document, file_sha256=commercial_hash
        )
    except ValueError as exc:
        raise BundleError(f"Invalid commercial snapshot: {exc}") from exc


def _verify_session_run_measurement_contract(
    session: BenchmarkSessionRecord,
    run: RunRecord,
    *,
    require_embedded_model_session_contracts: bool,
) -> None:
    for label, record in (("session", session), (f"run {run.run_id}", run)):
        try:
            validate_measurement_qualification_contract(
                qualification=record.measurement_qualification,
                hardware_receipt=record.hardware_receipt,
                runtime=record.runtime,
                runtime_cache=record.runtime_cache,
            )
        except ValueError as exc:
            raise BundleError(f"Invalid {label} measurement contract: {exc}") from exc
    if session.reproducibility_status != run.reproducibility_status:
        raise BundleError(f"Reproducibility status mismatch for run {run.run_id}")
    if session.provenance != run.provenance:
        raise BundleError(f"Model provenance mismatch for run {run.run_id}")
    if session.runtime != run.runtime:
        raise BundleError(f"Runtime resolution mismatch for run {run.run_id}")
    if session.runtime_cache != run.runtime_cache:
        raise BundleError(f"Runtime cache identity mismatch for run {run.run_id}")
    embedded_contracts = {
        "provenance": session.provenance.model_dump(mode="json"),
        "runtime": session.runtime.model_dump(mode="json"),
        "runtime_cache": session.runtime_cache.model_dump(mode="json"),
        "reproducibility_status": session.reproducibility_status,
    }
    for key, expected in embedded_contracts.items():
        if require_embedded_model_session_contracts and key not in session.model_session:
            raise BundleError(f"Session model-session is missing required {key}")
        if key in session.model_session and session.model_session[key] != expected:
            raise BundleError(f"Session and model-session {key} disagree")
    session_receipt = session.hardware_receipt
    run_receipt = run.hardware_receipt
    session_receipt_sha = session_receipt.receipt_sha256 if session_receipt else None
    run_receipt_sha = run_receipt.receipt_sha256 if run_receipt else None
    embedded_receipt = session.model_session.get("hardware_receipt")
    embedded_receipt_sha: str | None = None
    if embedded_receipt is not None:
        try:
            embedded_receipt_sha = HardwareReceiptRecord.model_validate(
                embedded_receipt
            ).receipt_sha256
        except ValueError as exc:
            raise BundleError(f"Invalid model-session hardware receipt: {exc}") from exc
    if session_receipt_sha != embedded_receipt_sha:
        raise BundleError("Session and model-session hardware receipts disagree")
    if (session_receipt is None) != (run_receipt is None):
        raise BundleError(f"Hardware receipt mismatch for run {run.run_id}")
    if (
        session_receipt is not None
        and run_receipt is not None
        and (
            session_receipt.hardware_identity_sha256
            != run_receipt.hardware_identity_sha256
            or session_receipt.source_identity.source_identity_sha256
            != run_receipt.source_identity.source_identity_sha256
        )
    ):
        raise BundleError(f"Hardware receipt mismatch for run {run.run_id}")
    if session.measurement_qualification != run.measurement_qualification:
        raise BundleError(f"Measurement qualification mismatch for run {run.run_id}")
    if run_receipt is not None and run.runtime_cache.key_version >= 2:
        cached_hardware = run.runtime_cache.material.get("hardware_identity_sha256")
        if run_receipt.backend_family.value == "cuda" and (
            cached_hardware != run_receipt.hardware_identity_sha256
        ):
            raise BundleError(
                f"Runtime cache hardware identity mismatch for run {run.run_id}"
            )
    if run.memory.accelerator_metrics:
        if run_receipt is None:
            raise BundleError(
                f"Run {run.run_id} has accelerator memory metrics without a hardware receipt"
            )
        definitions = {
            definition.metric_id: definition.model_dump(mode="json")
            for definition in run_receipt.memory_definitions
        }
        for metric_id, metric in run.memory.accelerator_metrics.items():
            if metric.metric_id != metric_id:
                raise BundleError(
                    f"Run {run.run_id} accelerator memory metric id mismatch"
                )
            definition = metric.model_dump(mode="json", exclude={"value_bytes"})
            if definitions.get(metric_id) != definition:
                raise BundleError(
                    f"Run {run.run_id} accelerator memory definition mismatch"
                )
    qualification = session.measurement_qualification
    if (
        qualification.status.value == "qualified"
        and session_receipt_sha != run_receipt_sha
    ):
        raise BundleError(
            f"Qualified measurement receipt mismatch for run {run.run_id}"
        )


def _verify_bundle_recorded_image_hash(
    declared: dict[str, BundleFileRecord],
    run_prefix: str,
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
        return
    member = _bundle_member_path(run_prefix, run.artifacts[artifact_key])
    record = declared.get(member)
    if record is None:
        raise BundleError(f"Run {run.run_id} is missing its recorded {label} artifact")
    if record.sha256 != metadata["sha256"]:
        raise BundleError(f"Run {run.run_id} recorded {label} SHA-256 mismatch")


def _verify_bundle_named_artifact_hash(
    declared: dict[str, BundleFileRecord],
    run_prefix: str,
    run: RunRecord,
    *,
    artifact_key: str,
    metric_key: str,
    label: str,
) -> None:
    if artifact_key not in run.artifacts:
        return
    expected = run.adapter_metrics.get(metric_key)
    if not isinstance(expected, str):
        return
    member = _bundle_member_path(run_prefix, run.artifacts[artifact_key])
    record = declared.get(member)
    if record is None:
        raise BundleError(f"Run {run.run_id} is missing its {label} artifact")
    if record.sha256 != expected:
        raise BundleError(f"Run {run.run_id} recorded {label} SHA-256 mismatch")


def _bundle_member_path(prefix: str, relative: str) -> str:
    normalized = relative.replace("\\", "/")
    _validate_archive_name(normalized)
    member = (PurePosixPath(prefix) / PurePosixPath(normalized)).as_posix()
    _validate_archive_name(member)
    return member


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
                allow_directories=False,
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
            if len(members) > max_member_count:
                raise BundleError(
                    f"Archive has too many members ({len(members)} > {max_member_count})"
                )
            _validate_archive_members(
                members,
                container="Archive",
                allow_directories=True,
            )

            declared_total = 0
            for member in members:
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
                    allow_directories=True,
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
    allow_directories: bool,
) -> None:
    members = archive.infolist()
    _validate_archive_members(
        members,
        container="Archive",
        allow_directories=allow_directories,
    )
    written = 0
    for member in members:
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


def _verify_named_artifact_hash(
    audit: SessionAuditRecord,
    run_directory: Path,
    run: RunRecord,
    *,
    artifact_key: str,
    metric_key: str,
    label: str,
) -> None:
    if artifact_key not in run.artifacts:
        return
    expected = run.adapter_metrics.get(metric_key)
    if not isinstance(expected, str):
        audit.errors.append(f"Run {run.run_id} has no recorded {label} SHA-256")
        return
    try:
        path = _safe_child(run_directory, run.artifacts[artifact_key])
    except BundleError as exc:
        audit.errors.append(f"Run {run.run_id} {label}: {exc}")
        return
    if path.is_file() and sha256_file(path) != expected:
        audit.errors.append(f"Run {run.run_id} {label} SHA-256 mismatch")


def _refresh_postprocess_hashes(session_root: Path) -> None:
    """Keep redacted run manifests consistent with their redacted sidecars."""
    for run_path in session_root.rglob("run.json"):
        payload = json.loads(run_path.read_text(encoding="utf-8"))
        artifacts = payload.get("artifacts")
        adapter_metrics = payload.get("adapter_metrics")
        if not isinstance(artifacts, dict) or not isinstance(adapter_metrics, dict):
            continue
        relative = artifacts.get("postprocess_diagnostics")
        if not isinstance(relative, str):
            continue
        sidecar = _safe_child(run_path.parent, relative)
        if not sidecar.is_file():
            raise BundleError(f"Missing postprocess diagnostics during redaction: {sidecar}")
        adapter_metrics["postprocess_diagnostics_sha256"] = sha256_file(sidecar)
        write_json_atomic(run_path, payload)


def _remove_model_weights(root: Path) -> None:
    weight_suffixes = {".ckpt", ".safetensors", ".pt", ".pth", ".onnx", ".gguf"}
    for path in list(root.rglob("*")):
        if path.is_file() and path.suffix.lower() in weight_suffixes:
            path.unlink()


def _apply_privacy_profile(
    root: Path,
    profile: BundlePrivacyProfile,
) -> dict[str, BundleFilePrivacyRecord]:
    results: dict[str, BundleFilePrivacyRecord] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        suffix = path.suffix.lower()
        file_format = suffix.lstrip(".") or "unknown"
        if suffix not in _STRICT_TEXT_SUFFIXES:
            results[relative] = BundleFilePrivacyRecord(
                status="not-applicable",
                format=file_format,
                redactions=0,
                scan_status="not-run",
            )
            continue
        if profile is BundlePrivacyProfile.NONE:
            results[relative] = BundleFilePrivacyRecord(
                status="not-scanned",
                format=file_format,
                redactions=0,
                scan_status="not-run",
            )
            continue
        if profile is BundlePrivacyProfile.STRUCTURED and suffix not in _STRUCTURED_SUFFIXES:
            results[relative] = BundleFilePrivacyRecord(
                status="not-scanned",
                format=file_format,
                redactions=0,
                scan_status="not-run",
            )
            continue
        try:
            if suffix in _STRUCTURED_SUFFIXES:
                redactions = _redact_structured_file(
                    path,
                    redact_secrets=profile is BundlePrivacyProfile.STRICT,
                )
            else:
                redactions = _redact_text_file(path, redact_secrets=True)
            _scan_private_content(
                path.read_text(encoding="utf-8"),
                relative=relative,
                scan_secrets=profile is BundlePrivacyProfile.STRICT,
            )
        except (OSError, UnicodeError, ValueError, yaml.YAMLError) as exc:
            raise BundleError(f"Could not redact or scan file {relative}: {exc}") from exc
        results[relative] = BundleFilePrivacyRecord(
            status="redacted" if redactions else "scanned-clean",
            format=file_format,
            redactions=redactions,
            scan_status="passed",
        )
    return results


def _redact_structured_file(path: Path, *, redact_secrets: bool) -> int:
    suffix = path.suffix.lower()
    counter = [0]
    if suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        protected = _redact_value(payload, redact_secrets=redact_secrets, counter=counter)
        # Clean JSON may be an immutable corpus or challenge referenced by its byte hash.
        # Merely reformatting it would break that identity without removing private content.
        if counter[0]:
            path.write_text(
                json.dumps(protected, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
    elif suffix == ".jsonl":
        lines: list[str] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            payload = json.loads(line)
            protected = _redact_value(
                payload,
                redact_secrets=redact_secrets,
                counter=counter,
            )
            lines.append(json.dumps(protected, ensure_ascii=False))
        path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    elif suffix in {".yaml", ".yml"}:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        protected = _redact_value(payload, redact_secrets=redact_secrets, counter=counter)
        path.write_text(
            yaml.safe_dump(protected, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
    return counter[0]


def _redact_text_file(path: Path, *, redact_secrets: bool) -> int:
    counter = [0]
    value = _redact_embedded_paths(path.read_text(encoding="utf-8"), counter=counter)
    if redact_secrets:
        value = _redact_embedded_secrets(value, counter=counter)
    path.write_text(value, encoding="utf-8")
    return counter[0]


def _redact_value(
    value: Any,
    *,
    redact_secrets: bool = False,
    counter: list[int] | None = None,
) -> Any:
    changes = counter if counter is not None else [0]
    if isinstance(value, dict):
        protected: dict[Any, Any] = {}
        for key, item in value.items():
            if (
                redact_secrets
                and _SECRET_FIELD_NAME.fullmatch(str(key))
                and item is not None
                and item != ""
            ):
                protected[key] = "[REDACTED]"
                changes[0] += 1
            else:
                protected[key] = _redact_value(
                    item,
                    redact_secrets=redact_secrets,
                    counter=changes,
                )
        return protected
    if isinstance(value, list):
        return [
            _redact_value(item, redact_secrets=redact_secrets, counter=changes)
            for item in value
        ]
    if isinstance(value, str):
        if _looks_like_absolute_path(value):
            changes[0] += 1
            protected_value = _redacted_path(value)
        else:
            protected_value = _redact_embedded_paths(value, counter=changes)
        if redact_secrets:
            protected_value = _redact_embedded_secrets(protected_value, counter=changes)
        return protected_value
    return value


def _redacted_path(value: str) -> str:
    normalized = value.replace("\\", "/").rstrip("/")
    basename = normalized.rsplit("/", 1)[-1] or "root"
    return f"redacted://local/{basename}"


def _redact_embedded_paths(value: str, *, counter: list[int] | None = None) -> str:
    changes = counter if counter is not None else [0]

    def replace_file_uri(match: re.Match[str]) -> str:
        changes[0] += 1
        return _redacted_path(match.group("path"))

    def replace_quoted(match: re.Match[str]) -> str:
        changes[0] += 1
        quote = match.group("quote")
        return f"{quote}{_redacted_path(match.group('path'))}{quote}"

    def replace_unquoted(match: re.Match[str]) -> str:
        changes[0] += 1
        raw = match.group("path")
        path = raw.rstrip(".,;:)]}")
        trailing = raw[len(path) :]
        return _redacted_path(path) + trailing

    redacted = _FILE_URI.sub(replace_file_uri, value)
    redacted = _QUOTED_ABSOLUTE_PATH.sub(replace_quoted, redacted)
    return _UNQUOTED_ABSOLUTE_PATH.sub(replace_unquoted, redacted)


def _redact_embedded_secrets(value: str, *, counter: list[int]) -> str:
    def replace_assignment(match: re.Match[str]) -> str:
        counter[0] += 1
        return f"{match.group('name')}{match.group('separator')}[REDACTED]"

    def replace_secret(_match: re.Match[str]) -> str:
        counter[0] += 1
        return "[REDACTED]"

    protected = _SECRET_ASSIGNMENT.sub(replace_assignment, value)
    protected = _BEARER_SECRET.sub(replace_secret, protected)
    return _PREFIXED_SECRET.sub(replace_secret, protected)


def _scan_private_content(value: str, *, relative: str, scan_secrets: bool) -> None:
    if _FILE_URI.search(value) or _QUOTED_ABSOLUTE_PATH.search(value) or (
        _UNQUOTED_ABSOLUTE_PATH.search(value)
    ):
        raise BundleError(f"privacy scan found an absolute filesystem path in {relative}")
    unredacted_assignment = any(
        match.group("value") != "[REDACTED]"
        for match in _SECRET_ASSIGNMENT.finditer(value)
    )
    if scan_secrets and (
        unredacted_assignment
        or _BEARER_SECRET.search(value)
        or _PREFIXED_SECRET.search(value)
    ):
        raise BundleError(f"privacy scan found a credential-like value in {relative}")


def _verify_privacy_receipts(
    archive: zipfile.ZipFile,
    manifest: EvidenceBundleManifest,
    *,
    enforce_receipts: bool,
    max_member_bytes: int,
) -> None:
    profile = manifest.privacy_profile
    if enforce_receipts and profile is BundlePrivacyProfile.NONE:
        invalid = [
            record.path
            for record in manifest.files
            if record.privacy.scan_status != "not-run"
            or (record.privacy.redactions or 0) != 0
        ]
        if invalid:
            raise BundleError(
                "Profile none contains privacy-processing claims: " + ", ".join(invalid)
            )
        return

    for record in manifest.files:
        suffix = Path(record.path).suffix.lower()
        should_scan = profile is BundlePrivacyProfile.STRICT and (
            suffix in _STRICT_TEXT_SUFFIXES
        )
        should_scan = should_scan or (
            profile is BundlePrivacyProfile.STRUCTURED and suffix in _STRUCTURED_SUFFIXES
        )
        if not should_scan:
            continue
        if enforce_receipts and (
            record.privacy.scan_status != "passed"
            or record.privacy.status not in {"redacted", "scanned-clean"}
        ):
            raise BundleError(f"Missing passed privacy receipt for {record.path}")
        _scan_archive_text_member(
            archive,
            record.path,
            max_bytes=max_member_bytes,
            scan_secrets=profile is BundlePrivacyProfile.STRICT,
        )
    if profile is BundlePrivacyProfile.STRICT:
        _scan_archive_text_member(
            archive,
            "bundle-manifest.json",
            max_bytes=max_member_bytes,
            scan_secrets=True,
        )


def _scan_archive_text_member(
    archive: zipfile.ZipFile,
    name: str,
    *,
    max_bytes: int,
    scan_secrets: bool,
) -> None:
    decoder = codecs.getincrementaldecoder("utf-8")("strict")
    total = 0
    tail = ""
    try:
        with archive.open(name, "r") as stream:
            while True:
                chunk = stream.read(_HASH_CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise BundleError(
                        f"Privacy scan for {name} exceeded member limit {max_bytes}"
                    )
                value = tail + decoder.decode(chunk)
                _scan_private_content(
                    value,
                    relative=name,
                    scan_secrets=scan_secrets,
                )
                tail = value[-4096:]
            final = tail + decoder.decode(b"", final=True)
            if final:
                _scan_private_content(
                    final,
                    relative=name,
                    scan_secrets=scan_secrets,
                )
    except UnicodeDecodeError as exc:
        raise BundleError(f"Privacy-scanned member {name} is not valid UTF-8: {exc}") from exc


def _protect_audit(
    audit: SessionAuditRecord,
    profile: BundlePrivacyProfile,
) -> SessionAuditRecord:
    if profile is BundlePrivacyProfile.NONE:
        return audit
    protected = _redact_value(
        audit.model_dump(mode="python"),
        redact_secrets=profile is BundlePrivacyProfile.STRICT,
    )
    rendered = json.dumps(protected, ensure_ascii=False)
    _scan_private_content(
        rendered,
        relative="bundle-manifest.json audit",
        scan_secrets=profile is BundlePrivacyProfile.STRICT,
    )
    return SessionAuditRecord.model_validate(protected)


def _privacy_summary(files: list[BundleFileRecord]) -> BundlePrivacySummary:
    return BundlePrivacySummary(
        redacted_files=sum(record.privacy.status == "redacted" for record in files),
        scanned_files=sum(record.privacy.scan_status == "passed" for record in files),
        unscanned_files=sum(
            record.privacy.status in {"not-scanned", "legacy-unverified"}
            for record in files
        ),
        total_redactions=sum(record.privacy.redactions or 0 for record in files),
    )


def _privacy_scope(profile: BundlePrivacyProfile) -> str:
    if profile is BundlePrivacyProfile.STRICT:
        return (
            "Profile strict v1: JSON, JSONL, YAML, YML, TXT, LOG, HTML and CSV were "
            "redacted for absolute filesystem paths and credential-like values, then "
            "scanned fail-closed. Binary files were not content-scanned."
        )
    if profile is BundlePrivacyProfile.STRUCTURED:
        return (
            "Profile structured v1: absolute filesystem paths in JSON, JSONL, YAML and "
            "YML values were replaced and rescanned. Free-form text and secrets were not "
            "scanned."
        )
    return "Profile none v1: no content redaction or privacy scan was applied."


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
    if name == "job.json":
        return "job-journal"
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


def _validate_archive_members(
    members: list[zipfile.ZipInfo],
    *,
    container: str,
    allow_directories: bool,
) -> None:
    names = [member.filename for member in members]
    if len(names) != len(set(names)):
        raise BundleError(f"{container} contains duplicate archive member names")

    destinations: dict[tuple[str, ...], tuple[str, bool]] = {}
    for member in members:
        key = _validate_archive_name(member.filename)
        is_directory = member.is_dir()
        if is_directory and not allow_directories:
            raise BundleError(
                f"{container} contains an unsupported explicit directory entry: "
                f"{member.filename}"
            )
        previous = destinations.get(key)
        if previous is not None:
            raise BundleError(
                f"{container} member paths collide across supported filesystems: "
                f"{previous[0]} and {member.filename}"
            )
        destinations[key] = (member.filename, is_directory)

    for key, (name, _is_directory) in destinations.items():
        for length in range(1, len(key)):
            parent = destinations.get(key[:length])
            if parent is not None and not parent[1]:
                raise BundleError(
                    f"{container} file path conflicts with a child member: "
                    f"{parent[0]} and {name}"
                )


def _validate_archive_name(name: str) -> tuple[str, ...]:
    if not name or "\\" in name or name.startswith("/"):
        raise BundleError(f"Unsafe archive member path: {name}")
    trimmed = name[:-1] if name.endswith("/") else name
    parts = trimmed.split("/")
    if not trimmed or any(part in {"", ".", ".."} for part in parts):
        raise BundleError(f"Unsafe archive member path: {name}")
    for part in parts:
        if part.endswith((" ", ".")):
            raise BundleError(f"Unsafe archive member path: {name}")
        if any(ord(character) < 32 for character in part):
            raise BundleError(f"Unsafe archive member path: {name}")
        if any(character in _WINDOWS_FORBIDDEN_ARCHIVE_CHARS for character in part):
            raise BundleError(f"Unsafe archive member path: {name}")
        stem = part.split(".", maxsplit=1)[0].rstrip(" .").casefold()
        if stem in _WINDOWS_RESERVED_ARCHIVE_COMPONENTS:
            raise BundleError(f"Unsafe archive member path: {name}")
    return tuple(unicodedata.normalize("NFC", part).casefold() for part in parts)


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
