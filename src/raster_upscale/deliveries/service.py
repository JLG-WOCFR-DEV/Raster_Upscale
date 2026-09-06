from __future__ import annotations

import hashlib
import os
import shutil
import stat
import uuid
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Literal, cast

from PIL import Image
from PIL import __version__ as pillow_version

from raster_upscale.batch.delivery import (
    encode_delivery_atomic,
    resolve_delivery_spec,
    verify_delivery_artifact,
)
from raster_upscale.batch.geometry import resolve_batch_geometry
from raster_upscale.batch.naming import portable_name_key, render_output_name
from raster_upscale.batch.schema import DeliveryFormat
from raster_upscale.deliveries.schema import (
    MAX_DELIVERY_PIXELS,
    DeliveryIntent,
    DeliveryItem,
    DeliveryPlan,
    DeliverySetRecord,
    DeliverySetRequest,
    DeliveryWarning,
    MasterIdentity,
    PlannedDelivery,
    intent_hash,
    master_transformation,
)
from raster_upscale.image.io import ImageMetadata, inspect_image, sha256_file
from raster_upscale.image.native import MAX_NATIVE_PIXELS
from raster_upscale.image.png16 import read_png16, write_png16
from raster_upscale.image.precision import resize_native16
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.progress import ProgressCallback, ProgressTracker
from raster_upscale.runs.schema import RunRecord, RunStatus
from raster_upscale.storage import write_json_atomic

MAX_REQUEST_BYTES = 128 * 1024
MAX_RECORD_BYTES = 8 * 1024 * 1024


def _regular_file(path: Path) -> None:
    if path.is_symlink() or not path.is_file():
        raise ValueError("delivery input must be a regular file, not a symbolic link")


def _read_bytes(path: Path, limit: int) -> bytes:
    _regular_file(path)
    with path.open("rb") as stream:
        payload = stream.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("delivery document exceeds its byte limit")
    return payload


def load_delivery_request(path: Path) -> DeliverySetRequest:
    return DeliverySetRequest.model_validate_json(_read_bytes(path, MAX_REQUEST_BYTES))


def _confined_file(root: Path, relative: str) -> Path:
    parts = PurePosixPath(relative)
    if parts.is_absolute() or not parts.parts or ".." in parts.parts or "\\" in relative:
        raise ValueError("delivery evidence artifact escapes its run directory")
    path = root
    for part in parts.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("delivery evidence artifact traverses a symbolic link")
    _regular_file(path)
    return path


def _master_identity(run_path: Path) -> MasterIdentity:
    if run_path.is_dir():
        run_path = run_path / "run.json"
    _regular_file(run_path)
    run_path = run_path.resolve()
    payload = _read_bytes(run_path, MAX_RECORD_BYTES)
    run = RunRecord.model_validate_json(payload)
    if run.status is not RunStatus.SUCCEEDED or run.output is None or run.geometry is None:
        raise ValueError("deliveries require a successful run with canonical output evidence")
    relative = run.artifacts.get("output")
    if not relative:
        raise ValueError("run has no canonical output artifact")
    canonical = _confined_file(run_path.parent, relative)
    metadata = inspect_image(canonical)
    _validate_master_metadata(run, metadata)
    name = PurePosixPath(run.request.source_path.replace("\\", "/")).stem
    if metadata.bit_depth not in {8, 16}:
        raise ValueError("delivery master bit depth must be 8 or 16")
    return MasterIdentity(
        run_path=str(run_path),
        run_sha256=hashlib.sha256(payload).hexdigest(),
        run_id=run.run_id,
        path=str(canonical),
        sha256=metadata.sha256,
        source_name=name,
        width=metadata.width,
        height=metadata.height,
        mode=cast(Literal["L", "LA", "RGB", "RGBA"], metadata.mode),
        bit_depth=cast(Literal[8, 16], metadata.bit_depth),
        has_alpha=metadata.has_alpha,
        icc_profile_sha256=metadata.icc_profile_sha256,
        bytes=canonical.stat().st_size,
    )


