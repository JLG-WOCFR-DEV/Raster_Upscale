from __future__ import annotations

import json
import os
import platform
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import BinaryIO

from raster_upscale import __version__
from raster_upscale.env import getenv
from raster_upscale.image.io import sha256_file
from raster_upscale.manifests.schema import ArtifactSpec, ModelAssetSpec, ModelManifest
from raster_upscale.models.security import (
    ModelSecurityError,
    assess_model_artifact,
    scan_safetensors_file,
)
from raster_upscale.network import https_context
from raster_upscale.storage import write_json_atomic
from raster_upscale.workers.isolation import network_isolation_backend


class ModelAssetError(RuntimeError):
    """Raised when a managed model asset is missing, corrupt, or invalid."""


class LicenseAcceptanceError(ModelAssetError):
    """Raised when a checkpoint licence was not explicitly accepted."""


class IncompleteDownloadError(ModelAssetError):
    """Raised when a valid partial download can be resumed."""


class AssetState(StrEnum):
    UNMANAGED = "unmanaged"
    MISSING = "missing"
    VALID = "valid"
    CORRUPT = "corrupt"


@dataclass(frozen=True)
class AssetStatus:
    model_id: str
    state: AssetState
    path: Path | None
    expected_sha256: str | None
    actual_sha256: str | None = None
    expected_size_bytes: int | None = None
    actual_size_bytes: int | None = None
    reason: str | None = None


ProgressCallback = Callable[[int, int | None], None]
DEFAULT_MAX_DOWNLOAD_BYTES = 32 * 1024 * 1024 * 1024


def default_model_cache() -> Path:
    override = getenv("RASTER_UPSCALE_MODEL_DIR")
    if override:
        return Path(override).expanduser().resolve()

    system = platform.system()
    home = Path.home()
    if system == "Windows":
        base = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
        return (base / "Raster_Upscale" / "models").resolve()
    if system == "Darwin":
        return (home / "Library" / "Caches" / "Raster_Upscale" / "models").resolve()
    base = Path(os.environ.get("XDG_CACHE_HOME", home / ".cache"))
    return (base / "raster-upscale" / "models").resolve()


