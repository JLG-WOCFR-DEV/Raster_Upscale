from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image, ImageCms
from test_batch import _batch_plan

from raster_upscale.batch.runner import BatchRunner
from raster_upscale.batch.schema import DeliveryFormat
from raster_upscale.deliveries.schema import DeliverySetRequest
from raster_upscale.deliveries.service import (
    build_delivery_plan,
    execute_delivery_plan,
    inspect_delivery_set,
)
from raster_upscale.image.io import inspect_image, sha256_file
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.runs.orchestrator import RunOrchestrator


def master_run(root: Path, mode: str = "RGB", alpha: int = 128) -> Path:
    source = root / "inputs/photo.png"
    source.parent.mkdir(parents=True)
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    Image.new(mode, (8, 6), (255, 0, 0, alpha) if mode == "RGBA" else "red").save(
        source, icc_profile=profile
    )
    plan = _batch_plan(root)
    record, directory = BatchRunner().run(plan=plan, job_fingerprint=build_job_fingerprint(plan))
    assert record.items[0].run_directory is not None
    return directory / record.items[0].run_directory / "run.json"


def request_for(
    run: Path, destination: Path, targets: list[dict] | None = None
) -> DeliverySetRequest:
    return DeliverySetRequest.model_validate(
        {
            "source_run": str(run),
            "output_directory": str(destination),
            "targets": targets
            or [
                {"id": "master", "format": "png", "name_template": "{name}-master"},
                {"id": "web", "format": "jpeg", "geometry": {"mode": "long-edge", "long_edge": 8}},
                {
                    "id": "print",
                    "format": "tiff",
                    "geometry": {
                        "mode": "physical",
                        "physical_width": 0.04,
                        "physical_unit": "in",
                        "ppi": 300,
                    },
                },
            ],
        }
    )


def test_reuses_one_verified_master_for_multiple_deliveries_without_inference(
    tmp_path: Path, monkeypatch
) -> None:
    run = master_run(tmp_path)
    parent = json.loads(run.read_text())
    canonical = run.parent / parent["artifacts"]["output"]
    original_hash = sha256_file(canonical)
    source_hash = sha256_file(tmp_path / "inputs/photo.png")
    request = request_for(run, tmp_path / "deliveries")
    monkeypatch.setattr(
        RunOrchestrator,
        "run",
        lambda *_args, **_kwargs: pytest.fail("exports must not run an engine"),
    )
    plan = build_delivery_plan(request)
    assert not Path(request.output_directory).exists()
    assert [
        (item.geometry.target_width, item.geometry.target_height) for item in plan.intent.targets
    ] == [(16, 12), (8, 6), (12, 9)]
    result, directory = execute_delivery_plan(request, expected_plan_hash=plan.plan_hash)
    assert result.status == "succeeded"
    assert [item.status for item in result.items] == ["succeeded"] * 3
    assert sha256_file(canonical) == original_hash
    assert sha256_file(tmp_path / "inputs/photo.png") == source_hash
    for item in result.items:
        assert item.delivery is not None
        assert (
            inspect_image(Path(item.delivery.path)).icc_profile_sha256
            == inspect_image(canonical).icc_profile_sha256
        )
    assert inspect_delivery_set(directory).status == "succeeded"
    assert result.items[2].delivery.requested_resolution_ppi == 300


def test_delivery_progress_counts_processed_targets_and_does_not_invent_eta(tmp_path: Path) -> None:
    request = request_for(master_run(tmp_path), tmp_path / "deliveries")
    plan = build_delivery_plan(request)
    events = []
    execute_delivery_plan(request, expected_plan_hash=plan.plan_hash, progress=events.append)
    assert [event.phase for event in events[:3]] == [
        "delivery-preflight",
        "delivery-snapshot",
        "delivery-encode",
    ]
    encoded = [event for event in events if event.phase == "delivery-encode"]
    assert [event.current for event in encoded] == [0, 1, 2, 3]
    assert all(event.total == 3 and not event.eta_is_estimate for event in encoded)
    assert encoded[-1].event == "phase-completed"


@pytest.mark.parametrize("change", ["master", "run", "collision", "target"])
def test_changed_approval_refuses_before_any_export(tmp_path: Path, change: str) -> None:
    run = master_run(tmp_path)
    request = request_for(run, tmp_path / "deliveries")
    plan = build_delivery_plan(request)
    if change == "master":
        master = Path(plan.intent.master.path)
        master.write_bytes(master.read_bytes() + b"changed")
    elif change == "run":
        run.write_text(run.read_text() + "\n")
    elif change == "collision":
        destination = Path(plan.intent.targets[0].destination)
        destination.parent.mkdir()
        destination.write_bytes(b"existing")
    else:
        request.targets[1].quality = 80
    with pytest.raises(ValueError):
        execute_delivery_plan(request, expected_plan_hash=plan.plan_hash)
    assert not (Path(request.output_directory) / ".raster-upscale-evidence").exists()