def _validate_master_metadata(run: RunRecord, metadata: ImageMetadata) -> None:
    if run.status is not RunStatus.SUCCEEDED or run.output is None or run.geometry is None:
        raise ValueError("deliveries require a successful run with canonical output evidence")
    if metadata.sha256 != run.output.get("sha256"):
        raise ValueError("canonical master SHA-256 differs from its run evidence")
    if (
        metadata.width != run.geometry.target_width
        or metadata.height != run.geometry.target_height
        or metadata.width != run.output.get("width")
        or metadata.height != run.output.get("height")
        or metadata.mode != run.output.get("mode")
        or metadata.icc_profile_sha256 != run.output.get("icc_profile_sha256")
    ):
        raise ValueError("canonical master metadata differs from its run evidence")
    if (
        metadata.format != "PNG"
        or metadata.bit_depth not in {8, 16}
        or metadata.mode not in {"L", "LA", "RGB", "RGBA"}
    ):
        raise ValueError("delivery master must be a verified 8-bit or 16-bit L/LA/RGB/RGBA PNG")
    if metadata.bit_depth == 16 and metadata.mode not in {"RGB", "RGBA"}:
        raise ValueError("native16 delivery master currently admits RGB/RGBA only")
    if metadata.exif_orientation not in {None, 1}:
        raise ValueError("delivery master requires normalized orientation")
    pixel_limit = MAX_NATIVE_PIXELS if metadata.bit_depth == 16 else MAX_DELIVERY_PIXELS
    if metadata.width * metadata.height > pixel_limit:
        raise ValueError(
            "native16 master exceeds 16,777,216 pixels"
            if metadata.bit_depth == 16
            else "master exceeds the current 100 MP local delivery budget"
        )


def _output_root(value: str) -> Path:
    root = Path(value).expanduser()
    if root.is_symlink():
        raise ValueError("delivery destination cannot be a symbolic link")
    root = root.resolve()
    ancestor = root
    while not ancestor.exists():
        ancestor = ancestor.parent
    if not ancestor.is_dir():
        raise ValueError("delivery destination requires a directory")
    return root


def _occupied_names(root: Path) -> set[str]:
    occupied: set[str] = set()
    if root.exists():
        for index, item in enumerate(root.iterdir()):
            if index >= 50_000:
                raise ValueError(
                    "destination contains too many entries; choose a dedicated export folder"
                )
            occupied.add(portable_name_key(item.name))
    return occupied


def build_delivery_plan(request: DeliverySetRequest) -> DeliveryPlan:
    # Revalidate mutable Python callers as strictly as a new request document.
    request = DeliverySetRequest.model_validate_json(request.model_dump_json())
    master = _master_identity(Path(request.source_run).expanduser())
    root = _output_root(request.output_directory)
    if root.is_relative_to(Path(master.run_path).parent):
        raise ValueError("delivery destination must be outside the canonical run directory")
    evidence = root / ".raster-upscale-evidence"
    if evidence.is_symlink() or (evidence.exists() and not evidence.is_dir()):
        raise ValueError("delivery evidence requires a directory, not a symbolic link")
    request = request.model_copy(
        update={"source_run": master.run_path, "output_directory": str(root)}
    )
    occupied = _occupied_names(root)
    targets: list[PlannedDelivery] = []
    max_pixels = master.width * master.height
    disk_floor = master.bytes + MAX_RECORD_BYTES
    for index, target in enumerate(request.targets, 1):
        geometry = resolve_batch_geometry(
            target.geometry, source_width=master.width, source_height=master.height
        )
        pixels = geometry.target_width * geometry.target_height
        spec = resolve_delivery_spec(
            output_format=target.format, quality=target.quality, bit_depth=target.bit_depth
        )
        if spec.bit_depth != master.bit_depth:
            raise ValueError(
                "delivery bit depth must match the verified master; silent conversion is refused"
            )
        pixel_limit = MAX_NATIVE_PIXELS if master.bit_depth == 16 else MAX_DELIVERY_PIXELS
        if pixels > pixel_limit:
            raise ValueError(
                "native16 target exceeds 16,777,216 pixels"
                if master.bit_depth == 16
                else "target exceeds the current 100 MP local delivery budget"
            )
        if master.bit_depth == 16 and geometry.physical_output:
            raise ValueError("native16 delivery does not yet carry verified PPI metadata")
        max_pixels = max(max_pixels, pixels)
        if master.has_alpha and spec.alpha_policy == "reject":
            raise ValueError("JPEG delivery rejects alpha; choose PNG, WebP, or TIFF")
        if geometry.physical_output and spec.format is DeliveryFormat.WEBP:
            raise ValueError("WebP delivery cannot carry verified PPI metadata")
        filename = render_output_name(
            target.name_template,
            name=master.source_name,
            width=geometry.target_width,
            height=geometry.target_height,
            index=index,
            extension=spec.extension,
        )
        original_name = filename
        for suffix in range(2, 10_001):
            if portable_name_key(filename) not in occupied:
                break
            if request.conflict_policy == "fail":
                raise ValueError("delivery filename collision")
            filename = render_output_name(
                "{name}",
                name=f"{original_name.removesuffix(spec.extension)}-{suffix}",
                width=geometry.target_width,
                height=geometry.target_height,
                index=index,
                extension=spec.extension,
            )
        else:
            raise ValueError("cannot allocate a distinct delivery filename")
        occupied.add(portable_name_key(filename))
        warnings: list[DeliveryWarning] = []
        if geometry.target_width > master.width or geometry.target_height > master.height:
            warnings.append("larger-than-master")
        if geometry.aspect_ratio_changed:
            warnings.append("aspect-ratio-changed")
        targets.append(
            PlannedDelivery(
                id=target.id,
                destination=str(root / filename),
                geometry=geometry,
                delivery_spec=spec,
                transform="unchanged-pixels"
                if (geometry.target_width, geometry.target_height) == (master.width, master.height)
                else "lanczos-resample",
                warnings=warnings,
            )
        )
        disk_floor += pixels * (8 if master.bit_depth == 16 else 4)
    bytes_per_pixel = 8 if master.bit_depth == 16 else 4
    intent = DeliveryIntent(
        request=request,
        master=master,
        targets=targets,
        pixel_memory_floor_bytes=max_pixels * bytes_per_pixel * 3,
        disk_floor_bytes=disk_floor + max_pixels * bytes_per_pixel * 2,
        resampler=(
            "native16-planar-lanczos-v1"
            if master.bit_depth == 16
            else "pillow-lanczos-no-reducing-gap-v1"
        ),
        pillow_version=pillow_version,
    )
    return DeliveryPlan(
        schema_version=request.schema_version,
        plan_hash=intent_hash(intent),
        intent=intent,
    )


