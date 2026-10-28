from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from raster_upscale.audition.schema import AuditionResult, AuditionRoiPlan
from raster_upscale.backends.schema import BackendCatalog, BackendProbeReport
from raster_upscale.batch.schema import BatchRecord
from raster_upscale.benchmark.import_session import (
    CommercialChallengeDocument,
    CommercialImportReceipt,
)
from raster_upscale.benchmark.schema import BenchmarkSessionRecord
from raster_upscale.bundles.schema import EvidenceBundleManifest
from raster_upscale.color.schema import (
    ColorEngineRoundtrip,
    ColorEngineRoundtripComparison,
    ColorReferenceEvaluation,
)
from raster_upscale.comparison.schema import ComparisonWorkspaceRecord
from raster_upscale.contracts.machine import MACHINE_EVENT_ADAPTER, MachineResultEnvelope
from raster_upscale.contracts.precision import PrecisionAdmission
from raster_upscale.corpus.distribution import DegradationDistributionSpec
from raster_upscale.deliveries.schema import DeliveryPlan, DeliverySetRecord, DeliverySetRequest
from raster_upscale.desktop.protocol import (
    DESKTOP_CONTROLLER_COMMAND_ADAPTER,
    DESKTOP_CONTROLLER_EVENT_ADAPTER,
    DesktopExecutionRequest,
    DesktopExecutionResponse,
)
from raster_upscale.evaluation.coverage import EvaluationCoverage
from raster_upscale.evaluation.protocol import EvaluationProtocol
from raster_upscale.export.transfer import MacTransferVerificationRecord, TransferManifestRecord
from raster_upscale.hallucination.schema import (
    GlyphHallucinationEvaluation,
    GlyphHallucinationSeedStudy,
    LineHallucinationEvaluation,
)
from raster_upscale.image.io_benchmark import ImageIoBenchmarkRecord
from raster_upscale.jobs.schema import JobJournalRecord
from raster_upscale.manifests.schema import ModelManifest
from raster_upscale.measurement import (
    HardwareReceiptRecord,
    PerformanceMeasurementRecord,
    RepeatedMeasurementSessionRecord,
    SourceIdentityRecord,
)
from raster_upscale.metrics.evaluators import EvaluatorCatalog, EvaluatorSnapshot
from raster_upscale.metrics.registry import MetricCatalog
from raster_upscale.metrics.seam_study import SeamCalibrationStudy
from raster_upscale.models.admission import ModelAdmissionAssessment, ModelAdmissionReport
from raster_upscale.models.readiness import ModelReadiness
from raster_upscale.postprocess.schema import PostprocessDiagnosticRecord
from raster_upscale.recipes.schema import UpscaleRecipe
from raster_upscale.runs.schema import RunRecord
from raster_upscale.support.schema import SupportDiagnosticRecord

_SCHEMA_BASE = "https://raster-upscale.local/schemas"


