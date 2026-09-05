from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image

from raster_upscale.batch.delivery import encode_delivery_atomic, resolve_delivery_spec
from raster_upscale.batch.geometry import build_geometry_request
from raster_upscale.batch.inputs import resolve_batch_inputs
from raster_upscale.batch.runner import BatchRunner
from raster_upscale.batch.schema import DeliveryFormat
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.image.gainmap import (
    ADOBE_HDRGM_XMP_TOKEN,
    ISO_21496_1_APP2_URN,
    MPF_APP2_IDENTIFIER,
    GainMapMarker,
    observe_jpeg_gain_map,
)
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.planning import build_batch_plan
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent


def _jpeg_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (8, 6), (10, 20, 30)).save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()


def _inject_app_segment(jpeg: bytes, marker: int, payload: bytes) -> bytes:
    if jpeg[:2] != b"\xff\xd8":
        raise AssertionError("fixture is not a JPEG")
    length = len(payload) + 2
    segment = bytes([0xFF, marker]) + length.to_bytes(2, "big") + payload
    return jpeg[:2] + segment + jpeg[2:]


def _write_jpeg(path: Path, payload: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return path


def test_gain_map_scanner_reports_each_marker_and_plain_jpeg(tmp_path: Path) -> None:
    plain = _write_jpeg(tmp_path / "plain.jpg", _jpeg_bytes())
    iso = _write_jpeg(
        tmp_path / "iso.jpg",
        _inject_app_segment(_jpeg_bytes(), 0xE2, ISO_21496_1_APP2_URN + b"\x00\x01"),
    )
    hdrgm = _write_jpeg(
        tmp_path / "hdrgm.jpg",
        _inject_app_segment(
            _jpeg_bytes(),
            0xE1,
            b'http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta '
            + ADOBE_HDRGM_XMP_TOKEN
            + b'="1.0"/>',
        ),
    )
    mpf = _write_jpeg(
        tmp_path / "mpf.jpg",
        _inject_app_segment(_jpeg_bytes(), 0xE2, MPF_APP2_IDENTIFIER + b"\x00\x00"),
    )
    png = tmp_path / "plain.png"
    Image.new("RGB", (8, 6), (1, 2, 3)).save(png)

    assert observe_jpeg_gain_map(plain).present is False
    assert observe_jpeg_gain_map(png).present is False
    assert observe_jpeg_gain_map(iso).markers == [GainMapMarker.ISO_21496_1]
    assert observe_jpeg_gain_map(hdrgm).markers == [GainMapMarker.ADOBE_HDRGM]
    assert observe_jpeg_gain_map(mpf).markers == [GainMapMarker.MPF_SECONDARY_IMAGE]
    assert observe_jpeg_gain_map(mpf).present is True


def test_batch_inputs_record_gain_map_observation(tmp_path: Path) -> None:
    source = _write_jpeg(
        tmp_path / "hdr.jpg",
        _inject_app_segment(_jpeg_bytes(), 0xE2, ISO_21496_1_APP2_URN),
    )

    [item] = resolve_batch_inputs([str(source)], preserve_tree=False)

    assert item.gain_map.present is True
    assert item.gain_map.markers == [GainMapMarker.ISO_21496_1]
    assert item.gain_map.policy == "strip"


def test_preflight_warns_when_a_gain_map_is_present(tmp_path: Path) -> None:
    _write_jpeg(
        tmp_path / "inputs" / "hdr.jpg",
        _inject_app_segment(_jpeg_bytes(), 0xE1, b"prefix " + ADOBE_HDRGM_XMP_TOKEN),
    )
    plan = _plan(tmp_path)

    warning = next(check for check in plan.checks if check.code == "delivery.gain_map")
    assert warning.status == "warning"
    assert warning.data["policy"] == "strip"
    assert plan.can_execute is True


def test_delivery_strips_gain_map_and_records_both_sides(tmp_path: Path) -> None:
    source = _write_jpeg(
        tmp_path / "inputs" / "hdr.jpg",
        _inject_app_segment(_jpeg_bytes(), 0xE2, ISO_21496_1_APP2_URN + MPF_APP2_IDENTIFIER),
    )
    [item] = resolve_batch_inputs([str(source)], preserve_tree=False)
    plan = _plan(tmp_path, output_format=DeliveryFormat.JPEG)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )

    delivered = record.items[0].delivery
    assert record.schema_version == 6
    assert record.items[0].input.source_gain_map is not None
    assert record.items[0].input.source_gain_map.present is True
    assert GainMapMarker.ISO_21496_1 in record.items[0].input.source_gain_map.markers
    assert delivered is not None
    assert delivered.source_gain_map is not None
    assert delivered.source_gain_map.present is True
    assert delivered.output_gain_map is not None
    assert delivered.output_gain_map.present is False
    assert delivered.output_gain_map.markers == []
    assert delivered.output_gain_map.policy == "strip"
    assert observe_jpeg_gain_map(Path(delivered.path)).present is False
    assert item.gain_map.present is True


def test_standalone_encode_records_absent_gain_map_on_png(tmp_path: Path) -> None:
    canonical = tmp_path / "canonical.png"
    Image.new("RGB", (8, 6), (4, 5, 6)).save(canonical)
    spec = resolve_delivery_spec(
        output_format=DeliveryFormat.JPEG,
        quality=90,
        bit_depth=8,
    )
    artifact = encode_delivery_atomic(canonical, tmp_path / "out.jpg", spec)

    assert artifact.source_gain_map is not None
    assert artifact.source_gain_map.present is False
    assert artifact.output_gain_map is not None
    assert artifact.output_gain_map.present is False


def _plan(tmp_path: Path, *, output_format: DeliveryFormat = DeliveryFormat.PNG):
    quality = 90 if output_format is DeliveryFormat.JPEG else None
    return build_batch_plan(
        input_specifications=[str(tmp_path / "inputs")],
        model_id="lanczos",
        output_root=tmp_path / "batch-runs",
        output_directory=tmp_path / "outputs",
        geometry_request=build_geometry_request(
            scale=2,
            width=None,
            height=None,
            long_edge=None,
            megapixels=None,
            physical_width=None,
            physical_height=None,
            physical_unit=None,
            ppi=None,
            restore_1x=False,
        ),
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        preserve_tree=False,
        name_suffix="-upscaled",
        conflict_policy=ConflictPolicy.FAIL,
        continue_on_error=True,
        delivery_spec=resolve_delivery_spec(
            output_format=output_format,
            quality=quality,
            bit_depth=8,
        ),
        recipe=resolve_recipe(
            model_id="lanczos",
            intent=UpscaleIntent.FAITHFUL,
            domain=RecipeDomain.PHOTO,
            parameters={},
        ),
    )
