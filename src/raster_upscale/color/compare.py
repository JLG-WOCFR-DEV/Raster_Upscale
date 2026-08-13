from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from raster_upscale.color.schema import (
    ColorEngineRoundtrip,
    ColorEngineRoundtripComparison,
    ColorPatchComparison,
    ColorRoundtripCandidate,
)
from raster_upscale.image.io import sha256_file
from raster_upscale.storage import write_json_atomic


def load_color_engine_roundtrip(path: Path) -> ColorEngineRoundtrip:
    return ColorEngineRoundtrip.model_validate_json(path.read_text(encoding="utf-8"))


def compare_color_engine_roundtrips(
    reports: list[tuple[str, Path]],
    *,
    output_path: Path | None = None,
) -> ColorEngineRoundtripComparison:
    if not 2 <= len(reports) <= 4:
        raise ValueError("color roundtrip comparison requires two to four reports")
    loaded: list[tuple[str, Path, ColorEngineRoundtrip]] = []
    for label, path in reports:
        if not label.strip():
            raise ValueError("comparison labels must be non-empty")
        loaded.append((label, path, load_color_engine_roundtrip(path)))

    first = loaded[0][2]
    for label, _path, report in loaded[1:]:
        if report.profile_name != first.profile_name:
            raise ValueError(
                f"{label} profile {report.profile_name!r} differs from {first.profile_name!r}"
            )
        if report.scale != first.scale:
            raise ValueError(f"{label} scale {report.scale} differs from {first.scale}")
        if report.source_bit_depth != first.source_bit_depth:
            raise ValueError(
                f"{label} bit depth {report.source_bit_depth} differs from {first.source_bit_depth}"
            )
        if report.color_protocol != first.color_protocol:
            raise ValueError(f"{label} uses a different color protocol")

    first_ids = [patch.patch_id for patch in first.patches]
    first_colors = {patch.patch_id: patch.encoded_rgb for patch in first.patches}
    for label, _path, report in loaded[1:]:
        other_ids = [patch.patch_id for patch in report.patches]
        if other_ids != first_ids:
            raise ValueError(f"{label} patch identities differ from the first report")
        for patch in report.patches:
            if patch.encoded_rgb != first_colors[patch.patch_id]:
                raise ValueError(f"{label} patch {patch.patch_id} encoded RGB differs")

    by_label = [{patch.patch_id: patch for patch in report.patches} for *_rest, report in loaded]
    comparison = ColorEngineRoundtripComparison(
        created_at=datetime.now(UTC),
        profile_name=first.profile_name,
        source_bit_depth=first.source_bit_depth,
        scale=first.scale,
        candidates=[
            ColorRoundtripCandidate(
                label=label,
                engine=report.engine,
                run_id=report.run_id,
                report_sha256=sha256_file(path),
                interior_delta_e_2000_mean=report.interior_delta_e_2000_mean,
                interior_delta_e_2000_max=report.interior_delta_e_2000_max,
                icc_preserved=report.transport.icc_preserved,
            )
            for label, path, report in loaded
        ],
        patches=[
            ColorPatchComparison(
                patch_id=patch_id,
                encoded_rgb=first_colors[patch_id],
                delta_e_2000_mean=[rows[patch_id].delta_e_2000_mean for rows in by_label],
                delta_e_2000_max=[rows[patch_id].delta_e_2000_max for rows in by_label],
                xyz_d50_mae=[rows[patch_id].xyz_d50_mae for rows in by_label],
            )
            for patch_id in first_ids
        ],
        limitations=[
            "This comparison joins completed color-engine-roundtrip reports. It does not "
            "rank engines or emit a product score.",
            "Reports must share profile, scale, bit depth, color protocol and patch identities.",
            "Delta-E remains uncalibrated. Differences are descriptive observations only.",
        ],
    )
    if output_path is not None:
        write_json_atomic(output_path, comparison.model_dump(mode="json"))
    return comparison