def test_late_collision_never_overwrites_and_records_partial_result(
    tmp_path: Path, monkeypatch
) -> None:
    from raster_upscale.deliveries import service

    run = master_run(tmp_path)
    request = request_for(run, tmp_path / "deliveries")
    plan = build_delivery_plan(request)
    original_encode = service.encode_delivery_atomic

    def occupy_destination(canonical, destination, *args, **kwargs):
        if destination.suffix == ".jpg":
            destination.write_bytes(b"keep external file")
        return original_encode(canonical, destination, *args, **kwargs)

    monkeypatch.setattr(service, "encode_delivery_atomic", occupy_destination)
    result, directory = execute_delivery_plan(request, expected_plan_hash=plan.plan_hash)
    assert result.status == "partial"
    assert [item.status for item in result.items] == ["succeeded", "failed", "succeeded"]
    assert Path(plan.intent.targets[1].destination).read_bytes() == b"keep external file"
    assert inspect_delivery_set(directory).status == "partial"


def test_alpha_jpeg_rejected_before_mutation_and_alpha_preserved_in_other_formats(
    tmp_path: Path,
) -> None:
    run = master_run(tmp_path, "RGBA")
    request = request_for(run, tmp_path / "deliveries")
    with pytest.raises(ValueError, match="alpha"):
        build_delivery_plan(request)
    request.targets[1].format = DeliveryFormat.WEBP
    plan = build_delivery_plan(request)
    result, _ = execute_delivery_plan(request, expected_plan_hash=plan.plan_hash)
    assert result.status == "succeeded"
    assert all(inspect_image(Path(item.delivery.path)).has_alpha for item in result.items)


def test_plan_allocates_portable_distinct_names_and_flags_enlargement(tmp_path: Path) -> None:
    run = master_run(tmp_path)
    request = request_for(
        run,
        tmp_path / "deliveries",
        [
            {"id": "a", "format": "png", "name_template": "Photo"},
            {
                "id": "b",
                "format": "png",
                "name_template": "photo",
                "geometry": {"mode": "scale", "scale": 3},
            },
        ],
    )
    plan = build_delivery_plan(request)
    assert [Path(target.destination).name for target in plan.intent.targets] == [
        "Photo.png",
        "photo-2.png",
    ]
    assert "larger-than-master" in plan.intent.targets[1].warnings


def test_tampered_delivery_cannot_be_reported_as_verified(tmp_path: Path) -> None:
    run = master_run(tmp_path)
    request = request_for(run, tmp_path / "deliveries")
    result, directory = execute_delivery_plan(
        request, expected_plan_hash=build_delivery_plan(request).plan_hash
    )
    Path(result.items[0].delivery.path).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="SHA-256"):
        inspect_delivery_set(directory)


def test_opaque_webp_alpha_loss_is_reported_without_publishing(tmp_path: Path) -> None:
    run = master_run(tmp_path, "RGBA", alpha=255)
    request = request_for(run, tmp_path / "deliveries", [{"id": "opaque", "format": "webp"}])
    result, directory = execute_delivery_plan(
        request, expected_plan_hash=build_delivery_plan(request).plan_hash
    )
    assert result.status == "failed"
    assert "alpha" in result.items[0].error
    assert not Path(result.plan.intent.targets[0].destination).exists()
    assert inspect_delivery_set(directory).status == "failed"


@pytest.mark.parametrize(
    "target",
    [
        {"id": "bad", "format": "png", "quality": 80},
        {"id": "bad", "format": "png", "bit_depth": 16},
        {"id": "bad", "format": "jpeg", "quality": True},
        {"id": "bad", "format": "png", "name_template": "../escape"},
        {"id": "bad", "format": "png", "name_template": "{unknown}"},
        {"id": "bad", "format": "png", "geometry": {"mode": "scale", "scale": float("inf")}},
        {
            "id": "bad",
            "format": "png",
            "geometry": {"mode": "dimensions", "width": 11000, "height": 11000},
        },
        {
            "id": "bad",
            "format": "webp",
            "geometry": {
                "mode": "physical",
                "physical_width": 1,
                "physical_unit": "in",
                "ppi": 300,
            },
        },
    ],
)
def test_unsupported_targets_fail_without_mutation(tmp_path: Path, target: dict) -> None:
    run = master_run(tmp_path)
    with pytest.raises(ValueError):
        build_delivery_plan(request_for(run, tmp_path / "deliveries", [target]))
    assert not (tmp_path / "deliveries").exists()


@pytest.mark.parametrize("change", ["future", "unknown", "empty", "duplicate", "too-many"])
def test_request_schema_is_bounded_and_fail_closed(tmp_path: Path, change: str) -> None:
    payload = request_for(tmp_path / "run.json", tmp_path / "deliveries").model_dump(mode="json")
    if change == "future":
        payload["schema_version"] = 3
    elif change == "unknown":
        payload["overwrite"] = True
    elif change == "empty":
        payload["targets"] = []
    elif change == "duplicate":
        payload["targets"][1]["id"] = "MASTER"
    else:
        payload["targets"] = [{"id": str(i), "format": "png"} for i in range(9)]
    with pytest.raises(ValueError):
        DeliverySetRequest.model_validate(payload)


