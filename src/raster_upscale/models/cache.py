from __future__ import annotations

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
from raster_upscale.manifests.schema import ArtifactSpec, ModelManifest
from raster_upscale.models.security import (
    ModelSecurityError,
    assess_model_artifact,
    scan_safetensors_file,
)
from raster_upscale.storage import write_json_atomic
from raster_upscale.workers.isolation import network_isolation_backend


class ModelAssetError(RuntimeError):
    """Raised when a managed model asset is missing, corrupt, or invalid."""


class LicenseAcceptanceError(ModelAssetError):
    """Raised when a checkpoint licence was not explicitly accepted."""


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
        if not path.is_file():
            return AssetStatus(
                model_id=manifest.id,
                state=AssetState.MISSING,
                path=path,
                expected_sha256=artifact.sha256,
                expected_size_bytes=artifact.size_bytes,
            )
        actual_size = path.stat().st_size
        if artifact.size_bytes is not None and actual_size != artifact.size_bytes:
            return AssetStatus(
                model_id=manifest.id,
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
                model_id=manifest.id,
                state=AssetState.CORRUPT,
                path=path,
                expected_sha256=artifact.sha256,
                actual_sha256=actual_hash,
                expected_size_bytes=artifact.size_bytes,
                actual_size_bytes=actual_size,
                reason="SHA-256 does not match the manifest",
            )
        return AssetStatus(
            model_id=manifest.id,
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
        progress: ProgressCallback | None = None,
    ) -> Path:
        artifact = self._accepted_artifact(manifest, accepted_license)
        source = urllib.parse.urlparse(artifact.source)
        if source.scheme != "https":
            raise ModelAssetError(
                f"Managed downloads require an HTTPS source, got: {artifact.source}"
            )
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
            temporary = destination.with_suffix(destination.suffix + ".part")
            temporary.unlink(missing_ok=True)
            try:
                request = urllib.request.Request(
                    artifact.source,
                    headers={"User-Agent": f"Upscale-Lab/{__version__} model-manager"},
                )
                try:
                    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                        raw_total = response.headers.get("Content-Length")
                        total = int(raw_total) if raw_total and raw_total.isdigit() else None
                        max_bytes = artifact.size_bytes
                        if max_bytes is not None and max_bytes > self.max_download_bytes:
                            raise ModelAssetError(
                                f"Declared checkpoint size {max_bytes} exceeds download limit "
                                f"{self.max_download_bytes} for '{manifest.id}'"
                            )
                        if total is not None and total > self.max_download_bytes:
                            raise ModelAssetError(
                                f"Download Content-Length {total} exceeds download limit "
                                f"{self.max_download_bytes} for '{manifest.id}'"
                            )
                        if max_bytes is not None and total is not None and total != max_bytes:
                            raise ModelAssetError(
                                f"Download Content-Length {total} does not match declared "
                                f"size {max_bytes} for '{manifest.id}'"
                            )
                        self._copy_download(
                            response,
                            temporary,
                            total=total if total is not None else max_bytes,
                            max_bytes=max_bytes,
                            hard_max_bytes=self.max_download_bytes,
                            progress=progress,
                        )
                except ModelAssetError:
                    raise
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    raise ModelAssetError(
                        f"Could not download checkpoint for '{manifest.id}': {exc}"
                    ) from exc
                self._verify_candidate(temporary, artifact)
                os.replace(temporary, destination)
                self._write_receipt(manifest, destination, acquisition="download")
            finally:
                temporary.unlink(missing_ok=True)
        return destination

    def remove(self, manifest: ModelManifest) -> bool:
        path = self.path_for(manifest)
        existed = path.exists()
        path.unlink(missing_ok=True)
        path.with_suffix(path.suffix + ".receipt.json").unlink(missing_ok=True)
        with suppress(OSError):
            path.parent.rmdir()
        return existed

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
    ) -> None:
        downloaded = 0
        with destination.open("wb") as output:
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
            raise ModelAssetError(
                f"Download size mismatch: expected {max_bytes} bytes, got {downloaded}"
            )

    @staticmethod
    def _write_receipt(manifest: ModelManifest, checkpoint: Path, *, acquisition: str) -> None:
        artifact = manifest.checkpoint
        try:
            security = assess_model_artifact(
                checkpoint,
                manifest,
                isolation_backend=network_isolation_backend(),
            ).to_dict()
        except ModelSecurityError as exc:
            raise ModelAssetError(f"Checkpoint security assessment failed: {exc}") from exc
        receipt = {
            "schema_version": 1,
            "model_id": manifest.id,
            "checkpoint": str(checkpoint),
            "sha256": sha256_file(checkpoint),
            "size_bytes": checkpoint.stat().st_size,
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