class ModelAssetStore:
    def __init__(
        self,
        root: Path | None = None,
        *,
        max_download_bytes: int = DEFAULT_MAX_DOWNLOAD_BYTES,
    ) -> None:
        if max_download_bytes < 1:
            raise ValueError("max_download_bytes must be positive")
        self.root = (root or default_model_cache()).expanduser().resolve()
        self.max_download_bytes = max_download_bytes

    def managed_artifact(self, manifest: ModelManifest) -> ArtifactSpec | None:
        artifact = manifest.checkpoint
        if artifact is None or not artifact.filename or not artifact.sha256:
            return None
        if Path(artifact.filename).name != artifact.filename:
            raise ModelAssetError(
                f"Manifest '{manifest.id}' has an unsafe checkpoint filename: "
                f"{artifact.filename!r}"
            )
        expected_hash = artifact.sha256.lower()
        if len(expected_hash) != 64 or any(c not in "0123456789abcdef" for c in expected_hash):
            raise ModelAssetError(
                f"Manifest '{manifest.id}' has an invalid SHA-256: {artifact.sha256!r}"
            )
        return artifact

    def managed_assets(
        self,
        manifest: ModelManifest,
        *,
        required_only: bool = True,
    ) -> list[ModelAssetSpec]:
        assets: list[ModelAssetSpec] = []
        for asset in manifest.assets:
            if required_only and not asset.required:
                continue
            self._validate_managed_artifact(manifest.id, asset)
            assets.append(asset)
        return assets

    def asset(self, manifest: ModelManifest, asset_id: str) -> ModelAssetSpec:
        try:
            asset = next(asset for asset in manifest.assets if asset.id == asset_id)
        except StopIteration:
            raise ModelAssetError(
                f"Model '{manifest.id}' does not declare asset '{asset_id}'"
            ) from None
        self._validate_managed_artifact(manifest.id, asset)
        return asset

    def path_for_asset(self, manifest: ModelManifest, asset_id: str) -> Path:
        asset = self.asset(manifest, asset_id)
        return self.root / manifest.id / str(asset.filename)

    def inspect_asset(
        self,
        manifest: ModelManifest,
        asset_id: str,
        *,
        verify_hash: bool = True,
    ) -> AssetStatus:
        asset = self.asset(manifest, asset_id)
        return self._inspect_path(
            manifest.id,
            self.path_for_asset(manifest, asset_id),
            asset,
            verify_hash=verify_hash,
        )

    def require_asset_directory(self, manifest: ModelManifest) -> Path:
        assets = self.managed_assets(manifest)
        if not assets:
            raise ModelAssetError(
                f"Model '{manifest.id}' has no locally managed required assets"
            )
        failures: list[str] = []
        for asset in assets:
            status = self.inspect_asset(manifest, asset.id, verify_hash=True)
            if status.state is not AssetState.VALID:
                failures.append(f"{asset.id}: {status.state.value} ({status.reason or 'not installed'})")
        if failures:
            raise ModelAssetError(
                f"Required assets for '{manifest.id}' are not verified: "
                + "; ".join(failures)
                + ". Install each with 'raster-upscale models install-asset'."
            )
        return self.root / manifest.id

    def verify_external_asset_directory(self, manifest: ModelManifest, directory: Path) -> Path:
        root = directory.expanduser().resolve()
        if not root.is_dir():
            raise ModelAssetError(f"Asset directory does not exist: {root}")
        assets = [asset for asset in self.managed_assets(manifest)]
        if not assets:
            raise ModelAssetError(
                f"Model '{manifest.id}' has no locally managed required assets"
            )
        failures: list[str] = []
        for asset in assets:
            if not asset.filename:
                failures.append(f"{asset.id}: missing filename in manifest")
                continue
            relative = Path(asset.filename)
            if relative.is_absolute() or ".." in relative.parts:
                failures.append(f"{asset.id}: path escapes asset directory")
                continue
            declared = root / relative
            if not declared.is_file():
                failures.append(f"{asset.id}: missing ({declared})")
                continue
            status = self._inspect_path(
                manifest.id,
                declared.resolve(),
                asset,
                verify_hash=True,
            )
            if status.state is not AssetState.VALID:
                failures.append(f"{asset.id}: {status.state.value} ({status.reason or 'invalid'})")
        if failures:
            raise ModelAssetError(
                f"Required assets for '{manifest.id}' are not verified in {root}: "
                + "; ".join(failures)
            )
        return root

    def install_asset(
        self,
        manifest: ModelManifest,
        asset_id: str,
        source_file: Path,
        *,
        accepted_license: str | None,
        force: bool = False,
    ) -> Path:
        asset = self.asset(manifest, asset_id)
        if accepted_license != asset.license:
            raise LicenseAcceptanceError(
                "Asset licence acceptance is required. Re-run with "
                f"--accept-license {asset.license!r}."
            )
        source = source_file.expanduser().resolve()
        if not source.is_file():
            raise ModelAssetError(f"Asset file does not exist: {source}")
        self._verify_candidate(source, asset)
        destination = self.path_for_asset(manifest, asset_id)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with self._lock(destination):
            if destination.exists() and not force:
                status = self.inspect_asset(manifest, asset_id)
                if status.state is AssetState.VALID:
                    return destination
                raise ModelAssetError(
                    f"Destination already exists but is not valid: {destination}; use --force"
                )
            temporary = destination.with_suffix(destination.suffix + ".installing")
            try:
                shutil.copyfile(source, temporary)
                self._verify_candidate(temporary, asset)
                os.replace(temporary, destination)
                self._write_receipt(
                    manifest,
                    destination,
                    acquisition="manual-install",
                    artifact=asset,
                    asset_id=asset.id,
                )
            finally:
                temporary.unlink(missing_ok=True)
        return destination

    def verify_assets(self, manifest: ModelManifest) -> list[AssetStatus]:
        statuses: list[AssetStatus] = []
        for asset in self.managed_assets(manifest):
            status = self.inspect_asset(manifest, asset.id, verify_hash=True)
            if status.state is AssetState.VALID and status.path is not None:
                self._write_receipt(
                    manifest,
                    status.path,
                    acquisition="verification",
                    artifact=asset,
                    asset_id=asset.id,
                )
            statuses.append(status)
        return statuses

    def path_for(self, manifest: ModelManifest) -> Path:
        artifact = self.managed_artifact(manifest)
        if artifact is None:
            raise ModelAssetError(
                f"Model '{manifest.id}' does not declare a managed checkpoint filename and SHA-256"
            )
        return self.root / manifest.id / str(artifact.filename)

    def inspect(self, manifest: ModelManifest, *, verify_hash: bool = True) -> AssetStatus:
        artifact = self.managed_artifact(manifest)
        if artifact is None:
            return AssetStatus(
                model_id=manifest.id,
                state=AssetState.UNMANAGED,
                path=None,
                expected_sha256=manifest.checkpoint.sha256 if manifest.checkpoint else None,
                reason="manifest does not declare both filename and SHA-256",
            )
        path = self.path_for(manifest)
        return self._inspect_path(
            manifest.id,
            path,
            artifact,
            verify_hash=verify_hash,
        )

    @staticmethod
    def _inspect_path(
        model_id: str,
        path: Path,
        artifact: ArtifactSpec,
        *,
        verify_hash: bool,
    ) -> AssetStatus:
        if not path.is_file():
            return AssetStatus(
                model_id=model_id,
                state=AssetState.MISSING,
                path=path,
                expected_sha256=artifact.sha256,
                expected_size_bytes=artifact.size_bytes,
            )
        actual_size = path.stat().st_size
        if artifact.size_bytes is not None and actual_size != artifact.size_bytes:
            return AssetStatus(
                model_id=model_id,
                state=AssetState.CORRUPT,
                path=path,
                expected_sha256=artifact.sha256,
                expected_size_bytes=artifact.size_bytes,
                actual_size_bytes=actual_size,
                reason="file size does not match the manifest",
            )
        actual_hash = sha256_file(path) if verify_hash else None
        if verify_hash and actual_hash != artifact.sha256.lower():
            return AssetStatus(
                model_id=model_id,
                state=AssetState.CORRUPT,
                path=path,
                expected_sha256=artifact.sha256,
                actual_sha256=actual_hash,
                expected_size_bytes=artifact.size_bytes,
                actual_size_bytes=actual_size,
                reason="SHA-256 does not match the manifest",
            )
        return AssetStatus(
            model_id=model_id,
            state=AssetState.VALID,
            path=path,
            expected_sha256=artifact.sha256,
            actual_sha256=actual_hash,
            expected_size_bytes=artifact.size_bytes,
            actual_size_bytes=actual_size,
        )

    def require(self, manifest: ModelManifest) -> Path:
        status = self.inspect(manifest)
        if status.state is AssetState.VALID and status.path is not None:
            return status.path
        if status.state is AssetState.MISSING:
            raise ModelAssetError(
                f"Managed checkpoint for '{manifest.id}' is not installed. Run: "
                f"raster-upscale models fetch {manifest.id} --accept-license "
                f"{manifest.checkpoint.license!r}"
            )
        if status.state is AssetState.CORRUPT:
            raise ModelAssetError(
                f"Managed checkpoint for '{manifest.id}' failed integrity verification: "
                f"{status.reason}. Remove or reinstall {status.path}."
            )
        raise ModelAssetError(f"Model '{manifest.id}' has no managed checkpoint")

    def verify(self, manifest: ModelManifest) -> AssetStatus:
        status = self.inspect(manifest, verify_hash=True)
        if status.state is AssetState.VALID and status.path is not None:
            self._write_receipt(manifest, status.path, acquisition="verification")
        return status

    def install(
        self,
        manifest: ModelManifest,
        source_file: Path,
        *,
        accepted_license: str | None,
        force: bool = False,
    ) -> Path:
        artifact = self._accepted_artifact(manifest, accepted_license)
        source = source_file.expanduser().resolve()
        if not source.is_file():
            raise ModelAssetError(f"Checkpoint file does not exist: {source}")
        self._verify_candidate(source, artifact)
        destination = self.path_for(manifest)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with self._lock(destination):
            if destination.exists() and not force:
                status = self.inspect(manifest)
                if status.state is AssetState.VALID:
                    return destination
                raise ModelAssetError(
                    f"Destination already exists but is not valid: {destination}; use --force"
                )
            temporary = destination.with_suffix(destination.suffix + ".installing")
            try:
                shutil.copyfile(source, temporary)
                self._verify_candidate(temporary, artifact)
                os.replace(temporary, destination)
                self._write_receipt(manifest, destination, acquisition="manual-install")
            finally:
                temporary.unlink(missing_ok=True)
        return destination

    def fetch(
        self,
        manifest: ModelManifest,
        *,
        accepted_license: str | None,
        force: bool = False,
        resume: bool = True,
        progress: ProgressCallback | None = None,
    ) -> Path:
        artifact = self._accepted_artifact(manifest, accepted_license)
        return self._fetch_artifact(
            manifest,
            artifact=artifact,
            destination=self.path_for(manifest),
            asset_id="checkpoint",
            force=force,
            resume=resume,
            progress=progress,
        )

    def fetch_asset(
        self,
        manifest: ModelManifest,
        asset_id: str,
        *,
        accepted_license: str | None,
        force: bool = False,
        resume: bool = True,
        progress: ProgressCallback | None = None,
    ) -> Path:
        asset = self.asset(manifest, asset_id)
        if accepted_license != asset.license:
            raise LicenseAcceptanceError(
                "Asset licence acceptance is required. Re-run with "
                f"--accept-license {asset.license!r}."
            )
        return self._fetch_artifact(
            manifest,
            artifact=asset,
            destination=self.path_for_asset(manifest, asset_id),
            asset_id=asset.id,
            force=force,
            resume=resume,
            progress=progress,
        )

    @staticmethod
    def download_url_for_artifact(artifact: ArtifactSpec) -> str:
        """Resolve a pinned Hugging Face repository asset without an SDK dependency."""
        parsed = urllib.parse.urlparse(artifact.source)
        path_parts = [part for part in parsed.path.split("/") if part]
        if (
            parsed.scheme == "https"
            and (parsed.hostname or "").lower() == "huggingface.co"
            and len(path_parts) == 2
            and artifact.revision
            and artifact.filename
        ):
            repository = "/".join(urllib.parse.quote(part, safe="") for part in path_parts)
            revision = urllib.parse.quote(str(artifact.revision), safe="")
            filename = urllib.parse.quote(artifact.filename, safe="")
            return (
                f"https://huggingface.co/{repository}/resolve/{revision}/{filename}"
                "?download=true"
            )
        return artifact.source

    def _fetch_artifact(
        self,
        manifest: ModelManifest,
        *,
        artifact: ArtifactSpec,
        destination: Path,
        asset_id: str,
        force: bool,
        resume: bool,
        progress: ProgressCallback | None,
    ) -> Path:
        source_url = self.download_url_for_artifact(artifact)
        source = urllib.parse.urlparse(source_url)
        if source.scheme != "https":
            raise ModelAssetError(
                f"Managed downloads require an HTTPS source, got: {source_url}"
            )
        target = f"'{manifest.id}/{asset_id}'"
        destination.parent.mkdir(parents=True, exist_ok=True)
        with self._lock(destination):
            if destination.exists() and not force:
                status = self._inspect_path(
                    manifest.id,
                    destination,
                    artifact,
                    verify_hash=True,
                )
                if status.state is AssetState.VALID:
                    return destination
                raise ModelAssetError(
                    f"Destination already exists but is not valid: {destination}; use --force"
                )
            temporary = destination.with_suffix(destination.suffix + ".part")
            partial_receipt = temporary.with_suffix(temporary.suffix + ".json")
            if not resume:
                temporary.unlink(missing_ok=True)
                partial_receipt.unlink(missing_ok=True)
            resume_offset, resume_etag = self._resume_state(
                temporary,
                partial_receipt,
                manifest=manifest,
                artifact=artifact,
                expected_source=source_url,
                hard_max_bytes=self.max_download_bytes,
            )
            headers = {"User-Agent": f"Upscale-Lab/{__version__} model-manager"}
            if resume_offset:
                headers["Range"] = f"bytes={resume_offset}-"
                if resume_etag:
                    headers["If-Range"] = resume_etag
            request = urllib.request.Request(
                source_url,
                headers=headers,
            )
            try:
                with urllib.request.urlopen(request, timeout=60, context=https_context()) as response:  # noqa: S310
                    geturl = getattr(response, "geturl", None)
                    final_url = geturl() if callable(geturl) else source_url
                    if urllib.parse.urlparse(final_url).scheme != "https":
                        raise ModelAssetError(
                            f"Managed download redirected to a non-HTTPS source for {target}"
                        )
                    response_status = getattr(response, "status", None)
                    if resume_offset and response_status != 206:
                        resume_offset = 0
                        temporary.unlink(missing_ok=True)
                    elif resume_offset:
                        content_range = response.headers.get("Content-Range")
                        expected_prefix = f"bytes {resume_offset}-"
                        if not content_range or not content_range.startswith(expected_prefix):
                            raise ModelAssetError(
                                "Resume response has an invalid Content-Range for "
                                f"{target}: {content_range!r}"
                            )
                    raw_total = response.headers.get("Content-Length")
                    response_bytes = (
                        int(raw_total) if raw_total and raw_total.isdigit() else None
                    )
                    total = (
                        resume_offset + response_bytes
                        if response_bytes is not None
                        else None
                    )
                    max_bytes = artifact.size_bytes
                    if max_bytes is not None and max_bytes > self.max_download_bytes:
                        raise ModelAssetError(
                            f"Declared checkpoint size {max_bytes} exceeds download limit "
                            f"{self.max_download_bytes} for {target}"
                        )
                    if total is not None and total > self.max_download_bytes:
                        raise ModelAssetError(
                            f"Download Content-Length {total} exceeds download limit "
                            f"{self.max_download_bytes} for {target}"
                        )
                    if max_bytes is not None and total is not None and total != max_bytes:
                        raise ModelAssetError(
                            f"Download Content-Length {total} does not match declared "
                            f"size {max_bytes} for {target}"
                        )
                    response_etag = response.headers.get("ETag") or resume_etag
                    write_json_atomic(
                        partial_receipt,
                        {
                            "schema_version": 1,
                            "model_id": manifest.id,
                            "source": source_url,
                            "sha256": artifact.sha256,
                            "size_bytes": artifact.size_bytes,
                            "etag": response_etag,
                        },
                    )
                    self._copy_download(
                        response,
                        temporary,
                        total=total if total is not None else max_bytes,
                        max_bytes=max_bytes,
                        hard_max_bytes=self.max_download_bytes,
                        progress=progress,
                        initial_bytes=resume_offset,
                    )
            except IncompleteDownloadError as exc:
                raise ModelAssetError(
                    f"Could not complete model download for {target}: {exc}; "
                    "the verified partial download was kept for the next fetch"
                ) from exc
            except ModelAssetError:
                temporary.unlink(missing_ok=True)
                partial_receipt.unlink(missing_ok=True)
                raise
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                raise ModelAssetError(
                    f"Could not download model asset for {target}: {exc}; "
                    "the verified partial download was kept for the next fetch"
                ) from exc
            try:
                self._verify_candidate(temporary, artifact)
            except ModelAssetError:
                temporary.unlink(missing_ok=True)
                partial_receipt.unlink(missing_ok=True)
                raise
            os.replace(temporary, destination)
            partial_receipt.unlink(missing_ok=True)
            self._write_receipt(
                manifest,
                destination,
                acquisition="download",
                artifact=artifact,
                asset_id=asset_id,
            )
        return destination

    def remove(self, manifest: ModelManifest) -> bool:
        paths = (
            [
                self.path_for_asset(manifest, asset.id)
                for asset in self.managed_assets(manifest, required_only=False)
            ]
            if manifest.assets
            else [self.path_for(manifest)]
        )
        existed = any(path.exists() for path in paths)
        for path in paths:
            path.unlink(missing_ok=True)
            path.with_suffix(path.suffix + ".receipt.json").unlink(missing_ok=True)
        with suppress(OSError):
            (self.root / manifest.id).rmdir()
        return existed

    @staticmethod
    def _validate_managed_artifact(model_id: str, artifact: ArtifactSpec) -> None:
        if not artifact.filename or not artifact.sha256:
            raise ModelAssetError(
                f"Manifest '{model_id}' asset is not locally manageable without filename and SHA-256"
            )
        if Path(artifact.filename).name != artifact.filename:
            raise ModelAssetError(
                f"Manifest '{model_id}' has an unsafe asset filename: {artifact.filename!r}"
            )
        expected_hash = artifact.sha256.lower()
        if len(expected_hash) != 64 or any(c not in "0123456789abcdef" for c in expected_hash):
            raise ModelAssetError(
                f"Manifest '{model_id}' has an invalid SHA-256: {artifact.sha256!r}"
            )

    def _accepted_artifact(
        self,
        manifest: ModelManifest,
        accepted_license: str | None,
    ) -> ArtifactSpec:
        artifact = self.managed_artifact(manifest)
        if artifact is None:
            raise ModelAssetError(f"Model '{manifest.id}' has no managed checkpoint")
        if accepted_license != artifact.license:
            raise LicenseAcceptanceError(
                f"Checkpoint licence acceptance is required. Re-run with "
                f"--accept-license {artifact.license!r}."
            )
        return artifact

    @staticmethod
    def _verify_candidate(path: Path, artifact: ArtifactSpec) -> None:
        actual_size = path.stat().st_size
        if artifact.size_bytes is not None and actual_size != artifact.size_bytes:
            raise ModelAssetError(
                f"Checkpoint size mismatch: expected {artifact.size_bytes}, got {actual_size}"
            )
        actual_hash = sha256_file(path)
        if actual_hash != artifact.sha256.lower():
            raise ModelAssetError(
                f"Checkpoint SHA-256 mismatch: expected {artifact.sha256}, got {actual_hash}"
            )
        if artifact.serialization == "safetensors" or path.suffix.lower() == ".safetensors":
            try:
                scan_safetensors_file(path)
            except ModelSecurityError as exc:
                raise ModelAssetError(f"Checkpoint security scan failed: {exc}") from exc

    @staticmethod
    def _copy_download(
        source: BinaryIO,
        destination: Path,
        *,
        total: int | None,
        max_bytes: int | None,
        hard_max_bytes: int = DEFAULT_MAX_DOWNLOAD_BYTES,
        progress: ProgressCallback | None,
        initial_bytes: int = 0,
    ) -> None:
        if initial_bytes < 0:
            raise ValueError("initial_bytes cannot be negative")
        downloaded = initial_bytes
        mode = "ab" if initial_bytes else "wb"
        with destination.open(mode) as output:
            if progress is not None and initial_bytes:
                progress(downloaded, total)
            while chunk := source.read(1024 * 1024):
                downloaded += len(chunk)
                if max_bytes is not None and downloaded > max_bytes:
                    raise ModelAssetError(
                        f"Download exceeded declared size of {max_bytes} bytes "
                        f"(received at least {downloaded})"
                    )
                if downloaded > hard_max_bytes:
                    raise ModelAssetError(
                        f"Download exceeded hard download limit of {hard_max_bytes} bytes "
                        f"(received at least {downloaded})"
                    )
                output.write(chunk)
                if progress is not None:
                    progress(downloaded, total)
            output.flush()
            os.fsync(output.fileno())
        if max_bytes is not None and downloaded != max_bytes:
            raise IncompleteDownloadError(
                f"Download size mismatch: expected {max_bytes} bytes, got {downloaded}"
            )

    @staticmethod
    def _resume_state(
        partial: Path,
        receipt: Path,
        *,
        manifest: ModelManifest,
        artifact: ArtifactSpec,
        expected_source: str | None = None,
        hard_max_bytes: int,
    ) -> tuple[int, str | None]:
        if not partial.exists() and not receipt.exists():
            return 0, None
        try:
            if partial.is_symlink() or not partial.is_file():
                raise ValueError("partial download is not a regular file")
            metadata = json.loads(receipt.read_text(encoding="utf-8"))
            size = partial.stat().st_size
            if metadata.get("model_id") != manifest.id:
                raise ValueError("partial download model id differs")
            if metadata.get("source") != (expected_source or artifact.source):
                raise ValueError("partial download source differs")
            if metadata.get("sha256") != artifact.sha256:
                raise ValueError("partial download SHA-256 target differs")
            if metadata.get("size_bytes") != artifact.size_bytes:
                raise ValueError("partial download size target differs")
            if size > hard_max_bytes or (
                artifact.size_bytes is not None and size >= artifact.size_bytes
            ):
                raise ValueError("partial download size is invalid")
            etag = metadata.get("etag")
            return size, str(etag) if etag else None
        except (OSError, ValueError, TypeError):
            partial.unlink(missing_ok=True)
            receipt.unlink(missing_ok=True)
            return 0, None

    @staticmethod
    def _write_receipt(
        manifest: ModelManifest,
        checkpoint: Path,
        *,
        acquisition: str,
        artifact: ArtifactSpec | None = None,
        asset_id: str = "checkpoint",
    ) -> None:
        artifact = artifact or manifest.checkpoint
        try:
            security = assess_model_artifact(
                checkpoint,
                manifest,
                isolation_backend=network_isolation_backend(),
                artifact=artifact,
            ).to_dict()
        except ModelSecurityError as exc:
            raise ModelAssetError(f"Checkpoint security assessment failed: {exc}") from exc
        receipt = {
            "schema_version": 1,
            "model_id": manifest.id,
            "asset_id": asset_id,
            "checkpoint": str(checkpoint),
            "sha256": sha256_file(checkpoint),
            "size_bytes": checkpoint.stat().st_size,
            "file_mtime_ns": checkpoint.stat().st_mtime_ns,
            "source": artifact.source if artifact else None,
            "license": artifact.license if artifact else None,
            "acquisition": acquisition,
            "installed_at": datetime.now(UTC).isoformat(),
            "security": security,
        }
        write_json_atomic(
            checkpoint.with_suffix(checkpoint.suffix + ".receipt.json"),
            receipt,
        )

    # Stale lock files left by a killed process block installs forever without recovery.
    _LOCK_STALE_SECONDS = 6 * 60 * 60

    @contextmanager
    def _lock(self, destination: Path) -> Iterator[None]:
        lock_path = destination.with_suffix(destination.suffix + ".lock")
        self._acquire_lock_file(lock_path)
        try:
            yield
        finally:
            lock_path.unlink(missing_ok=True)

    def _acquire_lock_file(self, lock_path: Path) -> None:
        for attempt in range(2):
            try:
                descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if attempt == 0 and self._clear_stale_lock(lock_path):
                    continue
                raise ModelAssetError(
                    f"Another model operation appears to be active: {lock_path}"
                ) from None
            try:
                os.write(
                    descriptor,
                    f"pid={os.getpid()} time={time.time()}\n".encode(),
                )
            finally:
                os.close(descriptor)
            return

    def _clear_stale_lock(self, lock_path: Path) -> bool:
        try:
            content = lock_path.read_text(encoding="utf-8", errors="replace")
            age_seconds = time.time() - lock_path.stat().st_mtime
        except OSError:
            return False

        pid: int | None = None
        for token in content.replace("\n", " ").split():
            if token.startswith("pid="):
                raw = token.removeprefix("pid=")
                if raw.isdigit():
                    pid = int(raw)

        stale = False
        if pid is not None and not self._pid_is_alive(pid) or age_seconds > self._LOCK_STALE_SECONDS:
            stale = True

        if not stale:
            return False
        try:
            lock_path.unlink()
        except OSError:
            return False
        return True

    @staticmethod
    def _pid_is_alive(pid: int) -> bool:
        if pid <= 0:
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            # Process exists but belongs to another user.
            return True
        except OSError:
            return False
        return True
