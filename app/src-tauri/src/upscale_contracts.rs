//! Enveloppes Python, transport de progression et records du pont natif.

use super::MAX_ERROR_CHARS;
use super::images::PreparedImage;
use serde::de::DeserializeOwned;
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::process::Output;

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleRequest {
    pub(super) name_template: Option<String>,
    pub(super) input_path: String,
    pub(super) output_root: String,
    pub(super) scale: Option<u8>,
    pub(super) geometry: Option<crate::output_geometry::OutputGeometry>,
    pub(super) expected_plan_hash: Option<String>,
    pub(super) output_format: String,
    pub(super) engine_id: String,
    pub(super) domain: String,
    pub(super) treatment_profile: String,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AuditionRequest {
    pub(super) input_path: String,
    pub(super) scale: u8,
    pub(super) roi: AuditionPixelRect,
    pub(super) context_pixels: Option<u16>,
    pub(super) candidates: Vec<AuditionCandidateRequest>,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct AuditionPixelRect {
    pub(super) x: u32,
    pub(super) y: u32,
    pub(super) width: u32,
    pub(super) height: u32,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct AuditionCandidateRequest {
    pub(super) label: String,
    pub(super) profile: String,
    pub(super) domain: String,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub(super) struct AuditionPlanCandidate {
    pub(super) candidate_id: String,
    pub(super) label: String,
    pub(super) model_id: String,
    pub(super) seed: Option<i64>,
    pub(super) recipe_sha256: String,
    pub(super) treatment_sha256: String,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub(super) struct AuditionPlanRecord {
    pub(super) schema_version: u8,
    pub(super) document_type: String,
    pub(super) source_sha256: String,
    pub(super) source_width: u32,
    pub(super) source_height: u32,
    pub(super) scale: u8,
    pub(super) roi: AuditionPixelRect,
    pub(super) context_pixels: u16,
    pub(super) crop: AuditionPixelRect,
    pub(super) output_roi: AuditionPixelRect,
    pub(super) candidates: Vec<AuditionPlanCandidate>,
    pub(super) plan_sha256: String,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub(super) struct AuditionCropRecord {
    pub(super) path: String,
    pub(super) source_roi_path: String,
    pub(super) source_sha256: String,
    pub(super) plan_sha256: String,
    pub(super) crop_sha256: String,
    pub(super) source_roi_sha256: String,
    pub(super) width: u32,
    pub(super) height: u32,
    pub(super) has_alpha: bool,
    pub(super) icc_profile_sha256: Option<String>,
    pub(super) orientation_applied: bool,
    pub(super) metadata_policy: String,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub(super) struct AuditionRuntimeRecord {
    pub(super) runtime_id: String,
    pub(super) provider: String,
    pub(super) device: String,
    pub(super) dtype: String,
    pub(super) fingerprint_sha256: String,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct AuditionCandidateResponse {
    pub(super) candidate_id: String,
    pub(super) label: String,
    pub(super) model_id: String,
    pub(super) recipe_sha256: String,
    pub(super) treatment_sha256: String,
    pub(super) plan_sha256: String,
    pub(super) status: String,
    pub(super) cache_hit: bool,
    pub(super) cache_key: Option<String>,
    pub(super) output_path: Option<String>,
    pub(super) output_sha256: Option<String>,
    pub(super) output_width: Option<u32>,
    pub(super) output_height: Option<u32>,
    pub(super) run_directory: Option<String>,
    pub(super) runtime: Option<AuditionRuntimeRecord>,
    pub(super) reproducibility_status: Option<String>,
    pub(super) duration_ms: u128,
    pub(super) error: Option<String>,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct AuditionResponse {
    pub(super) schema_version: u8,
    pub(super) document_type: String,
    pub(super) audition_id: String,
    pub(super) audition_directory: String,
    pub(super) status: String,
    pub(super) plan: AuditionPlanRecord,
    pub(super) crop: AuditionCropRecord,
    pub(super) crop_cache_hit: bool,
    pub(super) candidates: Vec<AuditionCandidateResponse>,
    pub(super) duration_ms: u128,
    pub(super) warnings: Vec<String>,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleBatchRequest {
    #[serde(default)]
    pub(super) input_paths: Vec<String>,
    pub(super) output_root: Option<String>,
    pub(super) scale: Option<u8>,
    pub(super) output_format: Option<String>,
    pub(super) engine_id: Option<String>,
    pub(super) domain: Option<String>,
    pub(super) treatment_profile: Option<String>,
    pub(super) resume_batch: Option<String>,
    #[serde(default)]
    pub(super) rerun_item_ids: Vec<String>,
    #[serde(default)]
    pub(super) item_parameter_overlays: Vec<String>,
    #[serde(default)]
    pub(super) item_geometry_overlays: Vec<String>,
    #[serde(default)]
    pub(super) item_format_overlays: Vec<String>,
    #[serde(default)]
    pub(super) item_model_overlays: Vec<String>,
    #[serde(default)]
    pub(super) item_order: Vec<String>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleRuntime {
    pub(super) status: String,
    pub(super) runtime_id: Option<String>,
    pub(super) framework: Option<String>,
    pub(super) provider: Option<String>,
    pub(super) device: Option<String>,
    pub(super) dtype: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct FaithfulIntermediate {
    pub(super) path: String,
    pub(super) sha256: String,
    pub(super) width: u32,
    pub(super) height: u32,
    pub(super) size_bytes: u64,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct AuditionLabCandidate {
    pub(super) candidate_id: String,
    pub(super) label: String,
    pub(super) model_id: String,
    pub(super) recipe_sha256: String,
    pub(super) treatment_sha256: String,
    pub(super) status: String,
    pub(super) cache_hit: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) runtime_id: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) provider: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) device: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) dtype: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct AuditionLabEvidence {
    pub(super) plan_sha256: String,
    pub(super) source_sha256: String,
    pub(super) scale: u8,
    pub(super) roi: AuditionPixelRect,
    pub(super) crop: AuditionPixelRect,
    pub(super) output_roi: AuditionPixelRect,
    pub(super) context_pixels: u16,
    pub(super) crop_cache_hit: bool,
    pub(super) crop_sha256: String,
    pub(super) source_roi_sha256: String,
    pub(super) candidates: Vec<AuditionLabCandidate>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DifficultySignal {
    pub(super) signal_id: String,
    pub(super) category: String,
    pub(super) label: String,
    pub(super) value_label: String,
    pub(super) unit: String,
    pub(super) protocol: String,
    pub(super) calibration: String,
    pub(super) availability: String,
    pub(super) limitation: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DifficultyRoiReading {
    pub(super) signal_id: String,
    pub(super) value_label: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DifficultyRoi {
    pub(super) roi_id: String,
    pub(super) label: String,
    pub(super) x: u32,
    pub(super) y: u32,
    pub(super) width: u32,
    pub(super) height: u32,
    pub(super) readings: Vec<DifficultyRoiReading>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DifficultyMap {
    pub(super) signals: Vec<DifficultySignal>,
    pub(super) rois: Vec<DifficultyRoi>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct TileSeams {
    pub(super) vertical_px: Vec<u32>,
    pub(super) horizontal_px: Vec<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) tile_count: Option<u32>,
    pub(super) protocol: String,
    pub(super) limitation: String,
}

#[derive(Debug, Deserialize)]
pub(super) struct StoredPostprocessDiagnostics {
    pub(super) document_type: String,
    #[serde(default)]
    pub(super) signals: Vec<StoredPostprocessSignal>,
}

#[derive(Debug, Deserialize)]
pub(super) struct StoredPostprocessSignal {
    pub(super) signal_id: String,
    pub(super) category: String,
    pub(super) label: String,
    #[serde(default)]
    pub(super) value: serde_json::Value,
    pub(super) unit: String,
    pub(super) protocol: String,
    pub(super) calibration: String,
    pub(super) availability: String,
    pub(super) limitation: String,
}

#[derive(Debug, Deserialize)]
pub(super) struct StoredAuditionLabCandidate {
    pub(super) candidate_id: String,
    pub(super) label: String,
    pub(super) model_id: String,
    pub(super) recipe_sha256: String,
    pub(super) treatment_sha256: String,
    pub(super) status: String,
    pub(super) cache_hit: bool,
    #[serde(default)]
    pub(super) runtime: Option<AuditionRuntimeRecord>,
}

#[derive(Debug, Deserialize)]
pub(super) struct StoredAuditionLab {
    pub(super) document_type: String,
    pub(super) plan_sha256: String,
    pub(super) crop_cache_hit: bool,
    pub(super) crop_sha256: String,
    pub(super) source_roi_sha256: String,
    pub(super) candidates: Vec<StoredAuditionLabCandidate>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleResponse {
    pub(super) name_template: Option<String>,
    pub(super) run_id: String,
    pub(super) run_directory: String,
    pub(super) output_path: String,
    pub(super) job_journal: String,
    pub(super) status: String,
    pub(super) scale: Option<u8>,
    pub(super) geometry: crate::output_geometry::OutputGeometry,
    pub(super) duration_ms: u128,
    pub(super) reproducibility_status: String,
    pub(super) quality_metrics: BTreeMap<String, f64>,
    pub(super) runtime: UpscaleRuntime,
    pub(super) output_format: String,
    pub(super) output_width: u32,
    pub(super) output_height: u32,
    pub(super) output_size_bytes: u64,
    pub(super) conflict_action: String,
    pub(super) delivery_verification_status: String,
    pub(super) engine_id: String,
    pub(super) intent: Option<String>,
    pub(super) domain: Option<String>,
    pub(super) output_bit_depth: u8,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) faithful_intermediate: Option<FaithfulIntermediate>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) recipe_hash: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) output_sha256: Option<String>,
    #[serde(default, skip_serializing_if = "is_false")]
    pub(super) invention_allowed: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) audition_lab: Option<AuditionLabEvidence>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) difficulty_map: Option<DifficultyMap>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) tile_seams: Option<TileSeams>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) created_file_facts: Option<CreatedFileFacts>,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct CreatedFileFacts {
    pub(super) color: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) source_icc_profile_sha256: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) output_icc_profile_sha256: Option<String>,
    pub(super) orientation: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) source_orientation: Option<u8>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) output_orientation: Option<u8>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleInspection {
    pub(super) source: PreparedImage,
    pub(super) output_root: String,
    pub(super) result: UpscaleResponse,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleBatchResponse {
    pub(super) batch_id: String,
    pub(super) batch_directory: String,
    pub(super) job_journal: String,
    pub(super) status: String,
    pub(super) scale: u8,
    pub(super) output_format: String,
    pub(super) output_root: String,
    pub(super) engine_id: String,
    pub(super) intent: Option<String>,
    pub(super) domain: Option<String>,
    pub(super) duration_ms: u128,
    pub(super) reproducibility_status: String,
    pub(super) runtime: UpscaleRuntime,
    pub(super) succeeded: u32,
    pub(super) failed: u32,
    pub(super) skipped: u32,
    pub(super) attempts: usize,
    pub(super) items: Vec<UpscaleBatchItem>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleBatchItem {
    pub(super) item_id: String,
    pub(super) source_path: String,
    pub(super) file_name: String,
    pub(super) source_width: u32,
    pub(super) source_height: u32,
    pub(super) target_width: u32,
    pub(super) target_height: u32,
    pub(super) status: String,
    pub(super) output_path: Option<String>,
    pub(super) output_size_bytes: Option<u64>,
    pub(super) output_width: Option<u32>,
    pub(super) output_height: Option<u32>,
    pub(super) output_format: String,
    pub(super) output_bit_depth: Option<u8>,
    pub(super) delivery_source: String,
    pub(super) conflict_action: String,
    pub(super) delivery_verification_status: Option<String>,
    pub(super) error: Option<String>,
    pub(super) attempt_count: usize,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleProgressEvent {
    pub(super) operation_id: String,
    pub(super) event: String,
    pub(super) phase: Option<String>,
    pub(super) current: Option<u64>,
    pub(super) total: Option<u64>,
    pub(super) unit: Option<String>,
    pub(super) elapsed_seconds: Option<f64>,
    pub(super) phase_elapsed_seconds: Option<f64>,
    pub(super) eta_seconds: Option<f64>,
    pub(super) eta_is_estimate: bool,
    pub(super) message: Option<String>,
}

#[derive(Debug, Deserialize)]
pub(super) struct MachineProgressLine {
    pub(super) schema_version: u8,
    pub(super) event: String,
    pub(super) phase: Option<String>,
    pub(super) message: Option<String>,
    pub(super) progress: Option<MachineProgressValue>,
}

#[derive(Debug, Deserialize)]
pub(super) struct MachineProgressValue {
    pub(super) current: u64,
    pub(super) total: Option<u64>,
    pub(super) unit: String,
    pub(super) elapsed_seconds: f64,
    pub(super) phase_elapsed_seconds: f64,
    pub(super) eta_seconds: Option<f64>,
    pub(super) eta_is_estimate: bool,
}

#[derive(Debug, Deserialize)]
pub(super) struct MachineEnvelope<T> {
    pub(super) status: String,
    pub(super) result: Option<T>,
    pub(super) error: Option<MachineError>,
}

#[derive(Debug, Deserialize)]
pub(super) struct RawMachineEnvelope {
    pub(super) status: String,
    #[serde(default)]
    pub(super) result: Option<serde_json::Value>,
    #[serde(default)]
    pub(super) error: Option<MachineError>,
}

#[derive(Debug, Deserialize)]
pub(super) struct MachineError {
    pub(super) code: String,
    pub(super) message: String,
    #[serde(default)]
    pub(super) details: serde_json::Value,
    #[serde(default)]
    pub(super) retryable: bool,
}

#[derive(Debug, Deserialize)]
pub(super) struct VersionResult {
    pub(super) version: String,
}

#[derive(Debug, Deserialize)]
pub(super) struct BatchRunResult {
    #[serde(default)]
    pub(super) plan_hash: Option<String>,
    pub(super) batch_id: String,
    pub(super) batch_directory: String,
    pub(super) job_journal: String,
    pub(super) succeeded: u32,
    pub(super) failed: u32,
    #[serde(default)]
    pub(super) skipped: u32,
    #[serde(default)]
    pub(super) paused: bool,
    pub(super) outputs: Vec<String>,
    pub(super) delivery_spec: BatchDeliverySpec,
}

#[derive(Debug, Deserialize)]
pub(super) struct BatchDeliverySpec {
    pub(super) format: String,
    #[serde(default)]
    pub(super) bit_depth: Option<u8>,
    #[serde(default)]
    pub(super) quality: Option<u8>,
}

#[derive(Debug, Deserialize)]
pub(super) struct BatchRecord {
    #[serde(default)]
    pub(super) name_template: Option<String>,
    #[serde(default)]
    pub(super) plan_hash: Option<String>,
    #[serde(default)]
    pub(super) geometry_request: Option<serde_json::Value>,
    pub(super) batch_id: String,
    pub(super) model_id: String,
    pub(super) device: String,
    pub(super) dtype: String,
    pub(super) seed: Option<i64>,
    pub(super) scale: Option<f64>,
    #[serde(default)]
    pub(super) parameters: BTreeMap<String, serde_json::Value>,
    pub(super) output_root: String,
    pub(super) output_directory: String,
    pub(super) preserve_tree: bool,
    pub(super) name_suffix: String,
    pub(super) conflict_policy: String,
    pub(super) delivery_spec: BatchDeliverySpec,
    pub(super) model_session: BatchModelSession,
    pub(super) items: Vec<BatchItemRecord>,
}

#[derive(Debug, Deserialize)]
pub(super) struct BatchModelSession {
    #[serde(default)]
    pub(super) reproducibility_status: Option<String>,
    #[serde(default)]
    pub(super) runtime: Option<RunRuntime>,
    #[serde(default)]
    pub(super) recipe: Option<BatchRecipe>,
}

#[derive(Debug, Deserialize)]
pub(super) struct BatchRecipe {
    pub(super) intent: String,
    pub(super) domain: String,
}

#[derive(Debug, Deserialize)]
pub(super) struct BatchItemExecutionSpec {
    #[serde(default)]
    pub(super) source: Option<String>,
    #[serde(default)]
    pub(super) delivery_spec: Option<BatchDeliverySpec>,
}

#[derive(Debug, Deserialize)]
pub(super) struct BatchItemRecord {
    pub(super) input: BatchInputRecord,
    pub(super) status: String,
    pub(super) run_id: Option<String>,
    pub(super) run_directory: Option<String>,
    pub(super) delivered_output: Option<String>,
    pub(super) delivered_output_sha256: Option<String>,
    pub(super) delivery: Option<BatchDelivery>,
    pub(super) error: Option<String>,
    #[serde(default)]
    pub(super) attempts: Vec<serde_json::Value>,
    #[serde(default)]
    pub(super) execution: Option<BatchItemExecutionSpec>,
}

#[derive(Debug, Deserialize)]
pub(super) struct BatchInputRecord {
    pub(super) item_id: String,
    pub(super) source_path: String,
    pub(super) source_sha256: String,
    pub(super) source_width: u32,
    pub(super) source_height: u32,
    pub(super) target_width: u32,
    pub(super) target_height: u32,
    pub(super) conflict_action: String,
}

#[derive(Debug, Deserialize)]
pub(super) struct BatchDelivery {
    pub(super) path: String,
    pub(super) sha256: String,
    pub(super) format: String,
    pub(super) width: u32,
    pub(super) height: u32,
    #[serde(default)]
    pub(super) bit_depth: Option<u8>,
    pub(super) verification_status: String,
    #[serde(default)]
    pub(super) metadata_detail_status: Option<String>,
    #[serde(default)]
    pub(super) source_icc_profile_sha256: Option<String>,
    #[serde(default)]
    pub(super) output_icc_profile_sha256: Option<String>,
    #[serde(default)]
    pub(super) orientation_policy: Option<String>,
    #[serde(default)]
    pub(super) source_orientation: Option<u8>,
    #[serde(default)]
    pub(super) output_orientation: Option<u8>,
    #[serde(default)]
    pub(super) exif_present: Option<bool>,
}

#[derive(Debug, Clone, Deserialize)]
pub(super) struct RunEvidence {
    pub(super) run_id: String,
    #[serde(default)]
    pub(super) timings: RunTimings,
    #[serde(default)]
    pub(super) quality_metrics: BTreeMap<String, serde_json::Value>,
    #[serde(default)]
    pub(super) artifacts: BTreeMap<String, serde_json::Value>,
    #[serde(default)]
    pub(super) adapter_metrics: BTreeMap<String, serde_json::Value>,
    #[serde(default)]
    pub(super) context: serde_json::Value,
}

#[derive(Debug, Default, Clone, Deserialize)]
pub(super) struct RunTimings {
    #[serde(default)]
    pub(super) total_seconds: f64,
}

#[derive(Debug, Deserialize)]
pub(super) struct RunRuntime {
    pub(super) status: String,
    pub(super) resolved: Option<ResolvedRuntime>,
}

#[derive(Debug, Deserialize)]
pub(super) struct ResolvedRuntime {
    pub(super) runtime_id: Option<String>,
    pub(super) framework: Option<String>,
    pub(super) provider: Option<String>,
    pub(super) device: Option<String>,
    pub(super) dtype: Option<String>,
}

#[derive(Debug, Deserialize)]
pub(super) struct JobRecord {
    pub(super) state: String,
    #[serde(default)]
    pub(super) attempts: Vec<serde_json::Value>,
    #[serde(default)]
    pub(super) transitions: Vec<JobTransition>,
}

#[derive(Debug, Deserialize)]
pub(super) struct JobTransition {
    #[serde(default)]
    pub(super) details: serde_json::Value,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct OutputPlanCheck {
    pub(super) code: String,
    pub(super) status: String,
    pub(super) detail: String,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct PlannedOutputGeometry {
    pub(super) source_width: u32,
    pub(super) source_height: u32,
    pub(super) target_width: u32,
    pub(super) target_height: u32,
    pub(super) effective_scale_x: f64,
    pub(super) effective_scale_y: f64,
    pub(super) aspect_ratio_changed: bool,
    pub(super) actual_megapixels: f64,
    pub(super) requested: serde_json::Value,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleOutputPlan {
    pub(super) plan_hash: String,
    pub(super) can_execute: bool,
    pub(super) output_path: String,
    pub(super) conflict_action: String,
    pub(super) geometry: PlannedOutputGeometry,
    pub(super) checks: Vec<OutputPlanCheck>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) source_bit_depth: Option<u8>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) source_icc_profile_sha256: Option<String>,
}

#[derive(Deserialize)]
pub(super) struct OutputPreflight {
    pub(super) dry_run: bool,
    pub(super) plan: OutputPreflightPlan,
}

#[derive(Deserialize)]
pub(super) struct OutputPreflightPlan {
    pub(super) command: String,
    pub(super) plan_hash: String,
    pub(super) can_execute: bool,
    pub(super) intent: OutputPreflightIntent,
    pub(super) checks: Vec<OutputPlanCheck>,
}

#[derive(Deserialize)]
pub(super) struct OutputPreflightIntent {
    #[serde(default)]
    pub(super) name_template: Option<String>,
    pub(super) geometry_request: serde_json::Value,
    pub(super) inputs: Vec<OutputPreflightInput>,
    pub(super) output_directory: String,
}

#[derive(Deserialize)]
pub(super) struct OutputPreflightInput {
    pub(super) source_path: String,
    pub(super) source_sha256: String,
    pub(super) destination: String,
    pub(super) conflict_action: String,
    pub(super) geometry: PlannedOutputGeometry,
    #[serde(default)]
    pub(super) source_bit_depth: Option<u8>,
    #[serde(default)]
    pub(super) source_icc_profile_sha256: Option<String>,
}

pub(super) fn bounded_text(bytes: &[u8]) -> String {
    let text = String::from_utf8_lossy(bytes).trim().to_string();
    if text.chars().count() <= MAX_ERROR_CHARS {
        return text;
    }
    let prefix: String = text.chars().take(MAX_ERROR_CHARS).collect();
    format!("{prefix}…")
}

pub(super) fn json_output_error(error: serde_json::Error, output: &Output) -> String {
    let stderr = bounded_text(&output.stderr);
    let detail = if stderr.is_empty() {
        bounded_text(&output.stdout)
    } else {
        stderr
    };
    format!("réponse JSON locale invalide ({error}) : {detail}")
}

pub(super) fn parse_machine_envelope<T: DeserializeOwned>(
    output: &Output,
) -> Result<MachineEnvelope<T>, String> {
    let stdout = String::from_utf8_lossy(&output.stdout);
    let raw: RawMachineEnvelope =
        serde_json::from_str(stdout.trim()).map_err(|error| json_output_error(error, output))?;
    let result = if matches!(raw.status.as_str(), "succeeded" | "partial") {
        match raw.result {
            None | Some(serde_json::Value::Null) => None,
            Some(value) => Some(
                serde_json::from_value(value).map_err(|error| json_output_error(error, output))?,
            ),
        }
    } else {
        None
    };
    Ok(MachineEnvelope {
        status: raw.status,
        result,
        error: raw.error,
    })
}

pub(super) fn progress_event_from_line(
    line: &str,
    operation_id: &str,
) -> Option<UpscaleProgressEvent> {
    let parsed: MachineProgressLine = serde_json::from_str(line).ok()?;
    if parsed.schema_version != 2 || !matches!(parsed.event.as_str(), "started" | "progress") {
        return None;
    }
    let progress = parsed.progress;
    Some(UpscaleProgressEvent {
        operation_id: operation_id.to_string(),
        event: parsed.event,
        phase: parsed.phase,
        current: progress.as_ref().map(|value| value.current),
        total: progress.as_ref().and_then(|value| value.total),
        unit: progress.as_ref().map(|value| value.unit.clone()),
        elapsed_seconds: progress.as_ref().map(|value| value.elapsed_seconds),
        phase_elapsed_seconds: progress.as_ref().map(|value| value.phase_elapsed_seconds),
        eta_seconds: progress.as_ref().and_then(|value| value.eta_seconds),
        eta_is_estimate: progress.as_ref().is_some_and(|value| value.eta_is_estimate),
        message: parsed.message,
    })
}

pub(super) fn is_false(value: &bool) -> bool {
    !*value
}

#[cfg(test)]
mod tests {
    #[cfg(unix)]
    use super::super::tests::{exit_status, machine_ui_error, parse_batch_envelope};
    use super::*;

    #[test]
    #[cfg(unix)]
    fn parses_the_typed_batch_envelope() {
        let stdout = r#"{"status":"succeeded","result":{"batch_id":"batch-1","batch_directory":"/tmp/batch-1","job_journal":"/tmp/batch-1/job.json","succeeded":1,"failed":0,"outputs":["/tmp/photo-upscaled-2x.png"],"delivery_spec":{"format":"png"}},"error":null}"#;
        let envelope = parse_batch_envelope(stdout, 0).unwrap();
        let result = envelope.result.unwrap();
        assert_eq!(result.batch_id, "batch-1");
        assert_eq!(result.outputs, vec!["/tmp/photo-upscaled-2x.png"]);
        assert_eq!(result.delivery_spec.format, "png");
    }

    #[test]
    #[cfg(unix)]
    fn reads_failed_preflight_status_before_success_fields() {
        let stdout = r#"{"status":"failed","result":{"dry_run":false,"plan":{}},"error":{"code":"preflight.failed","message":"Preflight checks failed","details":{"failed_checks":[{"code":"runtime.device","status":"failed","detail":"Device 'cuda' is not declared by lanczos"}]},"retryable":false}}"#;
        let envelope = parse_batch_envelope(stdout, 2).unwrap();
        assert_eq!(envelope.status, "failed");
        assert!(envelope.result.is_none());
        assert_eq!(envelope.error.as_ref().unwrap().code, "preflight.failed");
        let message = machine_ui_error(&envelope);
        assert!(message.starts_with("preflight.failed : "));
        assert!(!message.contains("batch_id"));
        assert!(!message.contains("JSON"));
    }

    #[test]
    #[cfg(unix)]
    fn reads_failed_envelope_with_null_result() {
        let stdout = r#"{"status":"failed","result":null,"error":{"code":"batch.configuration","message":"destination is not writable","details":{},"retryable":false}}"#;
        let envelope = parse_batch_envelope(stdout, 2).unwrap();
        assert_eq!(envelope.status, "failed");
        assert!(envelope.result.is_none());
        assert_eq!(
            machine_ui_error(&envelope),
            "batch.configuration : destination is not writable"
        );
    }

    #[test]
    #[cfg(unix)]
    fn shows_the_dedicated_unsupported_tiff_variant_code() {
        let stdout = r#"{"status":"failed","result":null,"error":{"code":"input.unsupported-tiff-variant","message":"BigTIFF big-endian (ordre des octets Motorola) non pris en charge : b16-be-big.tif. Réenregistrez l’image en TIFF classique ou en BigTIFF little-endian, puis réessayez.","details":{"variant":"bigtiff-big-endian"},"retryable":false}}"#;
        let envelope = parse_batch_envelope(stdout, 2).unwrap();
        let message = machine_ui_error(&envelope);

        // Same text as the bridge refusal in image_header.rs.
        assert_eq!(
            message,
            crate::image_header::refuse_unsupported_variant_message("b16-be-big.tif")
        );
        assert!(!message.starts_with("batch.configuration"));
    }

    #[test]
    #[cfg(unix)]
    fn keeps_retryable_interruption_details_without_a_batch_result() {
        let stdout = r#"{"status":"failed","result":null,"error":{"code":"batch.run.interrupted","message":"interrupted by SIGINT","details":{"source":"sigint","batch_directory":"/tmp/batch-1"},"retryable":true}}"#;
        let envelope = parse_batch_envelope(stdout, 130).unwrap();
        let error = envelope.error.unwrap();
        assert_eq!(envelope.status, "failed");
        assert!(envelope.result.is_none());
        assert_eq!(error.code, "batch.run.interrupted");
        assert!(error.retryable);
        assert_eq!(error.details["batch_directory"], "/tmp/batch-1");
    }

    #[test]
    #[cfg(unix)]
    fn still_requires_batch_id_on_partial_and_successful_envelopes() {
        let partial = r#"{"status":"partial","result":{"batch_id":"batch-2","batch_directory":"/tmp/batch-2","job_journal":"/tmp/batch-2/job.json","succeeded":1,"failed":1,"outputs":["/tmp/ok.png"],"delivery_spec":{"format":"png"}},"error":null}"#;
        let envelope = parse_batch_envelope(partial, 1).unwrap();
        assert_eq!(envelope.status, "partial");
        assert_eq!(envelope.result.unwrap().batch_id, "batch-2");

        let malformed =
            r#"{"status":"succeeded","result":{"dry_run":false,"plan":{}},"error":null}"#;
        let error = parse_batch_envelope(malformed, 0).unwrap_err();
        assert!(error.contains("réponse JSON locale invalide"));
        assert!(error.contains("batch_id"));
    }

    #[test]
    #[cfg(unix)]
    fn still_rejects_invalid_machine_json() {
        let error = parse_batch_envelope("{not-json", 1).unwrap_err();
        assert!(error.contains("réponse JSON locale invalide"));
    }

    #[test]
    #[cfg(unix)]
    fn parses_machine_envelopes_larger_than_the_error_bound() {
        let stdout = format!(
            r#"{{"status":"succeeded","result":{{"version":"0.5.0","padding":"{}"}},"error":null}}"#,
            "x".repeat(MAX_ERROR_CHARS + 500)
        );
        let output = Output {
            status: exit_status(0),
            stdout: stdout.into_bytes(),
            stderr: Vec::new(),
        };
        let envelope: MachineEnvelope<VersionResult> = parse_machine_envelope(&output).unwrap();
        assert_eq!(envelope.result.unwrap().version, "0.5.0");
    }

    #[test]
    fn bounds_process_errors_before_they_cross_ipc() {
        let text = bounded_text("é".repeat(MAX_ERROR_CHARS + 10).as_bytes());
        assert_eq!(text.chars().count(), MAX_ERROR_CHARS + 1);
        assert!(text.ends_with('…'));
    }

    #[test]
    fn translates_machine_progress_to_the_frontend_operation() {
        let line = r#"{"schema_version":2,"command":"batch.run","operation_id":"python-job","sequence":2,"emitted_at":"2026-08-29T10:00:00Z","phase":"inference","message":"Upscaling source.png","event":"progress","progress":{"current":1,"total":2,"unit":"images","elapsed_seconds":3.2,"phase_elapsed_seconds":2.1,"eta_seconds":2.1,"eta_is_estimate":true}}"#;
        let event = progress_event_from_line(line, "ui-operation").unwrap();

        assert_eq!(event.operation_id, "ui-operation");
        assert_eq!(event.phase.as_deref(), Some("inference"));
        assert_eq!((event.current, event.total), (Some(1), Some(2)));
        assert_eq!(event.eta_seconds, Some(2.1));
        assert!(event.eta_is_estimate);
        assert!(progress_event_from_line("plain diagnostic", "ui-operation").is_none());
    }
}