@pytest.mark.parametrize("which", ["master", "evidence", "root", "traversal", "inside-run"])
def test_untrusted_paths_fail_before_export(tmp_path: Path, which: str) -> None:
    run = master_run(tmp_path)
    request = request_for(run, tmp_path / "deliveries")
    payload = json.loads(run.read_text())
    if which == "master":
        canonical = run.parent / payload["artifacts"]["output"]
        moved = canonical.with_suffix(".saved.png")
        canonical.rename(moved)
        canonical.symlink_to(moved)
    elif which == "evidence":
        root = Path(request.output_directory)
        root.mkdir()
        (root / ".raster-upscale-evidence").symlink_to(run.parent, target_is_directory=True)
    elif which == "root":
        Path(request.output_directory).symlink_to(run.parent, target_is_directory=True)
    elif which == "traversal":
        payload["artifacts"]["output"] = "../escape.png"
        run.write_text(json.dumps(payload))
    else:
        request.output_directory = str(run.parent / "exports")
    with pytest.raises(ValueError):
        build_delivery_plan(request)


def test_failed_snapshot_is_inspectable_but_never_verified(tmp_path: Path, monkeypatch) -> None:
    from raster_upscale.deliveries import service

    run = master_run(tmp_path)
    request = request_for(run, tmp_path / "deliveries")
    plan = build_delivery_plan(request)

    def fail_snapshot(*args, **kwargs):
        raise ValueError("source changed during snapshot")

    monkeypatch.setattr(service, "_snapshot", fail_snapshot)
    result, directory = execute_delivery_plan(request, expected_plan_hash=plan.plan_hash)
    assert result.status == "failed"
    assert result.snapshot_status == "failed"
    assert all(item.delivery is None for item in result.items)
    assert inspect_delivery_set(directory).snapshot_status == "failed"


@pytest.mark.parametrize("before", [True, False])
def test_cancellation_preserves_completed_outputs(
    tmp_path: Path, monkeypatch, before: bool
) -> None:
    from raster_upscale.deliveries import service
    from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted

    run = master_run(tmp_path)
    request = request_for(run, tmp_path / "deliveries")
    plan = build_delivery_plan(request)
    token = CancellationToken()
    if before:
        token.cancel()
        with pytest.raises(JobInterrupted):
            execute_delivery_plan(request, expected_plan_hash=plan.plan_hash, cancellation=token)
        assert not Path(request.output_directory).exists()
        return
    original_encode = service.encode_delivery_atomic

    def cancel_after_one(*args, **kwargs):
        artifact = original_encode(*args, **kwargs)
        token.cancel()
        return artifact

    monkeypatch.setattr(service, "encode_delivery_atomic", cancel_after_one)
    result, directory = execute_delivery_plan(
        request, expected_plan_hash=plan.plan_hash, cancellation=token
    )
    assert result.status == "partial"
    assert [item.status for item in result.items] == ["succeeded", "cancelled", "cancelled"]
    assert inspect_delivery_set(directory).status == "partial"


@pytest.mark.parametrize(
    "change", ["mode", "ppi", "snapshot", "parent", "pending", "plan", "transformations"]
)
def test_inspection_rejects_altered_metadata_and_proof(tmp_path: Path, change: str) -> None:
    from raster_upscale.deliveries.schema import DeliveryIntent, intent_hash

    run = master_run(tmp_path)
    request = request_for(run, tmp_path / "deliveries")
    _, directory = execute_delivery_plan(
        request, expected_plan_hash=build_delivery_plan(request).plan_hash
    )
    path = directory / "delivery-set.json"
    record = json.loads(path.read_text())
    if change == "mode":
        record["items"][0]["delivery"]["mode"] = "L"
    elif change == "transformations":
        record["items"][0]["delivery"]["transformations"] = []
    elif change == "ppi":
        record["items"][2]["delivery"]["output_resolution_ppi"] = 72
    elif change == "snapshot":
        snapshot = directory / record["master_snapshot"]
        snapshot.write_bytes(snapshot.read_bytes() + b"changed")
    elif change == "parent":
        record["plan"]["intent"]["master"]["run_id"] = "forged-parent"
        record["plan"]["plan_hash"] = intent_hash(
            DeliveryIntent.model_validate(record["plan"]["intent"])
        )
    elif change == "pending":
        record["items"][0].update(status="pending", delivery=None)
        record["status"] = "partial"
    else:
        record["plan"]["intent"]["targets"][0]["transform"] = "lanczos-resample"
        record["plan"]["plan_hash"] = intent_hash(
            DeliveryIntent.model_validate(record["plan"]["intent"])
        )
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        inspect_delivery_set(directory)