def exported_json_schemas() -> dict[str, dict[str, Any]]:
    models: dict[str, type[BaseModel]] = {
        "audition-roi-plan-v1.schema.json": AuditionRoiPlan,
        "audition-roi-result-v1.schema.json": AuditionResult,
        "backend-catalog-v1.schema.json": BackendCatalog,
        "backend-probe-report-v1.schema.json": BackendProbeReport,
        "run-record-v7.schema.json": RunRecord,
        "benchmark-session-v6.schema.json": BenchmarkSessionRecord,
        "commercial-challenge-v2.schema.json": CommercialChallengeDocument,
        "commercial-import-v1.schema.json": CommercialImportReceipt,
        "evaluation-coverage-v1.schema.json": EvaluationCoverage,
        "evaluation-protocol-v1.schema.json": EvaluationProtocol,
        "source-identity-v1.schema.json": SourceIdentityRecord,
        "hardware-receipt-v1.schema.json": HardwareReceiptRecord,
        "performance-measurement-v1.schema.json": PerformanceMeasurementRecord,
        "repeated-measurement-session-v1.schema.json": RepeatedMeasurementSessionRecord,
        "comparison-workspace-v2.schema.json": ComparisonWorkspaceRecord,
        "color-reference-evaluation-v2.schema.json": ColorReferenceEvaluation,
        "color-engine-roundtrip-v1.schema.json": ColorEngineRoundtrip,
        "color-engine-roundtrip-comparison-v1.schema.json": ColorEngineRoundtripComparison,
        "glyph-hallucination-evaluation-v2.schema.json": GlyphHallucinationEvaluation,
        "glyph-hallucination-seed-study-v1.schema.json": GlyphHallucinationSeedStudy,
        "line-hallucination-evaluation-v2.schema.json": LineHallucinationEvaluation,
        "seam-calibration-study-v1.schema.json": SeamCalibrationStudy,
        "evidence-bundle-v3.schema.json": EvidenceBundleManifest,
        "evaluator-catalog-v1.schema.json": EvaluatorCatalog,
        "evaluator-snapshot-v1.schema.json": EvaluatorSnapshot,
        "model-manifest-v2.schema.json": ModelManifest,
        "model-readiness-v1.schema.json": ModelReadiness,
        "model-admission-assessment-v1.schema.json": ModelAdmissionAssessment,
        "model-admission-report-v1.schema.json": ModelAdmissionReport,
        "postprocess-diagnostics-v1.schema.json": PostprocessDiagnosticRecord,
        "job-journal-v1.schema.json": JobJournalRecord,
        "image-io-benchmark-v1.schema.json": ImageIoBenchmarkRecord,
        "rtx-transfer-pack-v1.schema.json": TransferManifestRecord,
        "mac-transfer-verification-v1.schema.json": MacTransferVerificationRecord,
        # user-batch-v6 stays frozen: DeliverySpec is shared with native16 deliveries, but
        # batch execution remains 8-bit. Do not regenerate this file from BatchRecord.
        "user-batch-v7.schema.json": BatchRecord,
        "delivery-set-request-v2.schema.json": DeliverySetRequest,
        "delivery-set-plan-v2.schema.json": DeliveryPlan,
        "delivery-set-v2.schema.json": DeliverySetRecord,
        "degradation-distribution-spec-v1.schema.json": DegradationDistributionSpec,
        "upscale-recipe-v1.schema.json": UpscaleRecipe,
        "precision-admission-v1.schema.json": PrecisionAdmission,
        # support-diagnostic-v1 stays frozen: schema 2 adds the build identity (R16-09a)
        # and the model still reads v1 exports. Do not regenerate the v1 file.
        "support-diagnostic-v2.schema.json": SupportDiagnosticRecord,
        "metric-catalog-v1.schema.json": MetricCatalog,
    }
    schemas: dict[str, dict[str, Any]] = {}
    for filename, model in models.items():
        schema = model.model_json_schema()
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        schema["$id"] = f"{_SCHEMA_BASE}/{filename}"
        schemas[filename] = schema
    event_schema = MACHINE_EVENT_ADAPTER.json_schema()
    event_filename = "machine-event-v2.schema.json"
    event_schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    event_schema["$id"] = f"{_SCHEMA_BASE}/{event_filename}"
    schemas[event_filename] = event_schema
    result_schema = MachineResultEnvelope.model_json_schema()
    result_filename = "machine-result-v1.schema.json"
    result_schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    result_schema["$id"] = f"{_SCHEMA_BASE}/{result_filename}"
    schemas[result_filename] = result_schema
    controller_command_schema = DESKTOP_CONTROLLER_COMMAND_ADAPTER.json_schema()
    controller_command_filename = "desktop-controller-command-v1.schema.json"
    controller_command_schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    controller_command_schema["$id"] = f"{_SCHEMA_BASE}/{controller_command_filename}"
    schemas[controller_command_filename] = controller_command_schema
    controller_event_schema = DESKTOP_CONTROLLER_EVENT_ADAPTER.json_schema()
    controller_event_filename = "desktop-controller-event-v1.schema.json"
    controller_event_schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    controller_event_schema["$id"] = f"{_SCHEMA_BASE}/{controller_event_filename}"
    schemas[controller_event_filename] = controller_event_schema
    execution_request_schema = DesktopExecutionRequest.model_json_schema()
    execution_request_filename = "desktop-execution-request-v1.schema.json"
    execution_request_schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    execution_request_schema["$id"] = f"{_SCHEMA_BASE}/{execution_request_filename}"
    schemas[execution_request_filename] = execution_request_schema
    execution_response_schema = DesktopExecutionResponse.model_json_schema()
    execution_response_filename = "desktop-execution-response-v1.schema.json"
    execution_response_schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    execution_response_schema["$id"] = f"{_SCHEMA_BASE}/{execution_response_filename}"
    schemas[execution_response_filename] = execution_response_schema
    return schemas


def write_json_schemas(destination: Path) -> list[Path]:
    destination.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for filename, schema in exported_json_schemas().items():
        path = destination / filename
        path.write_text(
            json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        written.append(path)
    return written
