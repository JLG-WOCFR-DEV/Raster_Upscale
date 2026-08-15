from __future__ import annotations

import re
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from raster_upscale.image.geometry import resolve_target_geometry
from raster_upscale.image.io import inspect_image, prepare_input, sha256_file
from raster_upscale.metrics.reference import compute_reference_metrics
from raster_upscale.postprocess.diagnostics import build_postprocess_diagnostics
from raster_upscale.reporting.html import build_report
from raster_upscale.runs.environment import collect_environment
from raster_upscale.runs.schema import (
    GeometryRecord,
    RunRecord,
    RunRequestRecord,
    RunStatus,
    TimingRecord,
)
from raster_upscale.storage import write_json_atomic


class ExternalResultImporter:
    def import_result(
        self,
        *,
        source_path: Path,
        result_path: Path,
        output_root: Path,
        label: str,
        reference_path: Path | None = None,
        application: str | None = None,
        application_version: str | None = None,
        model_name: str | None = None,
        parameters: dict[str, Any] | None = None,
        context: dict[str, Any] | None = None,
    ) -> tuple[RunRecord, Path]:
        for path in (source_path, result_path, reference_path):
            if path is not None and not path.is_file():
                raise FileNotFoundError(path)
        started = time.perf_counter()
        model_id = f"external-{_slug(model_name or label)}"
        run_id = _make_import_id(model_id, source_path.stem)
        run_directory = output_root.resolve() / run_id
        artifacts = run_directory / "artifacts"
        artifacts.mkdir(parents=True, exist_ok=False)

        source_meta = inspect_image(source_path)
        prepared_input = prepare_input(source_path, artifacts / "input-normalized.png")
        raw_output_meta = inspect_image(result_path)
        prepared_output = prepare_input(result_path, artifacts / "output.png")
        geometry = resolve_target_geometry(
            prepared_input.metadata.width,
            prepared_input.metadata.height,
            target_width=prepared_output.metadata.width,
            target_height=prepared_output.metadata.height,
        )
        request = RunRequestRecord(
            model_id=model_id,
            source_path=str(source_path.resolve()),
            target_width=geometry.target_width,
            target_height=geometry.target_height,
            device="external",
            dtype=prepared_output.metadata.mode,
            seed=None,
            parameters=parameters or {},
            reference_path=str(reference_path.resolve()) if reference_path else None,
            reference_path_sha256=sha256_file(reference_path) if reference_path else None,
        )
        record = RunRecord(
            run_id=run_id,
            created_at=datetime.now(UTC),
            completed_at=datetime.now(UTC),
            status=RunStatus.SUCCEEDED,
            request=request,
            model_manifest={
                "schema_version": 1,
                "id": model_id,
                "display_name": label,
                "family": "external-import",
                "status": "imported",
                "adapter": "external-import",
                "implementation": {
                    "repository": None,
                    "revision": application_version,
                    "code_license": "external-proprietary-or-user-supplied",
                },
                "capabilities": {},
                "parameters": {},
                "notes": ["Inference was executed outside Raster_Upscale."],
            },
            environment=collect_environment(),
            context={
                "external_application": application,
                "external_application_version": application_version,
                "external_model": model_name,
                **(context or {}),
            },
            geometry=GeometryRecord(**geometry.__dict__),
            input={
                "source": source_meta.to_dict(),
                "normalized": prepared_input.metadata.to_dict(),
            },
            output=prepared_output.metadata.to_dict(),
            timings=TimingRecord(total_seconds=time.perf_counter() - started),
            adapter_metrics={
                "external_result_source": raw_output_meta.to_dict(),
                "external_result_source_sha256": sha256_file(result_path),
            },
            artifacts={
                "input_normalized": prepared_input.path.relative_to(
                    run_directory
                ).as_posix(),
                "output": prepared_output.path.relative_to(run_directory).as_posix(),
            },
            warnings=[
                "Imported output was produced outside Raster_Upscale and cannot be re-executed here."
            ],
        )
        if reference_path is not None:
            reference_source = inspect_image(reference_path)
            prepared_reference = prepare_input(
                reference_path, artifacts / "reference-normalized.png"
            )
            if (
                prepared_reference.metadata.width != geometry.target_width
                or prepared_reference.metadata.height != geometry.target_height
            ):
                raise ValueError("Reference dimensions must match imported output dimensions")
            record.reference = {
                "source": reference_source.to_dict(),
                "normalized": prepared_reference.metadata.to_dict(),
            }
            record.artifacts["reference_normalized"] = prepared_reference.path.relative_to(
                run_directory
            ).as_posix()
            record.quality_metrics.update(
                compute_reference_metrics(prepared_output.path, prepared_reference.path)
            )
        build_postprocess_diagnostics(
            run_directory=run_directory,
            record=record,
            input_path=prepared_input.path,
            output_path=prepared_output.path,
        )
        record.artifacts["report"] = "report.html"
        build_report(run_directory, record)
        record.timings.total_seconds = time.perf_counter() - started
        write_json_atomic(run_directory / "run.json", record.model_dump(mode="json"))
        return record, run_directory


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9-]+", "-", value).strip("-").lower()
    return slug[:48] or "result"


def _make_import_id(model_id: str, source_stem: str) -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{timestamp}_{model_id}_{_slug(source_stem)[:32]}_{uuid.uuid4().hex[:8]}"