def _private_directory(parent: Path, name: str) -> Path:
    path = parent / name
    if path.is_symlink():
        raise ValueError("delivery evidence directory cannot be a symbolic link")
    path.mkdir(mode=0o700, exist_ok=True)
    if not path.is_dir():
        raise ValueError("delivery evidence requires a directory")
    return path


def _snapshot(source: Path, destination: Path, *, expected_hash: str, size_limit: int) -> None:
    descriptor = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    digest = hashlib.sha256()
    size = 0
    with os.fdopen(descriptor, "rb") as reader:
        if not stat.S_ISREG(os.fstat(reader.fileno()).st_mode):
            raise ValueError("delivery snapshot source must be a regular file")
        with destination.open("xb") as writer:
            while chunk := reader.read(min(1024 * 1024, size_limit - size + 1)):
                size += len(chunk)
                if size > size_limit:
                    raise ValueError("master changed while preparing its immutable snapshot")
                digest.update(chunk)
                writer.write(chunk)
            writer.flush()
            os.fsync(writer.fileno())
    if digest.hexdigest() != expected_hash:
        raise ValueError("master or run SHA-256 changed while preparing the snapshot")


def _persist(record: DeliverySetRecord, directory: Path) -> None:
    verified = DeliverySetRecord.model_validate(record.model_dump(mode="json"))
    write_json_atomic(directory / "delivery-set.json", verified.model_dump(mode="json"))


def execute_delivery_plan(
    request: DeliverySetRequest,
    *,
    expected_plan_hash: str,
    cancellation: CancellationToken | None = None,
    progress: ProgressCallback | None = None,
) -> tuple[DeliverySetRecord, Path]:
    tracker = ProgressTracker(progress, min_eta_samples=9)
    tracker.begin("delivery-preflight", message="Verify the approved master and destinations")
    plan = build_delivery_plan(request)
    if plan.plan_hash != expected_plan_hash:
        raise ValueError("delivery plan changed; preview and confirm the exact outputs again")
    token = cancellation or CancellationToken()
    token.raise_if_requested()
    root = Path(plan.intent.request.output_directory)
    ancestor = root
    while not ancestor.exists():
        ancestor = ancestor.parent
    if shutil.disk_usage(ancestor).free < plan.intent.disk_floor_bytes:
        raise ValueError("insufficient free disk space for delivery snapshots and outputs")
    root.mkdir(parents=True, exist_ok=True)
    evidence = _private_directory(root, ".raster-upscale-evidence")
    set_id = f"delivery-{uuid.uuid4().hex}"
    directory = evidence / set_id
    directory.mkdir(mode=0o700)
    artifacts = _private_directory(directory, "artifacts")
    record = DeliverySetRecord(
        schema_version=plan.schema_version,
        set_id=set_id,
        created_at=datetime.now(UTC),
        plan=plan,
        items=[DeliveryItem(id=target.id) for target in plan.intent.targets],
    )
    _persist(record, directory)
    try:
        tracker.begin("delivery-snapshot", message="Copy and verify the source evidence")
        _snapshot(
            Path(plan.intent.master.run_path),
            directory / record.run_snapshot,
            expected_hash=plan.intent.master.run_sha256,
            size_limit=MAX_RECORD_BYTES,
        )
        master = directory / record.master_snapshot
        _snapshot(
            Path(plan.intent.master.path),
            master,
            expected_hash=plan.intent.master.sha256,
            size_limit=plan.intent.master.bytes,
        )
        record.snapshot_status = "verified"
        _persist(record, directory)
        tracker.begin("delivery-encode", total=len(record.items), unit="deliveries")
        for index, (item, target) in enumerate(
            zip(record.items, plan.intent.targets, strict=True), 1
        ):
            token.raise_if_requested()
            resized = artifacts / f"{item.id}-resized.png"
            try:
                canonical = master
                if target.transform == "lanczos-resample":
                    if target.delivery_spec.bit_depth == 16:
                        native = read_png16(master)
                        scaled = resize_native16(
                            native,
                            width=target.geometry.target_width,
                            height=target.geometry.target_height,
                        )
                        write_png16(
                            resized,
                            scaled.image.pixels,
                            icc_profile=scaled.image.icc_profile,
                        )
                    else:
                        with Image.open(master) as image:
                            image.load()
                            profile = image.info.get("icc_profile")
                            pillow_scaled = image.resize(
                                (target.geometry.target_width, target.geometry.target_height),
                                Image.Resampling.LANCZOS,
                            )
                            pillow_scaled.info.clear()
                            pillow_scaled.save(
                                resized,
                                format="PNG",
                                **({"icc_profile": profile} if profile else {}),
                            )
                            pillow_scaled.close()
                    canonical = resized
                token.raise_if_requested()
                destination = Path(target.destination)
                if portable_name_key(destination.name) in _occupied_names(root):
                    raise ValueError("delivery destination became occupied after approval")
                ppi = (
                    target.geometry.physical_output.get("ppi")
                    if target.geometry.physical_output
                    else None
                )
                artifact = encode_delivery_atomic(
                    canonical,
                    destination,
                    target.delivery_spec,
                    resolution_ppi=ppi,
                    overwrite=False,
                )
                artifact.transformations.insert(0, master_transformation(plan.intent, target))
                item.delivery = artifact
                item.status = "succeeded"
            except (OSError, ValueError, RuntimeError) as error:
                if isinstance(error, JobInterrupted):
                    raise
                item.status = "failed"
                item.error = f"{type(error).__name__}: {error}"[:2048]
            finally:
                resized.unlink(missing_ok=True)
            _persist(record, directory)
            tracker.update(index, message=f"{item.id}: {item.status}")
    except (OSError, ValueError, JobInterrupted) as error:
        record.error = f"{type(error).__name__}: {error}"[:2048]
        if record.snapshot_status == "pending":
            record.snapshot_status = "failed"
        for item in record.items:
            if item.status == "pending":
                item.status = "cancelled" if isinstance(error, JobInterrupted) else "failed"
                item.error = record.error
    successes = sum(item.status == "succeeded" for item in record.items)
    record.status = (
        "succeeded"
        if successes == len(record.items)
        else "partial"
        if successes
        else "cancelled"
        if token.requested
        else "failed"
    )
    record.completed_at = datetime.now(UTC)
    _persist(record, directory)
    return record, directory


def inspect_delivery_set(directory: Path) -> DeliverySetRecord:
    if directory.is_symlink():
        raise ValueError("delivery evidence directory cannot be a symbolic link")
    directory = directory.resolve()
    record = DeliverySetRecord.model_validate_json(
        _read_bytes(directory / "delivery-set.json", MAX_RECORD_BYTES)
    )
    if record.status == "running":
        raise ValueError("delivery set is not terminal; inspect its journal before retrying")
    if record.snapshot_status == "failed":
        # This is a failed preparation journal, never a claim of verified output.
        return record
    master = _confined_file(directory, record.master_snapshot)
    run = _confined_file(directory, record.run_snapshot)
    if (
        sha256_file(master) != record.plan.intent.master.sha256
        or sha256_file(run) != record.plan.intent.master.run_sha256
    ):
        raise ValueError("delivery source snapshot SHA-256 differs from the approved plan")
    parent = RunRecord.model_validate_json(_read_bytes(run, MAX_RECORD_BYTES))
    metadata = inspect_image(master)
    _validate_master_metadata(parent, metadata)
    identity = record.plan.intent.master
    if (
        parent.run_id != identity.run_id
        or metadata.width != identity.width
        or metadata.height != identity.height
        or metadata.mode != identity.mode
        or metadata.has_alpha != identity.has_alpha
        or metadata.bit_depth != identity.bit_depth
        or metadata.icc_profile_sha256 != identity.icc_profile_sha256
        or master.stat().st_size != identity.bytes
        or PurePosixPath(parent.request.source_path.replace("\\", "/")).stem != identity.source_name
    ):
        raise ValueError("delivery master identity differs from its source snapshots")
    for item in record.items:
        if item.delivery is None:
            continue
        verify_delivery_artifact(item.delivery)
    return record
