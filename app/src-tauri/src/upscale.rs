use crate::controller::{
    DesktopController, DesktopControllerExecutionEvent, DesktopControllerProbe,
};
#[path = "deliveries.rs"]
pub mod deliveries;
#[path = "seedvr2.rs"]
pub mod seedvr2;
use serde::de::DeserializeOwned;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::env;
#[cfg(target_os = "macos")]
use std::ffi::CString;
use std::ffi::{OsStr, OsString};
use std::fs::{self, OpenOptions};
use std::io::{BufReader, Read, Write};
#[cfg(unix)]
use std::os::unix::process::ExitStatusExt;
#[cfg(windows)]
use std::os::windows::process::ExitStatusExt;
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Output, Stdio};
use std::sync::{Arc, Mutex, OnceLock};
use std::thread;
use std::time::{Duration, Instant};
use tauri::path::BaseDirectory;
use tauri::{Manager, State, ipc::Channel};
use tauri_plugin_dialog::DialogExt;

const SUPPORTED_IMAGE_EXTENSIONS: &[&str] = &["bmp", "jpeg", "jpg", "png", "tif", "tiff", "webp"];
const SUPPORTED_OUTPUT_FORMATS: &[&str] = &["jpeg", "png", "tiff", "webp"];
const MAX_ERROR_CHARS: usize = 4_096;
const LANCZOS_ENGINE_ID: &str = "lanczos";
const MFLUX_ENGINE_ID: &str = "mflux-seedvr2-3b";
const MAX_BATCH_IMAGES: usize = 200;
const MAX_DESKTOP_BATCH_ARGUMENTS: usize = 1024;
const DESKTOP_BATCH_TRAILING_FLAG_COUNT: usize = 8;
const RUNTIME_PROBE_TIMEOUT: Duration = Duration::from_secs(20);
const MODEL_VERIFICATION_TIMEOUT: Duration = Duration::from_secs(10 * 60);
const MODEL_REMOVAL_TIMEOUT: Duration = Duration::from_secs(60);
const MAX_MODEL_INSTALL_SOURCE_BYTES: u64 = 32 * 1024 * 1024 * 1024;
const MAX_COMPARISON_EXPORT_BYTES: usize = 48 * 1024 * 1024;
const MAX_COMPARISON_IMAGE_BYTES: u64 = 64 * 1024 * 1024;
const MAX_COMPARISON_PREVIEW_EDGE: u32 = 3_072;
const MAX_COMPARISON_PREVIEW_BYTES: u64 = 96 * 1024 * 1024;
const MAX_COMPARISON_PREVIEW_CACHE_BYTES: u64 = 512 * 1024 * 1024;
const MAX_COMPARISON_PREVIEW_FILES: usize = 64;
const MAX_MASTER_CROP_EDGE: u32 = 1_024;
const MIN_MASTER_CROP_EDGE: u32 = 32;
const MAX_MASTER_CROP_BYTES: u64 = 16 * 1024 * 1024;
const MAX_MASTER_CROP_CACHE_BYTES: u64 = 128 * 1024 * 1024;
const MAX_MASTER_CROP_FILES: usize = 32;
const MAX_RECIPE_BYTES: u64 = 1024 * 1024;
const MAX_SUPPORT_DIAGNOSTIC_BYTES: usize = 64 * 1024;
const MAX_COMMERCIAL_CHALLENGE_MANIFEST_BYTES: u64 = 256 * 1024;
const MAX_COMMERCIAL_IMPORT_RECEIPT_BYTES: u64 = 1024 * 1024;
const MAX_LATEST_UPSCALE_RUN_POINTER_BYTES: u64 = 16 * 1024;
const LATEST_UPSCALE_RUN_POINTER_FILE: &str = "latest-upscale-run-v1.json";
const COMMERCIAL_CHALLENGE_RESOURCE: &str = "corpus/smoke-v0.2/corpus.json";
const COMMERCIAL_CHALLENGE_DIRECTORY: &str = "Raster Upscale - challenge externe";
const COMMERCIAL_CHALLENGE_CASE_IDS: &[&str] = &[
    "clean-photo-01",
    "phone-jpeg-01",
    "portrait-01",
    "text-ui-document-01",
    "text-ui-document-02",
    "illustration-01",
    "archive-grain-01",
    "oversharpened-01",
];
const MAX_MODEL_CATALOG_ITEMS: usize = 32;
const APP_SUPPORTED_MODEL_IDS: &[&str] = &[LANCZOS_ENGINE_ID, MFLUX_ENGINE_ID];
const SUPPORT_DIAGNOSTIC_EXCLUDED_FIELDS: &[&str] = &[
    "images",
    "local-paths",
    "host-name",
    "user-name",
    "environment-variables",
    "credentials",
    "model-assets",
    "runtime-details",
];
const PNG_SIGNATURE: &[u8; 8] = b"\x89PNG\r\n\x1a\n";
const FAITHFUL_INTERMEDIATE_RELATIVE: &str = "artifacts/faithful-intermediate.png";
const AUDITION_LAB_PLAN_RELATIVE: &str = "audition-roi-plan.json";
const AUDITION_LAB_SUMMARY_RELATIVE: &str = "audition-roi-lab.json";
const POSTPROCESS_DIAGNOSTICS_RELATIVE: &str = "artifacts/postprocess.json";
const DIFFICULTY_SIGNAL_IDS: &[&str] = &[
    "clipping_low_fraction",
    "clipping_high_fraction",
    "clipping_total_delta_from_input",
    "redgrad_input_mae_rgb",
    "redgrad_input_ssim",
    "redgrad_input_mae_std",
    "face_art_residual_hf",
    "face_art_index",
    "face_art_oversharpen",
    "face_art_oversmooth",
    "face_art_clip_delta",
    "face_art_chroma_mae",
];
const CREATIVE_EXPERIMENTAL_INTENT: &str = "creative-experimental";
static BUNDLED_RUNTIME: OnceLock<PathBuf> = OnceLock::new();

#[derive(Debug, Default)]
struct ActiveUpscale {
    pid: Option<u32>,
    cancel_requested: bool,
    pause_requested: bool,
    control_ready: bool,
    pause_allowed: bool,
}

#[derive(Clone, Default)]
pub struct UpscaleTasks {
    active: Arc<Mutex<HashMap<String, ActiveUpscale>>>,
}

struct UpscaleTaskGuard {
    operation_id: String,
    tasks: UpscaleTasks,
}

impl Drop for UpscaleTaskGuard {
    fn drop(&mut self) {
        self.tasks.remove(&self.operation_id);
    }
}

enum CancelRequest {
    Missing,
    PendingSpawn,
    Running(u32),
}

enum PauseRequest {
    Missing,
    PendingReady,
    Running(u32),
}

enum ReadyControl {
    None,
    Pause(u32),
}

impl UpscaleTasks {
    fn is_cancel_requested(&self, operation_id: &str) -> bool {
        self.active.lock().map_or(true, |active| {
            active
                .get(operation_id)
                .is_none_or(|task| task.cancel_requested)
        })
    }

    fn reserve(&self, operation_id: &str) -> Result<UpscaleTaskGuard, String> {
        self.reserve_kind(operation_id, true)
    }

    fn reserve_nonpausable(&self, operation_id: &str) -> Result<UpscaleTaskGuard, String> {
        self.reserve_kind(operation_id, false)
    }

    fn reserve_kind(
        &self,
        operation_id: &str,
        pause_allowed: bool,
    ) -> Result<UpscaleTaskGuard, String> {
        if operation_id.trim().is_empty() {
            return Err("identifiant d’opération manquant".into());
        }
        let mut active = self
            .active
            .lock()
            .map_err(|_| "registre des traitements indisponible".to_string())?;
        if active.contains_key(operation_id) {
            return Err("un traitement porte déjà cet identifiant".into());
        }
        active.insert(
            operation_id.to_string(),
            ActiveUpscale {
                pause_allowed,
                ..Default::default()
            },
        );
        Ok(UpscaleTaskGuard {
            operation_id: operation_id.to_string(),
            tasks: self.clone(),
        })
    }

    fn attach_pid(&self, operation_id: &str, pid: u32) -> Result<bool, String> {
        let mut active = self
            .active
            .lock()
            .map_err(|_| "registre des traitements indisponible".to_string())?;
        let task = active
            .get_mut(operation_id)
            .ok_or_else(|| "traitement local introuvable".to_string())?;
        task.pid = Some(pid);
        Ok(task.cancel_requested)
    }

    fn request_cancel(&self, operation_id: &str) -> Result<CancelRequest, String> {
        let mut active = self
            .active
            .lock()
            .map_err(|_| "registre des traitements indisponible".to_string())?;
        let Some(task) = active.get_mut(operation_id) else {
            return Ok(CancelRequest::Missing);
        };
        task.cancel_requested = true;
        task.pause_requested = false;
        Ok(match task.pid {
            Some(pid) => CancelRequest::Running(pid),
            None => CancelRequest::PendingSpawn,
        })
    }

    fn request_pause(&self, operation_id: &str) -> Result<PauseRequest, String> {
        let mut active = self
            .active
            .lock()
            .map_err(|_| "registre des traitements indisponible".to_string())?;
        let Some(task) = active.get_mut(operation_id) else {
            return Ok(PauseRequest::Missing);
        };
        if task.cancel_requested {
            return Ok(PauseRequest::Missing);
        }
        if !task.pause_allowed {
            return Err("cette opération runtime permet l’annulation, pas la pause".into());
        }
        task.pause_requested = true;
        Ok(match (task.pid, task.control_ready) {
            (Some(pid), true) => {
                task.pause_requested = false;
                PauseRequest::Running(pid)
            }
            _ => PauseRequest::PendingReady,
        })
    }

    fn mark_control_ready(&self, operation_id: &str) -> Result<ReadyControl, String> {
        let mut active = self
            .active
            .lock()
            .map_err(|_| "registre des traitements indisponible".to_string())?;
        let Some(task) = active.get_mut(operation_id) else {
            return Ok(ReadyControl::None);
        };
        task.control_ready = true;
        if task.cancel_requested || !task.pause_requested {
            return Ok(ReadyControl::None);
        }
        let Some(pid) = task.pid else {
            return Ok(ReadyControl::None);
        };
        task.pause_requested = false;
        Ok(ReadyControl::Pause(pid))
    }

    fn remove(&self, operation_id: &str) {
        if let Ok(mut active) = self.active.lock() {
            active.remove(operation_id);
        }
    }
}

#[derive(Debug, Clone)]
struct Interpreter {
    program: OsString,
    label: String,
    source: String,
}

#[derive(Debug, Clone)]
struct MfluxRuntime {
    interpreter: Interpreter,
    model_root: PathBuf,
    version: String,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleRequest {
    name_template: Option<String>,
    input_path: String,
    output_root: String,
    scale: Option<u8>,
    geometry: Option<crate::output_geometry::OutputGeometry>,
    expected_plan_hash: Option<String>,
    output_format: String,
    engine_id: String,
    domain: String,
    treatment_profile: String,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AuditionRequest {
    input_path: String,
    scale: u8,
    roi: AuditionPixelRect,
    context_pixels: Option<u16>,
    candidates: Vec<AuditionCandidateRequest>,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct AuditionPixelRect {
    x: u32,
    y: u32,
    width: u32,
    height: u32,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
struct AuditionCandidateRequest {
    label: String,
    profile: String,
    domain: String,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
struct AuditionPlanCandidate {
    candidate_id: String,
    label: String,
    model_id: String,
    seed: Option<i64>,
    recipe_sha256: String,
    treatment_sha256: String,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
struct AuditionPlanRecord {
    schema_version: u8,
    document_type: String,
    source_sha256: String,
    source_width: u32,
    source_height: u32,
    scale: u8,
    roi: AuditionPixelRect,
    context_pixels: u16,
    crop: AuditionPixelRect,
    output_roi: AuditionPixelRect,
    candidates: Vec<AuditionPlanCandidate>,
    plan_sha256: String,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
struct AuditionCropRecord {
    path: String,
    source_roi_path: String,
    source_sha256: String,
    plan_sha256: String,
    crop_sha256: String,
    source_roi_sha256: String,
    width: u32,
    height: u32,
    has_alpha: bool,
    icc_profile_sha256: Option<String>,
    orientation_applied: bool,
    metadata_policy: String,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
struct AuditionRuntimeRecord {
    runtime_id: String,
    provider: String,
    device: String,
    dtype: String,
    fingerprint_sha256: String,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct AuditionCandidateResponse {
    candidate_id: String,
    label: String,
    model_id: String,
    recipe_sha256: String,
    treatment_sha256: String,
    plan_sha256: String,
    status: String,
    cache_hit: bool,
    cache_key: Option<String>,
    output_path: Option<String>,
    output_sha256: Option<String>,
    output_width: Option<u32>,
    output_height: Option<u32>,
    run_directory: Option<String>,
    runtime: Option<AuditionRuntimeRecord>,
    reproducibility_status: Option<String>,
    duration_ms: u128,
    error: Option<String>,
}

#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct AuditionResponse {
    schema_version: u8,
    document_type: String,
    audition_id: String,
    audition_directory: String,
    status: String,
    plan: AuditionPlanRecord,
    crop: AuditionCropRecord,
    crop_cache_hit: bool,
    candidates: Vec<AuditionCandidateResponse>,
    duration_ms: u128,
    warnings: Vec<String>,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleBatchRequest {
    #[serde(default)]
    input_paths: Vec<String>,
    output_root: Option<String>,
    scale: Option<u8>,
    output_format: Option<String>,
    engine_id: Option<String>,
    domain: Option<String>,
    treatment_profile: Option<String>,
    resume_batch: Option<String>,
    #[serde(default)]
    rerun_item_ids: Vec<String>,
    #[serde(default)]
    item_parameter_overlays: Vec<String>,
    #[serde(default)]
    item_geometry_overlays: Vec<String>,
    #[serde(default)]
    item_format_overlays: Vec<String>,
    #[serde(default)]
    item_model_overlays: Vec<String>,
    #[serde(default)]
    item_order: Vec<String>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PreparedImage {
    path: String,
    file_name: String,
    extension: String,
    size_bytes: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    width: Option<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    height: Option<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    bit_depth: Option<u8>,
    #[serde(skip_serializing_if = "Option::is_none")]
    mode: Option<String>,
    native16_admissible: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    native16_unavailable_reason: Option<String>,
}

#[derive(Debug, Deserialize)]
struct BatchInventoryMachineItem {
    path: String,
    relative_source: String,
}

#[derive(Debug, Deserialize)]
struct BatchInventoryMachineRejection {
    path: String,
    code: String,
    message: String,
}

#[derive(Debug, Deserialize)]
struct BatchInventoryMachineResult {
    items: Vec<BatchInventoryMachineItem>,
    rejections: Vec<BatchInventoryMachineRejection>,
    truncated: bool,
    recursive: bool,
    limit: u32,
    visited: u32,
}

#[derive(Debug, Deserialize)]
struct BatchItemIdsMachineItem {
    path: String,
    item_id: String,
}

#[derive(Debug, Deserialize)]
struct BatchItemIdsMachineResult {
    items: Vec<BatchItemIdsMachineItem>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct BatchItemIdentity {
    path: String,
    item_id: String,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct BatchFolderInventoryItem {
    path: String,
    relative_source: String,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct BatchFolderInventoryRejection {
    path: String,
    code: String,
    message: String,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct BatchFolderInventory {
    items: Vec<BatchFolderInventoryItem>,
    rejections: Vec<BatchFolderInventoryRejection>,
    truncated: bool,
    recursive: bool,
    limit: u32,
    visited: u32,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct RuntimeProbe {
    available: bool,
    version: Option<String>,
    interpreter: Option<String>,
    source: Option<String>,
    total_memory_bytes: Option<u64>,
    detail: String,
    controller: DesktopControllerProbe,
    engines: Vec<UpscaleEngineProbe>,
}

#[derive(Debug, Serialize)]
struct SupportDiagnosticApplication {
    product: &'static str,
    app_version: String,
    runtime_version: Option<String>,
    runtime_source_class: &'static str,
}

#[derive(Debug, Serialize)]
struct SupportDiagnosticPlatform {
    os: &'static str,
    os_version: Option<String>,
    architecture: String,
    total_memory_bytes: Option<u64>,
}

#[derive(Debug, Serialize)]
struct SupportDiagnosticEngine {
    engine_id: String,
    available: bool,
    experimental: bool,
    runtime_id: String,
    provider: String,
    device: String,
    dtype: String,
    reason_code: Option<&'static str>,
}

#[derive(Debug, Serialize)]
struct SupportDiagnosticRuntime {
    core_available: bool,
    status: &'static str,
    core_reason_code: Option<&'static str>,
    engines: Vec<SupportDiagnosticEngine>,
}

#[derive(Debug, Serialize)]
struct SupportDiagnosticPrivacy {
    profile: &'static str,
    status: &'static str,
    local_only: bool,
    inspection: &'static str,
    excluded_fields: &'static [&'static str],
    omission_count: usize,
    redaction_count: u8,
}

#[derive(Debug, Serialize)]
struct SupportDiagnosticDocument {
    schema_version: u8,
    document_type: &'static str,
    created_at_unix_ms: u128,
    diagnostic_id: String,
    application: SupportDiagnosticApplication,
    platform: SupportDiagnosticPlatform,
    runtime: SupportDiagnosticRuntime,
    privacy: SupportDiagnosticPrivacy,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SupportDiagnosticExport {
    path: String,
    file_name: String,
    diagnostic_id: String,
    privacy_profile: &'static str,
    omitted_field_count: usize,
}

#[derive(Debug, Deserialize)]
struct MachineCommercialChallengeExport {
    path: PathBuf,
    manifest_path: PathBuf,
    case_count: usize,
    corpus_id: Option<String>,
    challenge_id: Option<String>,
    conflict_action: String,
    skipped: bool,
}

#[derive(Debug, Deserialize)]
struct CommercialChallengeDocument {
    schema_version: u8,
    kind: String,
    challenge_id: String,
    corpus_id: String,
    corpus_manifest: String,
    corpus_sha256: String,
    cases: Vec<CommercialChallengeCase>,
    privacy: CommercialChallengePrivacy,
    comparison_scope: CommercialChallengeScope,
}

#[derive(Debug, Deserialize)]
struct CommercialChallengeCase {
    case_id: String,
    input_file: String,
    reference_width: u32,
    reference_height: u32,
}

#[derive(Debug, Deserialize)]
struct CommercialChallengePrivacy {
    local_only: bool,
    user_content_included: bool,
    absolute_paths_included: bool,
}

#[derive(Debug, Deserialize)]
struct CommercialChallengeScope {
    output_quality_only: bool,
    performance_equity_claimed: bool,
    timing_rule: String,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct CommercialChallengeExport {
    path: String,
    folder_name: String,
    manifest_path: String,
    case_count: usize,
    corpus_id: String,
    challenge_id: String,
    corpus_sha256: String,
    conflict_action: String,
}

#[derive(Debug, Deserialize)]
struct MachineCommercialChallengeImport {
    session_id: String,
    session_path: PathBuf,
    model_id: String,
    challenge_id: String,
    application: String,
    application_version: String,
    model_name: String,
    preset: String,
    execution_mode: String,
    output_color_space: String,
    succeeded: usize,
    failed: usize,
    receipt_path: PathBuf,
}

#[derive(Debug, Deserialize)]
struct CommercialImportReceiptDocument {
    schema_version: u8,
    kind: String,
    challenge_id: String,
    challenge_sha256: String,
    corpus_id: String,
    corpus_sha256: String,
    metadata: CommercialImportMetadataDocument,
    outputs: Vec<CommercialOutputReceiptDocument>,
}

#[derive(Debug, Deserialize)]
struct CommercialImportMetadataDocument {
    application: String,
    application_version: String,
    model_name: String,
    preset: String,
    execution_mode: String,
    output_color_space: String,
}

#[derive(Debug, Deserialize)]
struct CommercialOutputReceiptDocument {
    case_id: String,
    output_file: String,
    sha256: String,
    width: u32,
    height: u32,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct CommercialChallengeImport {
    session_id: String,
    session_path: String,
    folder_name: String,
    model_id: String,
    challenge_id: String,
    application: String,
    application_version: String,
    model_name: String,
    preset: String,
    execution_mode: String,
    output_color_space: String,
    case_count: usize,
    receipt_path: String,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelCatalogSnapshot {
    models: Vec<ModelCatalogItem>,
    count: usize,
    cache: String,
    #[serde(skip_deserializing)]
    cache_size_bytes: u64,
    #[serde(skip_deserializing)]
    free_space_bytes: u64,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelCatalogItem {
    id: String,
    display_name: String,
    status: String,
    adapter: String,
    model_contract: ModelContractSummary,
    runtime_contract: ModelRuntimeContractSummary,
    runtime_available: bool,
    runtime_detail: String,
    readiness: ModelReadinessSummary,
    #[serde(skip_deserializing)]
    app_supported: bool,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelContractSummary {
    family: String,
    domains: Vec<String>,
    native_scales: Vec<f64>,
    arbitrary_target_size: bool,
    channels: ModelChannelSummary,
    tiling: ModelTilingSummary,
    controls: Vec<String>,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct ModelChannelSummary {
    input: Vec<String>,
    output: Vec<String>,
    alpha: String,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct ModelTilingSummary {
    pixel: bool,
    latent: bool,
    vae: bool,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelRuntimeContractSummary {
    id: String,
    framework: String,
    execution: String,
    providers: Vec<ModelRuntimeProviderSummary>,
    conversion: ModelRuntimeConversionSummary,
    cache: ModelRuntimeCacheSummary,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct ModelRuntimeProviderSummary {
    id: String,
    device: String,
    dtypes: Vec<String>,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct ModelRuntimeConversionSummary {
    mode: String,
    format: Option<String>,
    cacheable: bool,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelRuntimeCacheSummary {
    mode: String,
    scope: String,
    key_fields: Vec<String>,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelReadinessSummary {
    schema_version: u8,
    model_id: String,
    conditions: Vec<String>,
    installed: bool,
    verified: bool,
    runtime_ready: bool,
    runtime_available: bool,
    runtime_detail: String,
    license_resolved: bool,
    assets: Vec<ModelAssetSummary>,
    licenses: ModelLicenseGroups,
    storage: ModelStorageSummary,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelAssetSummary {
    id: String,
    role: String,
    required: bool,
    state: String,
    source: String,
    revision: Option<String>,
    sha256: Option<String>,
    filename: Option<String>,
    size_bytes: Option<u64>,
    installed_size_bytes: Option<u64>,
    serialization: Option<String>,
    trust: String,
    license: String,
    license_url: Option<String>,
    license_status: String,
    redistributable: Option<bool>,
    commercial_use: Option<bool>,
    verification_basis: Option<String>,
    reason: Option<String>,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelLicenseGroups {
    code: Vec<ModelLicenseSummary>,
    weights: Vec<ModelLicenseSummary>,
    base_models: Vec<ModelLicenseSummary>,
    vae: Vec<ModelLicenseSummary>,
    tokenizer: Vec<ModelLicenseSummary>,
    data: Vec<ModelLicenseSummary>,
    other: Vec<ModelLicenseSummary>,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelLicenseSummary {
    id: String,
    license: String,
    status: String,
    repository: Option<String>,
    revision: Option<String>,
    license_url: Option<String>,
    redistributable: Option<bool>,
    commercial_use: Option<bool>,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelStorageSummary {
    cache_root: String,
    cache_size_bytes: u64,
    free_space_bytes: u64,
    required_download_bytes: Option<u64>,
    fits_available_space: Option<bool>,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelVerificationSnapshot {
    model_id: String,
    valid: bool,
    statuses: Vec<ModelVerificationAssetStatus>,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelVerificationAssetStatus {
    model_id: String,
    asset_id: Option<String>,
    state: String,
    expected_sha256: Option<String>,
    actual_sha256: Option<String>,
    expected_size_bytes: Option<u64>,
    actual_size_bytes: Option<u64>,
    reason: Option<String>,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelAssetInstallationSnapshot {
    model_id: String,
    asset_id: String,
    status: ModelVerificationAssetStatus,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all(serialize = "camelCase", deserialize = "snake_case"))]
pub struct ModelRemovalSnapshot {
    model_id: String,
    removed: bool,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleEngineProbe {
    #[serde(skip_serializing_if = "Option::is_none")]
    source: Option<String>,
    engine_id: String,
    label: String,
    available: bool,
    experimental: bool,
    runtime_id: String,
    provider: String,
    device: String,
    dtype: String,
    detail: String,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleRuntime {
    status: String,
    runtime_id: Option<String>,
    framework: Option<String>,
    provider: Option<String>,
    device: Option<String>,
    dtype: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct FaithfulIntermediate {
    path: String,
    sha256: String,
    width: u32,
    height: u32,
    size_bytes: u64,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct AuditionLabCandidate {
    candidate_id: String,
    label: String,
    model_id: String,
    recipe_sha256: String,
    treatment_sha256: String,
    status: String,
    cache_hit: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    runtime_id: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    provider: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    device: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    dtype: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct AuditionLabEvidence {
    plan_sha256: String,
    source_sha256: String,
    scale: u8,
    roi: AuditionPixelRect,
    crop: AuditionPixelRect,
    output_roi: AuditionPixelRect,
    context_pixels: u16,
    crop_cache_hit: bool,
    crop_sha256: String,
    source_roi_sha256: String,
    candidates: Vec<AuditionLabCandidate>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DifficultySignal {
    signal_id: String,
    category: String,
    label: String,
    value_label: String,
    unit: String,
    protocol: String,
    calibration: String,
    availability: String,
    limitation: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DifficultyRoiReading {
    signal_id: String,
    value_label: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DifficultyRoi {
    roi_id: String,
    label: String,
    x: u32,
    y: u32,
    width: u32,
    height: u32,
    readings: Vec<DifficultyRoiReading>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DifficultyMap {
    signals: Vec<DifficultySignal>,
    rois: Vec<DifficultyRoi>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct TileSeams {
    vertical_px: Vec<u32>,
    horizontal_px: Vec<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    tile_count: Option<u32>,
    protocol: String,
    limitation: String,
}

#[derive(Debug, Deserialize)]
struct StoredPostprocessDiagnostics {
    document_type: String,
    #[serde(default)]
    signals: Vec<StoredPostprocessSignal>,
}

#[derive(Debug, Deserialize)]
struct StoredPostprocessSignal {
    signal_id: String,
    category: String,
    label: String,
    #[serde(default)]
    value: serde_json::Value,
    unit: String,
    protocol: String,
    calibration: String,
    availability: String,
    limitation: String,
}

#[derive(Debug, Deserialize)]
struct StoredAuditionLabCandidate {
    candidate_id: String,
    label: String,
    model_id: String,
    recipe_sha256: String,
    treatment_sha256: String,
    status: String,
    cache_hit: bool,
    #[serde(default)]
    runtime: Option<AuditionRuntimeRecord>,
}

#[derive(Debug, Deserialize)]
struct StoredAuditionLab {
    document_type: String,
    plan_sha256: String,
    crop_cache_hit: bool,
    crop_sha256: String,
    source_roi_sha256: String,
    candidates: Vec<StoredAuditionLabCandidate>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleResponse {
    name_template: Option<String>,
    run_id: String,
    run_directory: String,
    output_path: String,
    job_journal: String,
    status: String,
    scale: Option<u8>,
    geometry: crate::output_geometry::OutputGeometry,
    duration_ms: u128,
    reproducibility_status: String,
    quality_metrics: BTreeMap<String, f64>,
    runtime: UpscaleRuntime,
    output_format: String,
    output_width: u32,
    output_height: u32,
    output_size_bytes: u64,
    conflict_action: String,
    delivery_verification_status: String,
    engine_id: String,
    intent: Option<String>,
    domain: Option<String>,
    output_bit_depth: u8,
    #[serde(skip_serializing_if = "Option::is_none")]
    faithful_intermediate: Option<FaithfulIntermediate>,
    #[serde(skip_serializing_if = "Option::is_none")]
    recipe_hash: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    output_sha256: Option<String>,
    #[serde(default, skip_serializing_if = "is_false")]
    invention_allowed: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    audition_lab: Option<AuditionLabEvidence>,
    #[serde(skip_serializing_if = "Option::is_none")]
    difficulty_map: Option<DifficultyMap>,
    #[serde(skip_serializing_if = "Option::is_none")]
    tile_seams: Option<TileSeams>,
    #[serde(skip_serializing_if = "Option::is_none")]
    created_file_facts: Option<CreatedFileFacts>,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
struct CreatedFileFacts {
    color: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    source_icc_profile_sha256: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    output_icc_profile_sha256: Option<String>,
    orientation: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    source_orientation: Option<u8>,
    #[serde(skip_serializing_if = "Option::is_none")]
    output_orientation: Option<u8>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleInspection {
    source: PreparedImage,
    output_root: String,
    result: UpscaleResponse,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields, rename_all = "camelCase")]
struct LatestUpscaleRunPointer {
    schema_version: u8,
    run_directory: String,
    updated_at_unix_ms: u128,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleRecipeSummary {
    path: String,
    recipe_id: String,
    recipe_hash: String,
    intent: String,
    domain: String,
    model_id: String,
    treatment_profile: String,
    qualification_status: String,
    recommendation_status: String,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ComparisonPreview {
    source_path: String,
    preview_path: String,
    source_width: u32,
    source_height: u32,
    preview_width: u32,
    preview_height: u32,
    optimized: bool,
    cache_hit: bool,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct MasterCrop {
    source_path: String,
    crop_path: String,
    crop_x: u32,
    crop_y: u32,
    crop_width: u32,
    crop_height: u32,
    master_width: u32,
    master_height: u32,
    master_bit_depth: u8,
    master_color_space: String,
    master_has_alpha: bool,
    preview_bit_depth: u8,
    preview_color_space: String,
    preview_has_alpha: bool,
    cache_hit: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct MasterCropRect {
    x: u32,
    y: u32,
    width: u32,
    height: u32,
}

#[derive(Debug, Clone, PartialEq)]
struct SipsProperties {
    width: u32,
    height: u32,
    bits_per_sample: u8,
    space: String,
    has_alpha: bool,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleBatchResponse {
    batch_id: String,
    batch_directory: String,
    job_journal: String,
    status: String,
    scale: u8,
    output_format: String,
    output_root: String,
    engine_id: String,
    intent: Option<String>,
    domain: Option<String>,
    duration_ms: u128,
    reproducibility_status: String,
    runtime: UpscaleRuntime,
    succeeded: u32,
    failed: u32,
    skipped: u32,
    attempts: usize,
    items: Vec<UpscaleBatchItem>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleBatchItem {
    item_id: String,
    source_path: String,
    file_name: String,
    source_width: u32,
    source_height: u32,
    target_width: u32,
    target_height: u32,
    status: String,
    output_path: Option<String>,
    output_size_bytes: Option<u64>,
    output_width: Option<u32>,
    output_height: Option<u32>,
    output_format: String,
    output_bit_depth: Option<u8>,
    delivery_source: String,
    conflict_action: String,
    delivery_verification_status: Option<String>,
    error: Option<String>,
    attempt_count: usize,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleProgressEvent {
    operation_id: String,
    event: String,
    phase: Option<String>,
    current: Option<u64>,
    total: Option<u64>,
    unit: Option<String>,
    elapsed_seconds: Option<f64>,
    phase_elapsed_seconds: Option<f64>,
    eta_seconds: Option<f64>,
    eta_is_estimate: bool,
    message: Option<String>,
}

#[derive(Debug, Deserialize)]
struct MachineProgressLine {
    schema_version: u8,
    event: String,
    phase: Option<String>,
    message: Option<String>,
    progress: Option<MachineProgressValue>,
}

#[derive(Debug, Deserialize)]
struct MachineProgressValue {
    current: u64,
    total: Option<u64>,
    unit: String,
    elapsed_seconds: f64,
    phase_elapsed_seconds: f64,
    eta_seconds: Option<f64>,
    eta_is_estimate: bool,
}

#[derive(Debug, Deserialize)]
struct MachineEnvelope<T> {
    status: String,
    result: Option<T>,
    error: Option<MachineError>,
}

#[derive(Debug, Deserialize)]
struct RawMachineEnvelope {
    status: String,
    #[serde(default)]
    result: Option<serde_json::Value>,
    #[serde(default)]
    error: Option<MachineError>,
}

#[derive(Debug, Deserialize)]
struct MachineError {
    code: String,
    message: String,
    #[serde(default)]
    details: serde_json::Value,
    #[serde(default)]
    retryable: bool,
}

#[derive(Debug, Deserialize)]
struct VersionResult {
    version: String,
}

#[derive(Debug, Deserialize)]
struct RecipeValidationResult {
    path: PathBuf,
    recipe_id: String,
    recipe_hash: String,
    intent: String,
    domain: String,
    model_id: String,
    parameters: BTreeMap<String, serde_json::Value>,
    qualification_status: String,
    recommendation_status: String,
}

#[derive(Debug, Deserialize)]
struct RecipeExportResult {
    path: PathBuf,
    recipe: RecipeDocument,
}

#[derive(Debug, Deserialize)]
struct RecipeDocument {
    recipe_id: String,
    recipe_hash: String,
    intent: String,
    domain: String,
    model_id: String,
    parameters: BTreeMap<String, serde_json::Value>,
    qualification_status: String,
    recommendation_status: String,
}

#[derive(Debug, Deserialize)]
struct ModelShowResult {
    readiness: ModelReadiness,
}

#[derive(Debug, Deserialize)]
struct ModelReadiness {
    installed: bool,
    verified: bool,
    runtime_ready: bool,
    runtime_detail: String,
    assets: Vec<ModelAssetReadiness>,
}

#[derive(Debug, Deserialize)]
struct ModelAssetReadiness {
    required: bool,
    state: String,
    path: Option<String>,
}

#[derive(Debug, Deserialize)]
struct MfluxProbeReport {
    ready_without_model_load: bool,
    packages: BTreeMap<String, Option<String>>,
    imports: BTreeMap<String, serde_json::Value>,
}

#[derive(Debug, Deserialize)]
struct BatchRunResult {
    #[serde(default)]
    plan_hash: Option<String>,
    batch_id: String,
    batch_directory: String,
    job_journal: String,
    succeeded: u32,
    failed: u32,
    #[serde(default)]
    skipped: u32,
    #[serde(default)]
    paused: bool,
    outputs: Vec<String>,
    delivery_spec: BatchDeliverySpec,
}

#[derive(Debug, Deserialize)]
struct BatchDeliverySpec {
    format: String,
    #[serde(default)]
    bit_depth: Option<u8>,
    #[serde(default)]
    quality: Option<u8>,
}

#[derive(Debug, Deserialize)]
struct BatchRecord {
    #[serde(default)]
    name_template: Option<String>,
    #[serde(default)]
    plan_hash: Option<String>,
    #[serde(default)]
    geometry_request: Option<serde_json::Value>,
    batch_id: String,
    model_id: String,
    device: String,
    dtype: String,
    seed: Option<i64>,
    scale: Option<f64>,
    #[serde(default)]
    parameters: BTreeMap<String, serde_json::Value>,
    output_root: String,
    output_directory: String,
    preserve_tree: bool,
    name_suffix: String,
    conflict_policy: String,
    delivery_spec: BatchDeliverySpec,
    model_session: BatchModelSession,
    items: Vec<BatchItemRecord>,
}

#[derive(Debug, Deserialize)]
struct BatchModelSession {
    #[serde(default)]
    reproducibility_status: Option<String>,
    #[serde(default)]
    runtime: Option<RunRuntime>,
    #[serde(default)]
    recipe: Option<BatchRecipe>,
}

#[derive(Debug, Deserialize)]
struct BatchRecipe {
    intent: String,
    domain: String,
}

#[derive(Debug, Deserialize)]
struct BatchItemExecutionSpec {
    #[serde(default)]
    source: Option<String>,
    #[serde(default)]
    delivery_spec: Option<BatchDeliverySpec>,
}

#[derive(Debug, Deserialize)]
struct BatchItemRecord {
    input: BatchInputRecord,
    status: String,
    run_id: Option<String>,
    run_directory: Option<String>,
    delivered_output: Option<String>,
    delivered_output_sha256: Option<String>,
    delivery: Option<BatchDelivery>,
    error: Option<String>,
    #[serde(default)]
    attempts: Vec<serde_json::Value>,
    #[serde(default)]
    execution: Option<BatchItemExecutionSpec>,
}

#[derive(Debug, Deserialize)]
struct BatchInputRecord {
    item_id: String,
    source_path: String,
    source_sha256: String,
    source_width: u32,
    source_height: u32,
    target_width: u32,
    target_height: u32,
    conflict_action: String,
}

#[derive(Debug, Deserialize)]
struct BatchDelivery {
    path: String,
    sha256: String,
    format: String,
    width: u32,
    height: u32,
    #[serde(default)]
    bit_depth: Option<u8>,
    verification_status: String,
    #[serde(default)]
    metadata_detail_status: Option<String>,
    #[serde(default)]
    source_icc_profile_sha256: Option<String>,
    #[serde(default)]
    output_icc_profile_sha256: Option<String>,
    #[serde(default)]
    orientation_policy: Option<String>,
    #[serde(default)]
    source_orientation: Option<u8>,
    #[serde(default)]
    output_orientation: Option<u8>,
    #[serde(default)]
    exif_present: Option<bool>,
}

#[derive(Debug, Clone, Deserialize)]
struct RunEvidence {
    run_id: String,
    #[serde(default)]
    timings: RunTimings,
    #[serde(default)]
    quality_metrics: BTreeMap<String, serde_json::Value>,
    #[serde(default)]
    artifacts: BTreeMap<String, serde_json::Value>,
    #[serde(default)]
    adapter_metrics: BTreeMap<String, serde_json::Value>,
    #[serde(default)]
    context: serde_json::Value,
}

#[derive(Debug, Default, Clone, Deserialize)]
struct RunTimings {
    #[serde(default)]
    total_seconds: f64,
}

#[derive(Debug, Deserialize)]
struct RunRuntime {
    status: String,
    resolved: Option<ResolvedRuntime>,
}

#[derive(Debug, Deserialize)]
struct ResolvedRuntime {
    runtime_id: Option<String>,
    framework: Option<String>,
    provider: Option<String>,
    device: Option<String>,
    dtype: Option<String>,
}

#[derive(Debug, Deserialize)]
struct JobRecord {
    state: String,
    #[serde(default)]
    attempts: Vec<serde_json::Value>,
    #[serde(default)]
    transitions: Vec<JobTransition>,
}

#[derive(Debug, Deserialize)]
struct JobTransition {
    #[serde(default)]
    details: serde_json::Value,
}

struct BatchExecution {
    interpreter: Interpreter,
    arguments: Vec<String>,
    environment: Vec<(OsString, OsString)>,
    expected_batch_directory: Option<PathBuf>,
}

fn repo_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .and_then(Path::parent)
        .expect("src-tauri must live under app/")
        .to_path_buf()
}

pub fn configure_bundled_runtime(path: PathBuf) -> Result<(), String> {
    if !path.is_absolute() {
        return Err("le sidecar intégré doit avoir un chemin absolu".into());
    }
    let canonical = path
        .canonicalize()
        .map_err(|error| format!("sidecar intégré inaccessible : {error}"))?;
    if !canonical.is_file() {
        return Err("le sidecar intégré n’est pas un fichier".into());
    }
    match BUNDLED_RUNTIME.set(canonical.clone()) {
        Ok(()) => Ok(()),
        Err(_) if BUNDLED_RUNTIME.get() == Some(&canonical) => Ok(()),
        Err(_) => Err("un autre sidecar intégré est déjà configuré".into()),
    }
}

pub fn bundled_runtime_for_executable(executable: &Path) -> Result<Option<PathBuf>, String> {
    let Some(directory) = executable.parent() else {
        return Ok(None);
    };
    let contents = directory.parent().filter(|contents| {
        directory.file_name() == Some(OsStr::new("MacOS"))
            && contents.file_name() == Some(OsStr::new("Contents"))
    });
    if let Some(contents) = contents {
        let runtime = contents.join("Helpers/Raster Runtime.app");
        if runtime.exists() || runtime.is_symlink() {
            let candidate = runtime.join("Contents/MacOS/raster-upscale-sidecar");
            return if candidate.is_file() {
                Ok(Some(candidate))
            } else {
                Err("runtime intégré incomplet ; reconstruisez ou réinstallez l’application".into())
            };
        }
    }
    // Existing one-file bundles remain readable, but an incomplete new bundle
    // must never silently select a development Python or an older sidecar.
    let legacy = directory.join("raster-upscale-sidecar");
    if legacy.is_file() {
        return Ok(Some(legacy));
    }
    if contents.is_some() {
        return Err("runtime intégré absent ; reconstruisez ou réinstallez l’application".into());
    }
    Ok(None)
}

fn interpreter_working_directory(interpreter: &Interpreter) -> PathBuf {
    if matches!(
        interpreter.source.as_str(),
        "sidecar intégré" | "environment" | "managed" | "development"
    ) {
        Path::new(&interpreter.program)
            .parent()
            .map(Path::to_path_buf)
            .unwrap_or_else(repo_root)
    } else {
        repo_root()
    }
}

fn interpreter_candidates() -> Result<Vec<Interpreter>, String> {
    if let Some(sidecar) = BUNDLED_RUNTIME.get() {
        return Ok(vec![Interpreter {
            program: sidecar.as_os_str().to_owned(),
            label: "sidecar Python intégré".into(),
            source: "sidecar intégré".into(),
        }]);
    }

    if let Some(configured) = env::var_os("RASTER_UPSCALE_PYTHON") {
        let path = PathBuf::from(configured);
        if !path.is_absolute() {
            return Err("RASTER_UPSCALE_PYTHON doit être un chemin absolu".into());
        }
        if !path.is_file() {
            return Err(format!(
                "interpréteur configuré introuvable : {}",
                path.display()
            ));
        }
        return Ok(vec![Interpreter {
            program: path.as_os_str().to_owned(),
            label: path.display().to_string(),
            source: "RASTER_UPSCALE_PYTHON".into(),
        }]);
    }

    let project_python = repo_root().join(".venv/bin/python");
    let mut candidates = Vec::new();
    if project_python.is_file() {
        candidates.push(Interpreter {
            program: project_python.as_os_str().to_owned(),
            label: project_python.display().to_string(),
            source: "environnement du projet".into(),
        });
    }
    candidates.push(Interpreter {
        program: OsString::from("python3"),
        label: "python3".into(),
        source: "PATH local".into(),
    });
    Ok(candidates)
}

fn bounded_text(bytes: &[u8]) -> String {
    let text = String::from_utf8_lossy(bytes).trim().to_string();
    if text.chars().count() <= MAX_ERROR_CHARS {
        return text;
    }
    let prefix: String = text.chars().take(MAX_ERROR_CHARS).collect();
    format!("{prefix}…")
}

fn json_output_error(error: serde_json::Error, output: &Output) -> String {
    let stderr = bounded_text(&output.stderr);
    let detail = if stderr.is_empty() {
        bounded_text(&output.stdout)
    } else {
        stderr
    };
    format!("réponse JSON locale invalide ({error}) : {detail}")
}

fn parse_machine_envelope<T: DeserializeOwned>(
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

fn run_python_with_environment(
    interpreter: &Interpreter,
    arguments: &[&str],
    environment: &[(OsString, OsString)],
) -> Result<Output, String> {
    let mut command = Command::new(&interpreter.program);
    command
        .args(["-m", "raster_upscale"])
        .args(arguments)
        .current_dir(interpreter_working_directory(interpreter))
        .env("PYTHONUTF8", "1")
        .envs(environment.iter().cloned());
    run_command_with_timeout(&mut command, RUNTIME_PROBE_TIMEOUT, &interpreter.label)
}

fn run_python(interpreter: &Interpreter, arguments: &[&str]) -> Result<Output, String> {
    run_python_with_environment(interpreter, arguments, &[])
}

fn run_command_with_timeout(
    command: &mut Command,
    timeout: Duration,
    label: &str,
) -> Result<Output, String> {
    run_command_with_timeout_and_cancel(command, timeout, label, None)
}

fn run_command_with_timeout_and_cancel(
    command: &mut Command,
    timeout: Duration,
    label: &str,
    cancellation: Option<(&UpscaleTasks, &str)>,
) -> Result<Output, String> {
    let cancelled = || cancellation.is_some_and(|(tasks, id)| tasks.is_cancel_requested(id));
    if cancelled() {
        return Err("vérification de sortie annulée".into());
    }
    let mut child = command
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|error| format!("impossible de lancer {label} : {error}"))?;
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| format!("sortie de {label} indisponible"))?;
    let stderr = child
        .stderr
        .take()
        .ok_or_else(|| format!("diagnostic de {label} indisponible"))?;
    let stdout_thread = thread::spawn(move || {
        let mut bytes = Vec::new();
        let result = BufReader::new(stdout).read_to_end(&mut bytes);
        (result, bytes)
    });
    let stderr_thread = thread::spawn(move || {
        let mut bytes = Vec::new();
        let result = BufReader::new(stderr).read_to_end(&mut bytes);
        (result, bytes)
    });
    let started = Instant::now();
    let status = loop {
        if cancelled() {
            let _ = child.kill();
            let _ = child.wait();
            let _ = stdout_thread.join();
            let _ = stderr_thread.join();
            return Err("vérification de sortie annulée".into());
        }
        match child.try_wait() {
            Ok(Some(status)) => break status,
            Ok(None) if started.elapsed() >= timeout => {
                let _ = child.kill();
                let _ = child.wait();
                let _ = stdout_thread.join();
                let _ = stderr_thread.join();
                return Err(format!(
                    "la vérification {label} a dépassé {} secondes et a été arrêtée",
                    timeout.as_secs()
                ));
            }
            Ok(None) => thread::sleep(Duration::from_millis(50)),
            Err(error) => {
                let _ = child.kill();
                let _ = child.wait();
                let _ = stdout_thread.join();
                let _ = stderr_thread.join();
                return Err(format!("vérification {label} interrompue : {error}"));
            }
        }
    };
    let (stdout_result, stdout) = stdout_thread
        .join()
        .map_err(|_| format!("lecture de la sortie de {label} interrompue"))?;
    stdout_result.map_err(|error| format!("sortie de {label} illisible : {error}"))?;
    let (stderr_result, stderr) = stderr_thread
        .join()
        .map_err(|_| format!("lecture du diagnostic de {label} interrompue"))?;
    stderr_result.map_err(|error| format!("diagnostic de {label} illisible : {error}"))?;
    Ok(Output {
        status,
        stdout,
        stderr,
    })
}

fn progress_event_from_line(line: &str, operation_id: &str) -> Option<UpscaleProgressEvent> {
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

#[cfg(unix)]
fn interrupt_process(pid: u32) -> Result<(), String> {
    let result = unsafe { libc::kill(pid as libc::pid_t, libc::SIGINT) };
    if result == 0 {
        return Ok(());
    }
    let error = std::io::Error::last_os_error();
    if error.raw_os_error() == Some(libc::ESRCH) {
        return Ok(());
    }
    Err(format!(
        "impossible d’annuler le traitement local : {error}"
    ))
}

#[cfg(not(unix))]
fn interrupt_process(_pid: u32) -> Result<(), String> {
    Err("l’annulation coopérative est disponible sur macOS et Unix".into())
}

#[cfg(unix)]
fn pause_process(pid: u32) -> Result<(), String> {
    let result = unsafe { libc::kill(pid as libc::pid_t, libc::SIGUSR1) };
    if result == 0 {
        return Ok(());
    }
    let error = std::io::Error::last_os_error();
    if error.raw_os_error() == Some(libc::ESRCH) {
        return Ok(());
    }
    Err(format!(
        "impossible de mettre la file d’attente locale en pause : {error}"
    ))
}

#[cfg(not(unix))]
fn pause_process(_pid: u32) -> Result<(), String> {
    Err("la pause coopérative est disponible sur macOS et Unix".into())
}

fn run_python_streaming(
    controller: &DesktopController,
    interpreter: &Interpreter,
    command: &str,
    arguments: &[String],
    environment: &[(OsString, OsString)],
    operation_id: &str,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: &UpscaleTasks,
) -> Result<Output, String> {
    let mut control_error = None;
    let result = controller.execute(
        &interpreter.program,
        &interpreter_working_directory(interpreter),
        command,
        arguments,
        environment,
        operation_id,
        |event| match event {
            DesktopControllerExecutionEvent::Accepted(pid) => {
                match tasks.attach_pid(operation_id, pid) {
                    Ok(true) => {
                        if let Err(error) = interrupt_process(pid) {
                            control_error.get_or_insert(error);
                        }
                    }
                    Ok(false) => {}
                    Err(error) => {
                        control_error.get_or_insert(error);
                    }
                }
            }
            DesktopControllerExecutionEvent::Progress(progress) => {
                let Some(event) = serde_json::to_string(&progress)
                    .ok()
                    .and_then(|line| progress_event_from_line(&line, operation_id))
                else {
                    control_error.get_or_insert("progression locale incompatible".into());
                    return;
                };
                match tasks.mark_control_ready(operation_id) {
                    Ok(ReadyControl::Pause(pid)) => {
                        if let Err(error) = pause_process(pid) {
                            control_error.get_or_insert(error);
                        }
                    }
                    Ok(ReadyControl::None) => {}
                    Err(error) => {
                        control_error.get_or_insert(error);
                    }
                }
                let _ = on_event.send(event);
            }
        },
    )?;
    if let Some(error) = control_error {
        return Err(error);
    }
    Ok(Output {
        status: exit_status_from_code(result.exit_code),
        stdout: result.stdout,
        stderr: result.stderr,
    })
}

#[cfg(unix)]
fn exit_status_from_code(exit_code: i32) -> std::process::ExitStatus {
    let raw = if exit_code >= 0 {
        (exit_code & 0xff) << 8
    } else {
        (-exit_code) & 0x7f
    };
    std::process::ExitStatus::from_raw(raw)
}

#[cfg(windows)]
fn exit_status_from_code(exit_code: i32) -> std::process::ExitStatus {
    std::process::ExitStatus::from_raw(exit_code as u32)
}

fn mflux_interpreter_candidate() -> Result<Interpreter, String> {
    seedvr2::resolve_interpreter()
}

fn mflux_parent_environment(interpreter: &Interpreter) -> Vec<(OsString, OsString)> {
    vec![
        (
            OsString::from("RASTER_UPSCALE_MFLUX_PYTHON"),
            interpreter.program.clone(),
        ),
        (OsString::from("HF_HUB_OFFLINE"), OsString::from("1")),
        (OsString::from("TRANSFORMERS_OFFLINE"), OsString::from("1")),
        (
            OsString::from("HF_HUB_DISABLE_TELEMETRY"),
            OsString::from("1"),
        ),
    ]
}

fn verified_mflux_model_root(readiness: &ModelReadiness) -> Result<PathBuf, String> {
    if !readiness.installed || !readiness.verified || !readiness.runtime_ready {
        return Err(format!(
            "SeedVR2/MLX n’est pas prêt : {}",
            readiness.runtime_detail
        ));
    }
    let mut model_root: Option<PathBuf> = None;
    for asset in readiness.assets.iter().filter(|asset| asset.required) {
        if asset.state != "verified" {
            return Err("les poids SeedVR2 gérés ne sont pas tous vérifiés".into());
        }
        let path = asset
            .path
            .as_deref()
            .map(PathBuf::from)
            .ok_or_else(|| "chemin d’un poids SeedVR2 vérifié absent".to_string())?;
        let parent = path
            .parent()
            .ok_or_else(|| "dossier des poids SeedVR2 invalide".to_string())?
            .to_path_buf();
        if let Some(expected) = &model_root {
            if expected != &parent {
                return Err("les poids SeedVR2 vérifiés ne partagent pas le même dossier".into());
            }
        } else {
            model_root = Some(parent);
        }
    }
    model_root.ok_or_else(|| "aucun poids SeedVR2 requis n’est déclaré".to_string())
}

fn probe_mflux_runtime(core: &Interpreter) -> Result<MfluxRuntime, String> {
    let interpreter = mflux_interpreter_candidate()?;
    let mut environment = mflux_parent_environment(&interpreter);
    let output = run_python_with_environment(
        core,
        &["models", "show", MFLUX_ENGINE_ID, "--json"],
        &environment,
    )?;
    let envelope: MachineEnvelope<ModelShowResult> = parse_machine_envelope(&output)?;
    if envelope.status != "succeeded" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        return Err("le catalogue local n’a pas validé SeedVR2/MLX".into());
    }
    let readiness = envelope
        .result
        .ok_or_else(|| "état SeedVR2/MLX absent du catalogue local".to_string())?
        .readiness;
    let model_root = verified_mflux_model_root(&readiness)?;
    environment.push((
        OsString::from("RASTER_UPSCALE_MFLUX_MODEL_PATH"),
        model_root.as_os_str().to_owned(),
    ));

    let mut probe_command = Command::new(&interpreter.program);
    probe_command
        .args(["-I", "-m", "raster_upscale.runtimes.seedvr2_probe"])
        .current_dir(interpreter_working_directory(&interpreter))
        .env("PYTHONUTF8", "1")
        .envs(environment.iter().cloned());
    let probe_output =
        run_command_with_timeout(&mut probe_command, RUNTIME_PROBE_TIMEOUT, "MLX/Metal")?;
    let probe: MfluxProbeReport =
        serde_json::from_slice(&probe_output.stdout).map_err(|error| {
            let diagnostics = bounded_text(&probe_output.stderr);
            format!("sonde MLX/Metal invalide ({error}) : {diagnostics}")
        })?;
    if !probe.ready_without_model_load || !probe_output.status.success() {
        let failures = probe
            .imports
            .iter()
            .filter(|(_, value)| !value.as_bool().unwrap_or(false))
            .map(|(name, value)| format!("{name}={value}"))
            .collect::<Vec<_>>()
            .join(" ; ");
        return Err(if failures.is_empty() {
            "MLX/Metal n’est pas disponible dans cette session macOS".into()
        } else {
            format!("MLX/Metal indisponible : {failures}")
        });
    }
    let version = probe
        .packages
        .get("mflux")
        .and_then(Clone::clone)
        .unwrap_or_else(|| "inconnue".into());
    Ok(MfluxRuntime {
        interpreter,
        model_root,
        version,
    })
}

fn probe_interpreter(interpreter: &Interpreter) -> Result<String, String> {
    let output = run_python(interpreter, &["version", "--json"])?;
    let envelope: MachineEnvelope<VersionResult> = parse_machine_envelope(&output)?;
    if envelope.status != "succeeded" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        return Err("le runtime local n’a pas confirmé sa version".into());
    }
    envelope
        .result
        .map(|result| result.version)
        .ok_or_else(|| "version absente de la réponse locale".into())
}

fn resolve_runtime() -> Result<(Interpreter, String), String> {
    let mut failures = Vec::new();
    for interpreter in interpreter_candidates()? {
        match probe_interpreter(&interpreter) {
            Ok(version) => return Ok((interpreter, version)),
            Err(error) => failures.push(format!("{} ({error})", interpreter.label)),
        }
    }
    Err(format!(
        "runtime Raster Upscale indisponible : {}",
        failures.join(" ; ")
    ))
}

#[cfg(target_os = "macos")]
fn host_total_memory_bytes() -> Option<u64> {
    let name = CString::new("hw.memsize").ok()?;
    let mut value = 0_u64;
    let mut value_size = std::mem::size_of::<u64>();
    // SAFETY: `hw.memsize` writes one u64 into the provided, correctly sized buffer.
    let status = unsafe {
        libc::sysctlbyname(
            name.as_ptr(),
            (&mut value as *mut u64).cast::<libc::c_void>(),
            &mut value_size,
            std::ptr::null_mut(),
            0,
        )
    };
    (status == 0 && value_size == std::mem::size_of::<u64>() && value > 0).then_some(value)
}

#[cfg(not(target_os = "macos"))]
fn host_total_memory_bytes() -> Option<u64> {
    None
}

fn image_extension(path: &Path) -> Result<String, String> {
    let extension = path
        .extension()
        .and_then(|value| value.to_str())
        .map(str::to_ascii_lowercase)
        .ok_or_else(|| "l’image doit avoir une extension reconnue".to_string())?;
    if !SUPPORTED_IMAGE_EXTENSIONS.contains(&extension.as_str()) {
        return Err(format!(
            "format .{extension} non pris en charge ; utilise PNG, JPEG, WebP, TIFF ou BMP"
        ));
    }
    Ok(extension)
}

fn canonical_image(path: &str) -> Result<(PathBuf, String, fs::Metadata), String> {
    let candidate = Path::new(path);
    if !candidate.is_absolute() {
        return Err("le chemin de l’image doit être absolu".into());
    }
    let canonical = candidate
        .canonicalize()
        .map_err(|error| format!("image inaccessible : {error}"))?;
    let metadata =
        fs::metadata(&canonical).map_err(|error| format!("image inaccessible : {error}"))?;
    if !metadata.is_file() {
        return Err("la source doit être un fichier image".into());
    }
    let extension = image_extension(&canonical)?;
    Ok((canonical, extension, metadata))
}

fn canonical_output_root(path: &str) -> Result<PathBuf, String> {
    let candidate = Path::new(path);
    if !candidate.is_absolute() {
        return Err("le dossier de destination doit être absolu".into());
    }
    let canonical = candidate
        .canonicalize()
        .map_err(|error| format!("dossier de destination inaccessible : {error}"))?;
    if !canonical.is_dir() {
        return Err("la destination doit être un dossier existant".into());
    }
    Ok(canonical)
}

fn validated_output_format(value: &str) -> Result<String, String> {
    let normalized = value.to_ascii_lowercase();
    if !SUPPORTED_OUTPUT_FORMATS.contains(&normalized.as_str()) {
        return Err("le format de sortie doit être PNG, JPEG, WebP ou TIFF".into());
    }
    Ok(normalized)
}

fn validated_recipe_domain(engine_id: &str, domain: &str) -> Result<String, String> {
    let supported = match engine_id {
        LANCZOS_ENGINE_ID => matches!(
            domain,
            "photo" | "document-text" | "illustration-screen" | "archive"
        ),
        MFLUX_ENGINE_ID => domain == "photo",
        _ => false,
    };
    if !supported {
        return Err(format!(
            "le moteur {engine_id} ne déclare pas le domaine {domain}"
        ));
    }
    Ok(domain.to_string())
}

fn recipe_execution_contract(
    treatment_profile: &str,
    domain: &str,
) -> Result<(&'static str, &'static str, Vec<&'static str>), String> {
    match treatment_profile {
        "lanczos-faithful" => {
            validated_recipe_domain(LANCZOS_ENGINE_ID, domain)?;
            Ok((
                LANCZOS_ENGINE_ID,
                "faithful",
                vec!["reducing_gap=3.0", "sharpening=0.0"],
            ))
        }
        "lanczos-crisp" => {
            validated_recipe_domain(LANCZOS_ENGINE_ID, domain)?;
            Ok((
                LANCZOS_ENGINE_ID,
                "restore",
                vec!["reducing_gap=3.0", "sharpening=0.65"],
            ))
        }
        "seedvr2-balanced" => {
            validated_recipe_domain(MFLUX_ENGINE_ID, domain)?;
            Ok((
                MFLUX_ENGINE_ID,
                "creative-experimental",
                vec!["quantize_bits=8", "softness=0.0", "mlx_cache_limit_gb=0"],
            ))
        }
        _ => Err("le profil de traitement n’est pas pris en charge dans l’app macOS".into()),
    }
}

fn treatment_profile_from_recipe(
    model_id: &str,
    intent: &str,
    parameters: &BTreeMap<String, serde_json::Value>,
) -> Result<&'static str, String> {
    let profile = match (model_id, intent) {
        (LANCZOS_ENGINE_ID, "faithful")
            if parameters
                == &serde_json::from_value(serde_json::json!({
                    "reducing_gap": 3.0,
                    "sharpening": 0.0
                }))
                .expect("static faithful parameter map") =>
        {
            "lanczos-faithful"
        }
        (LANCZOS_ENGINE_ID, "restore")
            if parameters
                == &serde_json::from_value(serde_json::json!({
                    "reducing_gap": 3.0,
                    "sharpening": 0.65
                }))
                .expect("static crisp parameter map") =>
        {
            "lanczos-crisp"
        }
        (MFLUX_ENGINE_ID, "creative-experimental")
            if parameters
                == &serde_json::from_value(serde_json::json!({
                    "quantize_bits": 8,
                    "softness": 0.0,
                    "mlx_cache_limit_gb": 0.0
                }))
                .expect("static SeedVR2 parameter map") =>
        {
            "seedvr2-balanced"
        }
        _ => {
            return Err(
                "la recette ne correspond pas à un traitement exact autorisé par l’app macOS"
                    .into(),
            );
        }
    };
    Ok(profile)
}

fn validated_recipe_path(path: &Path, must_exist: bool) -> Result<PathBuf, String> {
    if !path.is_absolute() {
        return Err("le chemin de recette doit être absolu".into());
    }
    if path.extension().and_then(|value| value.to_str()) != Some("json") {
        return Err("la recette doit utiliser l’extension .json".into());
    }
    if must_exist {
        let metadata = fs::symlink_metadata(path)
            .map_err(|error| format!("recette locale inaccessible : {error}"))?;
        if metadata.file_type().is_symlink() {
            return Err("la recette locale ne peut pas être un lien symbolique".into());
        }
        if !metadata.is_file() {
            return Err("la recette locale doit être un fichier".into());
        }
        if metadata.len() > MAX_RECIPE_BYTES {
            return Err("la recette locale dépasse la limite de 1 Mo".into());
        }
        return path
            .canonicalize()
            .map_err(|error| format!("recette locale inaccessible : {error}"));
    }

    let parent = path
        .parent()
        .ok_or_else(|| "dossier de recette absent".to_string())?
        .canonicalize()
        .map_err(|error| format!("dossier de recette inaccessible : {error}"))?;
    if !parent.is_dir() {
        return Err("la destination de recette doit être un dossier existant".into());
    }
    if let Ok(metadata) = fs::symlink_metadata(path) {
        if metadata.file_type().is_symlink() {
            return Err("la recette exportée ne peut pas remplacer un lien symbolique".into());
        }
        if !metadata.is_file() {
            return Err("la destination de recette doit être un fichier".into());
        }
    }
    let file_name = path
        .file_name()
        .ok_or_else(|| "nom de recette absent".to_string())?;
    Ok(parent.join(file_name))
}

fn recipe_summary_from_validation(
    result: RecipeValidationResult,
) -> Result<UpscaleRecipeSummary, String> {
    let treatment_profile =
        treatment_profile_from_recipe(&result.model_id, &result.intent, &result.parameters)?;
    Ok(UpscaleRecipeSummary {
        path: result.path.display().to_string(),
        recipe_id: result.recipe_id,
        recipe_hash: result.recipe_hash,
        intent: result.intent,
        domain: result.domain,
        model_id: result.model_id,
        treatment_profile: treatment_profile.into(),
        qualification_status: result.qualification_status,
        recommendation_status: result.recommendation_status,
    })
}

fn recipe_summary_from_export(result: RecipeExportResult) -> Result<UpscaleRecipeSummary, String> {
    let treatment_profile = treatment_profile_from_recipe(
        &result.recipe.model_id,
        &result.recipe.intent,
        &result.recipe.parameters,
    )?;
    Ok(UpscaleRecipeSummary {
        path: result.path.display().to_string(),
        recipe_id: result.recipe.recipe_id,
        recipe_hash: result.recipe.recipe_hash,
        intent: result.recipe.intent,
        domain: result.recipe.domain,
        model_id: result.recipe.model_id,
        treatment_profile: treatment_profile.into(),
        qualification_status: result.recipe.qualification_status,
        recommendation_status: result.recipe.recommendation_status,
    })
}

fn checked_recipe_summary(summary: UpscaleRecipeSummary) -> Result<UpscaleRecipeSummary, String> {
    let (expected_model, expected_intent, _) =
        recipe_execution_contract(&summary.treatment_profile, &summary.domain)?;
    if summary.model_id != expected_model || summary.intent != expected_intent {
        return Err("l’intention de la recette ne correspond pas au moteur local".into());
    }
    if summary.recipe_id.trim().is_empty()
        || summary.recipe_hash.len() != 64
        || !summary
            .recipe_hash
            .bytes()
            .all(|value| value.is_ascii_hexdigit())
    {
        return Err("l’identité canonique de la recette est invalide".into());
    }
    Ok(summary)
}

fn import_recipe_from_path(path: &Path) -> Result<UpscaleRecipeSummary, String> {
    let path = validated_recipe_path(path, true)?;
    let (interpreter, _) = resolve_runtime()?;
    let path_text = path
        .to_str()
        .ok_or_else(|| "chemin de recette non UTF-8".to_string())?;
    let output = run_python(&interpreter, &["recipe", "validate", path_text, "--json"])?;
    let envelope: MachineEnvelope<RecipeValidationResult> = parse_machine_envelope(&output)?;
    if envelope.status != "succeeded" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        return Err("la recette locale n’a pas été validée".into());
    }
    let mut summary = recipe_summary_from_validation(
        envelope
            .result
            .ok_or_else(|| "résultat de validation de recette absent".to_string())?,
    )?;
    summary.path = path.display().to_string();
    checked_recipe_summary(summary)
}

fn export_recipe_to_path(
    path: &Path,
    engine_id: &str,
    domain: &str,
    treatment_profile: &str,
) -> Result<UpscaleRecipeSummary, String> {
    let path = validated_recipe_path(path, false)?;
    let (expected_engine, intent, parameters) =
        recipe_execution_contract(treatment_profile, domain)?;
    if engine_id != expected_engine {
        return Err("le moteur et le profil de traitement ne concordent pas".into());
    }
    let (interpreter, _) = resolve_runtime()?;
    let path_text = path
        .to_str()
        .ok_or_else(|| "chemin de recette non UTF-8".to_string())?;
    let mut arguments = vec![
        "recipe".to_string(),
        "export".into(),
        "--model".into(),
        engine_id.into(),
        "--intent".into(),
        intent.into(),
        "--domain".into(),
        domain.into(),
        "--output".into(),
        path_text.into(),
        "--on-conflict".into(),
        "overwrite".into(),
        "--json".into(),
    ];
    for parameter in parameters {
        arguments.push("--param".into());
        arguments.push(parameter.into());
    }
    let argument_refs = arguments.iter().map(String::as_str).collect::<Vec<_>>();
    let output = run_python(&interpreter, &argument_refs)?;
    let envelope: MachineEnvelope<RecipeExportResult> = parse_machine_envelope(&output)?;
    if envelope.status != "succeeded" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        return Err("l’export de recette locale a échoué".into());
    }
    let mut summary = recipe_summary_from_export(
        envelope
            .result
            .ok_or_else(|| "résultat d’export de recette absent".to_string())?,
    )?;
    let canonical = validated_recipe_path(&path, true)?;
    summary.path = canonical.display().to_string();
    checked_recipe_summary(summary)
}

fn suggested_recipe_name(treatment_profile: &str, domain: &str) -> Result<String, String> {
    recipe_execution_contract(treatment_profile, domain)?;
    Ok(format!(
        "raster-upscale-{domain}-{treatment_profile}.recipe.json"
    ))
}

fn checked_commercial_challenge_export(
    result: MachineCommercialChallengeExport,
    parent: &Path,
) -> Result<CommercialChallengeExport, String> {
    if result.skipped {
        return Err("le challenge externe a été ignoré au lieu d’être créé".into());
    }
    if result.case_count != COMMERCIAL_CHALLENGE_CASE_IDS.len() {
        return Err("le challenge externe ne contient pas les huit cas verrouillés".into());
    }
    if result.conflict_action != "use" && result.conflict_action != "rename" {
        return Err("la résolution de destination du challenge est invalide".into());
    }

    let canonical_parent = parent
        .canonicalize()
        .map_err(|error| format!("destination du challenge inaccessible : {error}"))?;
    let canonical_root = result
        .path
        .canonicalize()
        .map_err(|error| format!("dossier du challenge inaccessible : {error}"))?;
    if !canonical_root.is_dir() || !canonical_root.starts_with(&canonical_parent) {
        return Err("le challenge créé sort de la destination choisie".into());
    }
    let manifest_metadata = fs::symlink_metadata(&result.manifest_path)
        .map_err(|error| format!("manifeste du challenge inaccessible : {error}"))?;
    if manifest_metadata.file_type().is_symlink()
        || !manifest_metadata.is_file()
        || manifest_metadata.len() > MAX_COMMERCIAL_CHALLENGE_MANIFEST_BYTES
    {
        return Err("le manifeste du challenge n’est pas un JSON local borné".into());
    }
    let canonical_manifest = result
        .manifest_path
        .canonicalize()
        .map_err(|error| format!("manifeste du challenge inaccessible : {error}"))?;
    if canonical_manifest.parent() != Some(canonical_root.as_path())
        || canonical_manifest
            .file_name()
            .and_then(|name| name.to_str())
            != Some("challenge.json")
    {
        return Err("le manifeste du challenge sort de son dossier".into());
    }

    let document: CommercialChallengeDocument =
        read_json_file(&canonical_manifest, "manifeste du challenge")?;
    if document.schema_version != 2
        || document.kind != "commercial-challenge"
        || document.corpus_manifest != "protocol/corpus.json"
        || document.challenge_id.len() != 64
        || document.corpus_sha256.len() != 64
        || !document
            .challenge_id
            .bytes()
            .all(|value| value.is_ascii_hexdigit())
        || !document
            .corpus_sha256
            .bytes()
            .all(|value| value.is_ascii_hexdigit())
    {
        return Err("le contrat versionné du challenge est invalide".into());
    }
    if !document.privacy.local_only
        || document.privacy.user_content_included
        || document.privacy.absolute_paths_included
        || !document.comparison_scope.output_quality_only
        || document.comparison_scope.performance_equity_claimed
        || document.comparison_scope.timing_rule != "host-specific"
    {
        return Err("les garanties locales du challenge ne sont pas respectées".into());
    }
    if result.corpus_id.as_deref() != Some(document.corpus_id.as_str())
        || result.challenge_id.as_deref() != Some(document.challenge_id.as_str())
    {
        return Err("l’identité du challenge ne correspond pas à la réponse locale".into());
    }

    let actual_case_ids = document
        .cases
        .iter()
        .map(|case| case.case_id.as_str())
        .collect::<HashSet<_>>();
    let expected_case_ids = COMMERCIAL_CHALLENGE_CASE_IDS
        .iter()
        .copied()
        .collect::<HashSet<_>>();
    if document.cases.len() != expected_case_ids.len() || actual_case_ids != expected_case_ids {
        return Err(
            "les identifiants du challenge ne correspondent pas au protocole verrouillé".into(),
        );
    }
    let inputs = canonical_root.join("inputs");
    let outputs = canonical_root.join("outputs");
    if !inputs.is_dir() || !outputs.is_dir() {
        return Err("les dossiers inputs/ et outputs/ du challenge sont absents".into());
    }
    for case in &document.cases {
        let input_name = Path::new(&case.input_file);
        if input_name.file_name() != Some(input_name.as_os_str())
            || !inputs.join(input_name).is_file()
        {
            return Err(format!(
                "entrée du challenge absente ou invalide : {}",
                case.case_id
            ));
        }
    }
    let portable_manifest = canonical_root.join(&document.corpus_manifest);
    if !portable_manifest.is_file()
        || sha256_file(&portable_manifest, "corpus portable")? != document.corpus_sha256
    {
        return Err("le corpus portable du challenge ne correspond pas à son empreinte".into());
    }

    let folder_name = canonical_root
        .file_name()
        .and_then(|name| name.to_str())
        .ok_or_else(|| "nom du dossier de challenge invalide".to_string())?
        .to_string();
    Ok(CommercialChallengeExport {
        path: canonical_root.display().to_string(),
        folder_name,
        manifest_path: canonical_manifest.display().to_string(),
        case_count: document.cases.len(),
        corpus_id: document.corpus_id,
        challenge_id: document.challenge_id,
        corpus_sha256: document.corpus_sha256,
        conflict_action: result.conflict_action,
    })
}

fn export_commercial_challenge_to_parent(
    corpus_manifest: &Path,
    parent: &Path,
) -> Result<CommercialChallengeExport, String> {
    let canonical_parent = parent
        .canonicalize()
        .map_err(|error| format!("destination du challenge inaccessible : {error}"))?;
    if !canonical_parent.is_dir() {
        return Err("la destination du challenge doit être un dossier existant".into());
    }
    let canonical_corpus = corpus_manifest
        .canonicalize()
        .map_err(|error| format!("corpus intégré inaccessible : {error}"))?;
    if !canonical_corpus.is_file() {
        return Err("le corpus intégré doit être un fichier".into());
    }
    let destination = canonical_parent.join(COMMERCIAL_CHALLENGE_DIRECTORY);
    let corpus_text = canonical_corpus
        .to_str()
        .ok_or_else(|| "chemin du corpus intégré non UTF-8".to_string())?;
    let destination_text = destination
        .to_str()
        .ok_or_else(|| "destination du challenge non UTF-8".to_string())?;
    let mut arguments = vec![
        "export".to_string(),
        "commercial-challenge".into(),
        "--corpus".into(),
        corpus_text.into(),
        "--output".into(),
        destination_text.into(),
        "--on-conflict".into(),
        "rename".into(),
        "--json".into(),
    ];
    for case_id in COMMERCIAL_CHALLENGE_CASE_IDS {
        arguments.push("--case".into());
        arguments.push((*case_id).into());
    }
    let (interpreter, _) = resolve_runtime()?;
    let argument_refs = arguments.iter().map(String::as_str).collect::<Vec<_>>();
    let output = run_python(&interpreter, &argument_refs)?;
    let envelope: MachineEnvelope<MachineCommercialChallengeExport> =
        parse_machine_envelope(&output)?;
    if envelope.status != "succeeded" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        return Err("l’export du challenge externe a échoué".into());
    }
    checked_commercial_challenge_export(
        envelope
            .result
            .ok_or_else(|| "résultat du challenge externe absent".to_string())?,
        &canonical_parent,
    )
}

fn normalized_commercial_import_field(
    value: &str,
    label: &str,
    max_bytes: usize,
) -> Result<String, String> {
    let normalized = value.split_whitespace().collect::<Vec<_>>().join(" ");
    if normalized.is_empty()
        || normalized.len() > max_bytes
        || normalized.chars().any(char::is_control)
    {
        return Err(format!("{label} est absent ou dépasse le contrat local"));
    }
    Ok(normalized)
}

fn prepare_commercial_import_root(root: &Path) -> Result<PathBuf, String> {
    if let Ok(metadata) = fs::symlink_metadata(root) {
        if metadata.file_type().is_symlink() || !metadata.is_dir() {
            return Err("le stockage des imports commerciaux doit être un dossier local".into());
        }
    } else {
        fs::create_dir_all(root)
            .map_err(|error| format!("stockage des imports commerciaux inaccessible : {error}"))?;
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(root, fs::Permissions::from_mode(0o700)).map_err(|error| {
            format!("permissions du stockage des imports commerciaux invalides : {error}")
        })?;
    }
    root.canonicalize()
        .map_err(|error| format!("stockage des imports commerciaux non résolu : {error}"))
}

fn checked_existing_commercial_challenge(
    challenge_directory: &Path,
) -> Result<(PathBuf, PathBuf, CommercialChallengeDocument), String> {
    let root = challenge_directory
        .canonicalize()
        .map_err(|error| format!("challenge externe inaccessible : {error}"))?;
    if !root.is_dir() {
        return Err("le challenge externe doit être un dossier".into());
    }
    let manifest = root.join("challenge.json");
    let metadata = fs::symlink_metadata(&manifest)
        .map_err(|error| format!("manifeste du challenge inaccessible : {error}"))?;
    if metadata.file_type().is_symlink()
        || !metadata.is_file()
        || metadata.len() > MAX_COMMERCIAL_CHALLENGE_MANIFEST_BYTES
    {
        return Err("le manifeste du challenge n’est pas un JSON local borné".into());
    }
    let document: CommercialChallengeDocument =
        read_json_file(&manifest, "manifeste du challenge")?;
    if document.schema_version != 2
        || document.kind != "commercial-challenge"
        || document.corpus_manifest != "protocol/corpus.json"
        || !document.privacy.local_only
        || document.privacy.user_content_included
        || document.privacy.absolute_paths_included
        || !document.comparison_scope.output_quality_only
        || document.comparison_scope.performance_equity_claimed
        || document.comparison_scope.timing_rule != "host-specific"
    {
        return Err("le dossier sélectionné n’est pas un challenge local v2 valide".into());
    }
    let actual_case_ids = document
        .cases
        .iter()
        .map(|case| case.case_id.as_str())
        .collect::<HashSet<_>>();
    let expected_case_ids = COMMERCIAL_CHALLENGE_CASE_IDS
        .iter()
        .copied()
        .collect::<HashSet<_>>();
    if document.cases.len() != expected_case_ids.len() || actual_case_ids != expected_case_ids {
        return Err("le challenge sélectionné ne contient pas les huit cas verrouillés".into());
    }
    let portable_manifest = root.join(&document.corpus_manifest);
    let portable_metadata = fs::symlink_metadata(&portable_manifest)
        .map_err(|error| format!("corpus portable inaccessible : {error}"))?;
    if portable_metadata.file_type().is_symlink()
        || !portable_metadata.is_file()
        || sha256_file(&portable_manifest, "corpus portable")? != document.corpus_sha256
    {
        return Err("le corpus portable ne correspond pas au challenge".into());
    }
    if !root.join("inputs").is_dir() || !root.join("outputs").is_dir() {
        return Err("les dossiers inputs/ et outputs/ du challenge sont absents".into());
    }
    Ok((root, manifest, document))
}

fn checked_commercial_challenge_import(
    result: MachineCommercialChallengeImport,
    output_root: &Path,
    manifest: &Path,
    challenge: &CommercialChallengeDocument,
    expected_metadata: &CommercialImportMetadataDocument,
) -> Result<CommercialChallengeImport, String> {
    if result.succeeded != COMMERCIAL_CHALLENGE_CASE_IDS.len() || result.failed != 0 {
        return Err("l’import commercial n’a pas validé les huit sorties".into());
    }
    if result.challenge_id != challenge.challenge_id
        || result.application != expected_metadata.application
        || result.application_version != expected_metadata.application_version
        || result.model_name != expected_metadata.model_name
        || result.preset != expected_metadata.preset
        || result.execution_mode != expected_metadata.execution_mode
        || result.output_color_space != expected_metadata.output_color_space
        || !valid_catalog_id(&result.model_id)
    {
        return Err("la réponse de l’import commercial ne correspond pas à la demande".into());
    }
    let canonical_session = result
        .session_path
        .canonicalize()
        .map_err(|error| format!("session commerciale inaccessible : {error}"))?;
    if !canonical_session.is_dir() || !canonical_session.starts_with(output_root) {
        return Err("la session commerciale sort du stockage local autorisé".into());
    }
    if canonical_session.file_name().and_then(|name| name.to_str())
        != Some(result.session_id.as_str())
        || !canonical_session.join("session.json").is_file()
    {
        return Err("la session commerciale créée est incomplète".into());
    }
    let receipt_metadata = fs::symlink_metadata(&result.receipt_path)
        .map_err(|error| format!("reçu commercial inaccessible : {error}"))?;
    if receipt_metadata.file_type().is_symlink()
        || !receipt_metadata.is_file()
        || receipt_metadata.len() > MAX_COMMERCIAL_IMPORT_RECEIPT_BYTES
    {
        return Err("le reçu commercial n’est pas un JSON local borné".into());
    }
    let canonical_receipt = result
        .receipt_path
        .canonicalize()
        .map_err(|error| format!("reçu commercial inaccessible : {error}"))?;
    if canonical_receipt.parent() != Some(canonical_session.as_path())
        || canonical_receipt.file_name().and_then(|name| name.to_str())
            != Some("commercial-import-v1.json")
    {
        return Err("le reçu commercial sort de la session créée".into());
    }
    let receipt: CommercialImportReceiptDocument =
        read_json_file(&canonical_receipt, "reçu commercial")?;
    let expected_manifest_hash = sha256_file(manifest, "manifeste du challenge")?;
    if receipt.schema_version != 1
        || receipt.kind != "commercial-challenge-import"
        || receipt.challenge_id != challenge.challenge_id
        || receipt.challenge_sha256 != expected_manifest_hash
        || receipt.corpus_id != challenge.corpus_id
        || receipt.corpus_sha256 != challenge.corpus_sha256
        || receipt.metadata.application != expected_metadata.application
        || receipt.metadata.application_version != expected_metadata.application_version
        || receipt.metadata.model_name != expected_metadata.model_name
        || receipt.metadata.preset != expected_metadata.preset
        || receipt.metadata.execution_mode != expected_metadata.execution_mode
        || receipt.metadata.output_color_space != expected_metadata.output_color_space
    {
        return Err("le reçu commercial ne correspond pas au challenge importé".into());
    }
    let case_contract = challenge
        .cases
        .iter()
        .map(|case| (case.case_id.as_str(), case))
        .collect::<HashMap<_, _>>();
    let mut receipt_ids = HashSet::new();
    for output in &receipt.outputs {
        let Some(case) = case_contract.get(output.case_id.as_str()) else {
            return Err("le reçu commercial contient un cas inconnu".into());
        };
        let output_name = Path::new(&output.output_file);
        if !receipt_ids.insert(output.case_id.as_str())
            || output_name.file_name() != Some(output_name.as_os_str())
            || output.sha256.len() != 64
            || !output.sha256.bytes().all(|value| value.is_ascii_hexdigit())
            || output.width != case.reference_width
            || output.height != case.reference_height
        {
            return Err("le reçu commercial contient une sortie invalide".into());
        }
    }
    if receipt_ids.len() != COMMERCIAL_CHALLENGE_CASE_IDS.len() {
        return Err("le reçu commercial ne couvre pas les huit cas".into());
    }
    let folder_name = canonical_session
        .file_name()
        .and_then(|name| name.to_str())
        .ok_or_else(|| "nom de session commerciale invalide".to_string())?
        .to_string();
    Ok(CommercialChallengeImport {
        session_id: result.session_id,
        session_path: canonical_session.display().to_string(),
        folder_name,
        model_id: result.model_id,
        challenge_id: result.challenge_id,
        application: result.application,
        application_version: result.application_version,
        model_name: result.model_name,
        preset: result.preset,
        execution_mode: result.execution_mode,
        output_color_space: result.output_color_space,
        case_count: result.succeeded,
        receipt_path: canonical_receipt.display().to_string(),
    })
}

fn import_commercial_challenge_from_directory(
    challenge_directory: &Path,
    output_root: &Path,
    metadata: CommercialImportMetadataDocument,
) -> Result<CommercialChallengeImport, String> {
    let metadata = CommercialImportMetadataDocument {
        application: normalized_commercial_import_field(
            &metadata.application,
            "l’application",
            120,
        )?,
        application_version: normalized_commercial_import_field(
            &metadata.application_version,
            "la version de l’application",
            80,
        )?,
        model_name: normalized_commercial_import_field(&metadata.model_name, "le modèle", 160)?,
        preset: normalized_commercial_import_field(&metadata.preset, "le preset", 160)?,
        execution_mode: match metadata.execution_mode.as_str() {
            "local" | "cloud" => metadata.execution_mode,
            _ => return Err("le mode d’exécution doit être local ou cloud".into()),
        },
        output_color_space: normalized_commercial_import_field(
            &metadata.output_color_space,
            "l’espace couleur de sortie",
            120,
        )?,
    };
    let (challenge_root, manifest, challenge) =
        checked_existing_commercial_challenge(challenge_directory)?;
    let output_root = prepare_commercial_import_root(output_root)?;
    let arguments = [
        "import-challenge".to_string(),
        "--challenge".into(),
        challenge_root.display().to_string(),
        "--application".into(),
        metadata.application.clone(),
        "--application-version".into(),
        metadata.application_version.clone(),
        "--model-name".into(),
        metadata.model_name.clone(),
        "--preset".into(),
        metadata.preset.clone(),
        "--execution-mode".into(),
        metadata.execution_mode.clone(),
        "--output-color-space".into(),
        metadata.output_color_space.clone(),
        "--output-root".into(),
        output_root.display().to_string(),
        "--json".into(),
    ];
    let (interpreter, _) = resolve_runtime()?;
    let argument_refs = arguments.iter().map(String::as_str).collect::<Vec<_>>();
    let output = run_python(&interpreter, &argument_refs)?;
    let envelope: MachineEnvelope<MachineCommercialChallengeImport> =
        parse_machine_envelope(&output)?;
    if envelope.status != "succeeded" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        return Err("l’import du challenge commercial a échoué".into());
    }
    checked_commercial_challenge_import(
        envelope
            .result
            .ok_or_else(|| "résultat de l’import commercial absent".to_string())?,
        &output_root,
        &manifest,
        &challenge,
        &metadata,
    )
}

fn valid_catalog_id(value: &str) -> bool {
    !value.is_empty()
        && value.len() <= 96
        && value.bytes().all(|byte| {
            byte.is_ascii_lowercase() || byte.is_ascii_digit() || matches!(byte, b'-' | b'.')
        })
}

fn apply_app_runtime_probe(item: &mut ModelCatalogItem, probe: &UpscaleEngineProbe) {
    item.runtime_available = probe.available;
    item.runtime_detail = probe.detail.clone();
    item.readiness.runtime_available = probe.available;
    item.readiness.runtime_detail = probe.detail.clone();
    item.readiness.runtime_ready =
        probe.available && item.readiness.verified && item.readiness.license_resolved;
    item.readiness
        .conditions
        .retain(|condition| condition != "runtime-ready" && condition != "runtime-unavailable");
    item.readiness.conditions.push(
        if item.readiness.runtime_ready {
            "runtime-ready"
        } else {
            "runtime-unavailable"
        }
        .into(),
    );
}

fn checked_model_catalog(
    mut catalog: ModelCatalogSnapshot,
    controller: &DesktopController,
) -> Result<ModelCatalogSnapshot, String> {
    if catalog.count != catalog.models.len() || catalog.models.len() > MAX_MODEL_CATALOG_ITEMS {
        return Err("le catalogue local annonce un nombre de modèles invalide".into());
    }
    let cache = Path::new(&catalog.cache);
    if !cache.is_absolute() || !cache.is_dir() {
        return Err("le cache du catalogue local n’est pas un dossier absolu accessible".into());
    }
    let mut ids = HashSet::new();
    for item in &catalog.models {
        if !valid_catalog_id(&item.id)
            || !ids.insert(item.id.as_str())
            || item.display_name.trim().is_empty()
            || item.display_name.chars().count() > 160
            || item.readiness.schema_version != 1
            || item.readiness.model_id != item.id
            || item.readiness.assets.len() > 24
            || item.model_contract.domains.len() > 24
            || item.runtime_contract.providers.len() > 16
        {
            return Err(format!("contrat du modèle local invalide : {}", item.id));
        }
        for asset in &item.readiness.assets {
            if !valid_catalog_id(&asset.id)
                || asset.sha256.as_deref().is_some_and(|hash| {
                    hash.len() != 64 || !hash.bytes().all(|byte| byte.is_ascii_hexdigit())
                })
            {
                return Err(format!("asset invalide dans le modèle {}", item.id));
            }
        }
    }

    let runtime_probe = build_runtime_probe(controller);
    for item in &mut catalog.models {
        item.app_supported = APP_SUPPORTED_MODEL_IDS.contains(&item.id.as_str());
        if item.app_supported {
            if let Some(engine) = runtime_probe
                .engines
                .iter()
                .find(|engine| engine.engine_id == item.id)
            {
                apply_app_runtime_probe(item, engine);
            }
        }
    }
    catalog
        .models
        .retain(|item| item.model_contract.family != "protocol-fixture");
    catalog.models.sort_by(|left, right| {
        right
            .app_supported
            .cmp(&left.app_supported)
            .then_with(|| left.display_name.cmp(&right.display_name))
    });
    let storage = catalog
        .models
        .first()
        .map(|item| &item.readiness.storage)
        .ok_or_else(|| "le catalogue local ne contient aucun modèle affichable".to_string())?;
    catalog.cache_size_bytes = storage.cache_size_bytes;
    catalog.free_space_bytes = storage.free_space_bytes;
    catalog.count = catalog.models.len();
    Ok(catalog)
}

fn list_model_catalog_blocking(
    controller: &DesktopController,
) -> Result<ModelCatalogSnapshot, String> {
    let (interpreter, _) = resolve_runtime()?;
    let environment = mflux_interpreter_candidate()
        .map(|selected| mflux_parent_environment(&selected))
        .unwrap_or_default();
    let output =
        run_python_with_environment(&interpreter, &["models", "list", "--json"], &environment)?;
    let envelope: MachineEnvelope<ModelCatalogSnapshot> = parse_machine_envelope(&output)?;
    if envelope.status != "succeeded" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        return Err("le catalogue de modèles local n’a pas répondu".into());
    }
    checked_model_catalog(
        envelope
            .result
            .ok_or_else(|| "catalogue de modèles absent de la réponse locale".to_string())?,
        controller,
    )
}

fn valid_optional_sha256(value: Option<&str>) -> bool {
    value.is_none_or(|hash| {
        hash.len() == 64
            && hash
                .bytes()
                .all(|byte| byte.is_ascii_digit() || matches!(byte, b'a'..=b'f'))
    })
}

fn checked_model_verification(
    result: ModelVerificationSnapshot,
) -> Result<ModelVerificationSnapshot, String> {
    if !valid_catalog_id(&result.model_id) || result.statuses.len() > 24 {
        return Err("résultat de vérification local invalide".into());
    }
    for status in &result.statuses {
        if status.model_id != result.model_id
            || status
                .asset_id
                .as_deref()
                .is_some_and(|asset_id| !valid_catalog_id(asset_id))
            || !matches!(
                status.state.as_str(),
                "unmanaged" | "missing" | "valid" | "corrupt"
            )
            || !valid_optional_sha256(status.expected_sha256.as_deref())
            || !valid_optional_sha256(status.actual_sha256.as_deref())
            || status
                .reason
                .as_deref()
                .is_some_and(|reason| reason.chars().count() > 512)
        {
            return Err(format!(
                "statut d’asset invalide pour le modèle {}",
                result.model_id
            ));
        }
    }
    let computed_valid =
        !result.statuses.is_empty() && result.statuses.iter().all(|status| status.state == "valid");
    if computed_valid != result.valid {
        return Err("résultat de vérification contradictoire".into());
    }
    Ok(result)
}

fn verify_model_assets_blocking(model_id: &str) -> Result<ModelVerificationSnapshot, String> {
    if !valid_catalog_id(model_id) {
        return Err("identifiant de modèle invalide".into());
    }
    let (interpreter, _) = resolve_runtime()?;
    let mut command = Command::new(&interpreter.program);
    command
        .args([
            "-m",
            "raster_upscale",
            "models",
            "verify",
            model_id,
            "--json",
        ])
        .current_dir(interpreter_working_directory(&interpreter))
        .env("PYTHONUTF8", "1");
    let output =
        run_command_with_timeout(&mut command, MODEL_VERIFICATION_TIMEOUT, &interpreter.label)?;
    let envelope: MachineEnvelope<ModelVerificationSnapshot> = parse_machine_envelope(&output)?;
    if envelope.status == "failed" || output.status.code() == Some(2) {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        return Err("la vérification locale du modèle a échoué".into());
    }
    let result = checked_model_verification(
        envelope
            .result
            .ok_or_else(|| "résultat de vérification local absent".to_string())?,
    )?;
    let expected_outcome = if result.valid {
        envelope.status == "succeeded" && output.status.success()
    } else {
        envelope.status == "partial" && output.status.code() == Some(1)
    };
    if !expected_outcome {
        return Err("statut de vérification local incohérent".into());
    }
    Ok(result)
}

fn checked_model_installation(
    result: ModelAssetInstallationSnapshot,
    expected_model_id: &str,
    expected_asset_id: &str,
) -> Result<ModelAssetInstallationSnapshot, String> {
    let status = &result.status;
    if result.model_id != expected_model_id
        || result.asset_id != expected_asset_id
        || status.model_id != expected_model_id
        || status.asset_id.as_deref() != Some(expected_asset_id)
        || status.state != "valid"
        || !valid_optional_sha256(status.expected_sha256.as_deref())
        || !valid_optional_sha256(status.actual_sha256.as_deref())
        || status.expected_sha256.is_none()
        || status.expected_sha256 != status.actual_sha256
        || status
            .expected_size_bytes
            .zip(status.actual_size_bytes)
            .is_some_and(|(expected, actual)| expected != actual)
        || status.reason.is_some()
    {
        return Err("résultat d’installation locale contradictoire".into());
    }
    Ok(result)
}

fn model_asset_download_arguments(
    model_id: &str,
    asset_id: &str,
    accepted_license: &str,
    replace_existing: bool,
) -> Result<Vec<String>, String> {
    if model_id != MFLUX_ENGINE_ID || !matches!(asset_id, "seedvr2-transformer" | "seedvr2-vae") {
        return Err("cet asset n’est pas téléchargeable par l’app macOS".into());
    }
    if accepted_license != "Apache-2.0" {
        return Err("l’acceptation exacte de la licence Apache-2.0 est requise".into());
    }
    let mut arguments = vec![
        "models".into(),
        "fetch-asset".into(),
        model_id.into(),
        asset_id.into(),
        "--accept-license".into(),
        accepted_license.into(),
    ];
    if replace_existing {
        arguments.push("--force".into());
    }
    arguments.extend(["--json".into(), "--progress".into(), "jsonl".into()]);
    Ok(arguments)
}

fn download_model_asset_blocking(
    model_id: &str,
    asset_id: &str,
    accepted_license: &str,
    replace_existing: bool,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: UpscaleTasks,
    controller: DesktopController,
    _task_guard: UpscaleTaskGuard,
) -> Result<ModelAssetInstallationSnapshot, String> {
    let arguments =
        model_asset_download_arguments(model_id, asset_id, accepted_license, replace_existing)?;
    let (interpreter, _) = resolve_runtime()?;
    let output = run_python_streaming(
        &controller,
        &interpreter,
        "models.fetch-asset",
        &arguments,
        &[],
        &operation_id,
        on_event,
        &tasks,
    )?;
    let envelope: MachineEnvelope<ModelAssetInstallationSnapshot> =
        parse_machine_envelope(&output)?;
    if envelope.status != "succeeded" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        let stderr = bounded_text(&output.stderr);
        return Err(if stderr.is_empty() {
            "le téléchargement local de l’asset a échoué sans détail".into()
        } else {
            stderr
        });
    }
    checked_model_installation(
        envelope
            .result
            .ok_or_else(|| "résultat du téléchargement local absent".to_string())?,
        model_id,
        asset_id,
    )
}

fn install_local_model_asset_blocking(
    model_id: &str,
    asset_id: &str,
    accepted_license: &str,
    source_path: &str,
    replace_existing: bool,
) -> Result<ModelAssetInstallationSnapshot, String> {
    if !valid_catalog_id(model_id) || !valid_catalog_id(asset_id) {
        return Err("identifiant de modèle ou d’asset invalide".into());
    }
    if accepted_license.is_empty()
        || accepted_license.chars().count() > 160
        || accepted_license.chars().any(char::is_control)
    {
        return Err("identifiant de licence invalide".into());
    }
    let source = Path::new(source_path)
        .canonicalize()
        .map_err(|error| format!("asset local inaccessible : {error}"))?;
    let metadata = fs::metadata(&source)
        .map_err(|error| format!("métadonnées de l’asset local inaccessibles : {error}"))?;
    if !metadata.is_file() || metadata.len() > MAX_MODEL_INSTALL_SOURCE_BYTES {
        return Err("l’asset sélectionné n’est pas un fichier local de taille acceptable".into());
    }
    let source_arg = source
        .to_str()
        .ok_or_else(|| "le chemin de l’asset local n’est pas représentable en UTF-8".to_string())?;
    let (interpreter, _) = resolve_runtime()?;
    let mut command = Command::new(&interpreter.program);
    command.args(["-m", "raster_upscale", "models"]);
    if asset_id == "checkpoint" {
        command.arg("install").arg(model_id);
    } else {
        command.arg("install-asset").arg(model_id).arg(asset_id);
    }
    command
        .args([
            "--file",
            source_arg,
            "--accept-license",
            accepted_license,
            "--json",
        ])
        .current_dir(interpreter_working_directory(&interpreter))
        .env("PYTHONUTF8", "1");
    if replace_existing {
        command.arg("--force");
    }
    let output =
        run_command_with_timeout(&mut command, MODEL_VERIFICATION_TIMEOUT, &interpreter.label)?;
    let envelope: MachineEnvelope<ModelAssetInstallationSnapshot> =
        parse_machine_envelope(&output)?;
    if envelope.status != "succeeded" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        return Err("l’installation locale de l’asset a échoué".into());
    }
    checked_model_installation(
        envelope
            .result
            .ok_or_else(|| "résultat d’installation local absent".to_string())?,
        model_id,
        asset_id,
    )
}

fn checked_model_removal(
    result: ModelRemovalSnapshot,
    expected_model_id: &str,
) -> Result<ModelRemovalSnapshot, String> {
    if result.model_id != expected_model_id {
        return Err("résultat de suppression locale contradictoire".into());
    }
    Ok(result)
}

fn remove_local_model_blocking(model_id: &str) -> Result<ModelRemovalSnapshot, String> {
    if !valid_catalog_id(model_id) {
        return Err("identifiant de modèle invalide".into());
    }
    let (interpreter, _) = resolve_runtime()?;
    let mut command = Command::new(&interpreter.program);
    command
        .args([
            "-m",
            "raster_upscale",
            "models",
            "remove",
            model_id,
            "--yes",
            "--json",
        ])
        .current_dir(interpreter_working_directory(&interpreter))
        .env("PYTHONUTF8", "1");
    let output = run_command_with_timeout(&mut command, MODEL_REMOVAL_TIMEOUT, &interpreter.label)?;
    let envelope: MachineEnvelope<ModelRemovalSnapshot> = parse_machine_envelope(&output)?;
    if envelope.status != "succeeded" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        return Err("la suppression locale du modèle a échoué".into());
    }
    checked_model_removal(
        envelope
            .result
            .ok_or_else(|| "résultat de suppression locale absent".to_string())?,
        model_id,
    )
}

fn read_json_file<T: for<'de> Deserialize<'de>>(path: &Path, label: &str) -> Result<T, String> {
    let payload =
        fs::read_to_string(path).map_err(|error| format!("{label} inaccessible : {error}"))?;
    serde_json::from_str(&payload).map_err(|error| format!("{label} invalide : {error}"))
}

fn sha256_file(path: &Path, label: &str) -> Result<String, String> {
    let mut file =
        fs::File::open(path).map_err(|error| format!("{label} inaccessible : {error}"))?;
    let mut digest = Sha256::new();
    let mut buffer = [0_u8; 64 * 1024];
    loop {
        let read = file
            .read(&mut buffer)
            .map_err(|error| format!("lecture de {label} impossible : {error}"))?;
        if read == 0 {
            break;
        }
        digest.update(&buffer[..read]);
    }
    Ok(hex::encode(digest.finalize()))
}

fn scalar_quality_metrics(metrics: &BTreeMap<String, serde_json::Value>) -> BTreeMap<String, f64> {
    metrics
        .iter()
        .filter_map(|(key, value)| {
            value
                .as_f64()
                .filter(|number| number.is_finite())
                .map(|number| (key.clone(), number))
        })
        .collect()
}

fn duration_ms_from_run(run: &RunEvidence) -> u128 {
    if !run.timings.total_seconds.is_finite() || run.timings.total_seconds <= 0.0 {
        return 0;
    }
    (run.timings.total_seconds * 1_000.0).round() as u128
}

fn require_path_below(path: &Path, root: &Path, label: &str) -> Result<(), String> {
    if path.starts_with(root) {
        Ok(())
    } else {
        Err(format!("{label} sort du dossier autorisé"))
    }
}

fn validate_evidence_root(output_root: &Path) -> Result<PathBuf, String> {
    let evidence_root = output_root.join(".raster-upscale-evidence");
    if let Ok(metadata) = fs::symlink_metadata(&evidence_root) {
        if metadata.file_type().is_symlink() {
            return Err("le dossier de preuve ne peut pas être un lien symbolique".into());
        }
        if !metadata.is_dir() {
            return Err(".raster-upscale-evidence existe mais n’est pas un dossier".into());
        }
    }
    Ok(evidence_root)
}

fn batch_engine_environment(
    core: &Interpreter,
    engine_id: &str,
    domain: &str,
    treatment_profile: &str,
) -> Result<
    (
        &'static str,
        &'static str,
        Vec<String>,
        Vec<(OsString, OsString)>,
    ),
    String,
> {
    let (expected_engine, intent, parameters) =
        recipe_execution_contract(treatment_profile, domain)?;
    if engine_id != expected_engine {
        return Err("le moteur et le profil de traitement ne concordent pas".into());
    }
    let parameters = parameters.into_iter().map(str::to_string).collect();
    match engine_id {
        LANCZOS_ENGINE_ID => Ok((
            intent,
            "cpu",
            parameters,
            Vec::<(OsString, OsString)>::new(),
        )),
        MFLUX_ENGINE_ID => {
            let runtime = probe_mflux_runtime(core)?;
            let mut environment = mflux_parent_environment(&runtime.interpreter);
            environment.push((
                OsString::from("RASTER_UPSCALE_MFLUX_MODEL_PATH"),
                runtime.model_root.as_os_str().to_owned(),
            ));
            Ok((intent, "mlx", parameters, environment))
        }
        _ => Err("le moteur doit être Lanczos fidèle ou SeedVR2/MLX expérimental".into()),
    }
}

fn parameter_argument(key: &str, value: &serde_json::Value) -> Result<String, String> {
    let rendered = match value {
        serde_json::Value::String(value) => value.clone(),
        serde_json::Value::Bool(value) => value.to_string(),
        serde_json::Value::Number(value) => value.to_string(),
        serde_json::Value::Null => "null".into(),
        _ => {
            return Err(format!(
                "paramètre batch complexe non pris en charge : {key}"
            ));
        }
    };
    Ok(format!("{key}={rendered}"))
}

fn canonical_batch_directory(path: &str) -> Result<(PathBuf, BatchRecord, JobRecord), String> {
    let batch_directory = Path::new(path)
        .canonicalize()
        .map_err(|error| format!("file d’attente locale inaccessible : {error}"))?;
    if !batch_directory.is_dir() {
        return Err("la file d’attente locale doit être un dossier".into());
    }
    let parent = batch_directory
        .parent()
        .ok_or_else(|| "racine de la file d’attente locale absente".to_string())?;
    if parent.file_name().and_then(|value| value.to_str()) != Some(".raster-upscale-evidence") {
        return Err("la file doit appartenir à un dossier .raster-upscale-evidence".into());
    }
    let batch: BatchRecord = read_json_file(&batch_directory.join("batch.json"), "preuve batch")?;
    let recorded_root = Path::new(&batch.output_root)
        .canonicalize()
        .map_err(|error| format!("racine de preuve inaccessible : {error}"))?;
    if recorded_root != parent {
        return Err("la file et sa racine de preuve ne concordent pas".into());
    }
    let job: JobRecord = read_json_file(&batch_directory.join("job.json"), "journal de file")?;
    Ok((batch_directory, batch, job))
}

fn validate_item_parameter_overlay(flag: &str, input_count: usize) -> Result<(), String> {
    let Some((item_id, rest)) = flag.split_once(':') else {
        return Err("overlay d’item invalide ; attendu item-000001:sharpening=0.65".into());
    };
    let Some(digits) = item_id.strip_prefix("item-") else {
        return Err("identifiant d’item invalide".into());
    };
    if digits.len() != 6 || !digits.chars().all(|c| c.is_ascii_digit()) {
        return Err("identifiant d’item invalide".into());
    }
    let index: usize = digits
        .parse()
        .map_err(|_| "identifiant d’item invalide".to_string())?;
    if index == 0 || index > input_count {
        return Err(format!("overlay d’item hors de la file : {item_id}"));
    }
    let Some(value) = rest.strip_prefix("sharpening=") else {
        return Err("seul sharpening est autorisé comme overlay d’item dans l’app".into());
    };
    if !matches!(value, "0" | "0.0" | "0.65") {
        return Err("sharpening d’item doit être 0, 0.0 ou 0.65".into());
    }
    Ok(())
}

fn validate_item_geometry_overlay(
    flag: &str,
    input_count: usize,
    batch_scale: u8,
) -> Result<(), String> {
    let Some((item_id, rest)) = flag.split_once(':') else {
        return Err("overlay d’échelle invalide ; attendu item-000001:scale=4".into());
    };
    let Some(digits) = item_id.strip_prefix("item-") else {
        return Err("identifiant d’item invalide".into());
    };
    if digits.len() != 6 || !digits.chars().all(|c| c.is_ascii_digit()) {
        return Err("identifiant d’item invalide".into());
    }
    let index: usize = digits
        .parse()
        .map_err(|_| "identifiant d’item invalide".to_string())?;
    if index == 0 || index > input_count {
        return Err(format!("overlay d’échelle hors de la file : {item_id}"));
    }
    let Some(value) = rest.strip_prefix("scale=") else {
        return Err(
            "seul scale=2 ou scale=4 est autorisé comme overlay d’échelle dans l’app".into(),
        );
    };
    if !matches!(value, "2" | "4") {
        return Err("l’échelle d’item doit être 2 ou 4".into());
    }
    if value.parse::<u8>().ok() == Some(batch_scale) {
        return Err("l’échelle d’item doit différer du facteur du lot".into());
    }
    Ok(())
}

fn validate_item_format_overlay(
    flag: &str,
    input_count: usize,
    batch_format: &str,
) -> Result<(), String> {
    let Some((item_id, rest)) = flag.split_once(':') else {
        return Err("overlay de format invalide ; attendu item-000001:format=jpeg".into());
    };
    let Some(digits) = item_id.strip_prefix("item-") else {
        return Err("identifiant d’item invalide".into());
    };
    if digits.len() != 6 || !digits.chars().all(|c| c.is_ascii_digit()) {
        return Err("identifiant d’item invalide".into());
    }
    let index: usize = digits
        .parse()
        .map_err(|_| "identifiant d’item invalide".to_string())?;
    if index == 0 || index > input_count {
        return Err(format!("overlay de format hors de la file : {item_id}"));
    }
    let Some(value) = rest.strip_prefix("format=") else {
        return Err("seul format=png|jpeg|webp|tiff est autorisé comme overlay de format".into());
    };
    if !SUPPORTED_OUTPUT_FORMATS.contains(&value) {
        return Err("le format d’item doit être PNG, JPEG, WebP ou TIFF".into());
    }
    if value == batch_format {
        return Err("le format d’item doit différer du format du lot".into());
    }
    Ok(())
}

fn validate_item_model_overlay(
    flag: &str,
    input_count: usize,
    batch_model: &str,
) -> Result<(), String> {
    let Some((item_id, rest)) = flag.split_once(':') else {
        return Err("overlay de moteur invalide ; attendu item-000001:model=lanczos".into());
    };
    let Some(digits) = item_id.strip_prefix("item-") else {
        return Err("identifiant d’item invalide".into());
    };
    if digits.len() != 6 || !digits.chars().all(|c| c.is_ascii_digit()) {
        return Err("identifiant d’item invalide".into());
    }
    let index: usize = digits
        .parse()
        .map_err(|_| "identifiant d’item invalide".to_string())?;
    if index == 0 || index > input_count {
        return Err(format!("overlay de moteur hors de la file : {item_id}"));
    }
    let Some(value) = rest.strip_prefix("model=") else {
        return Err(
            "seul model=lanczos ou mflux-seedvr2-3b est autorisé comme overlay de moteur".into(),
        );
    };
    if !APP_SUPPORTED_MODEL_IDS.contains(&value) {
        return Err("le moteur d’item n’est pas autorisé dans l’app".into());
    }
    if value == batch_model {
        return Err("le moteur d’item doit différer du moteur du lot".into());
    }
    Ok(())
}

fn desktop_batch_needs_item_contract(
    current_argument_count: usize,
    overlay_argument_count: usize,
) -> bool {
    current_argument_count
        .saturating_add(overlay_argument_count)
        .saturating_add(DESKTOP_BATCH_TRAILING_FLAG_COUNT)
        > MAX_DESKTOP_BATCH_ARGUMENTS
}

fn write_desktop_item_contract(
    evidence_root: &Path,
    request: &UpscaleBatchRequest,
) -> Result<PathBuf, String> {
    fs::create_dir_all(evidence_root)
        .map_err(|error| format!("dossier de preuve inaccessible : {error}"))?;
    let nonce = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|value| value.as_nanos())
        .unwrap_or(0);
    let path = evidence_root.join(format!(".item-contract-{nonce}.json"));
    let payload = serde_json::json!({
        "schema_version": 1,
        "item_order": request.item_order,
        "item_param": request.item_parameter_overlays,
        "item_geometry": request.item_geometry_overlays,
        "item_format": request.item_format_overlays,
        "item_model": request.item_model_overlays,
    });
    let encoded = serde_json::to_vec(&payload)
        .map_err(|error| format!("contrat d’item invalide : {error}"))?;
    if encoded.len() > 256 * 1024 {
        return Err("contrat d’item trop volumineux".into());
    }
    fs::write(&path, encoded).map_err(|error| format!("contrat d’item illisible : {error}"))?;
    Ok(path)
}

fn build_new_batch_execution(request: &UpscaleBatchRequest) -> Result<BatchExecution, String> {
    if request.resume_batch.is_some() {
        return Err("une nouvelle file ne peut pas contenir de dossier de reprise".into());
    }
    if request.input_paths.is_empty() || request.input_paths.len() > MAX_BATCH_IMAGES {
        return Err(format!(
            "la file d’attente doit contenir entre 1 et {MAX_BATCH_IMAGES} images"
        ));
    }
    if !request.rerun_item_ids.is_empty() {
        return Err("la reprise ciblée exige une file existante".into());
    }
    let output_root = canonical_output_root(
        request
            .output_root
            .as_deref()
            .ok_or_else(|| "dossier de destination manquant".to_string())?,
    )?;
    let evidence_root = validate_evidence_root(&output_root)?;
    let scale = request
        .scale
        .filter(|value| matches!(value, 2 | 4))
        .ok_or_else(|| "le facteur d’agrandissement doit être 2× ou 4×".to_string())?;
    let output_format = validated_output_format(
        request
            .output_format
            .as_deref()
            .ok_or_else(|| "format de sortie manquant".to_string())?,
    )?;
    let engine_id = request
        .engine_id
        .as_deref()
        .ok_or_else(|| "moteur local manquant".to_string())?;
    let domain = validated_recipe_domain(
        engine_id,
        request
            .domain
            .as_deref()
            .ok_or_else(|| "domaine du profil manquant".to_string())?,
    )?;
    let treatment_profile = request
        .treatment_profile
        .as_deref()
        .ok_or_else(|| "profil de traitement manquant".to_string())?;
    let (interpreter, _) = resolve_runtime()?;
    let (intent, device, parameters, environment) =
        batch_engine_environment(&interpreter, engine_id, &domain, treatment_profile)?;

    let mut inputs = Vec::with_capacity(request.input_paths.len());
    for path in &request.input_paths {
        let (canonical, _, _) = canonical_image(path)?;
        if inputs.contains(&canonical) {
            return Err(format!(
                "image ajoutée plusieurs fois : {}",
                canonical.display()
            ));
        }
        inputs.push(canonical);
    }
    let mut arguments = vec!["batch".into(), "run".into()];
    for input in &inputs {
        arguments.push(
            input
                .to_str()
                .ok_or_else(|| "chemin source non UTF-8".to_string())?
                .into(),
        );
    }
    arguments.extend([
        "--model".into(),
        engine_id.into(),
        "--intent".into(),
        intent.into(),
        "--domain".into(),
        domain,
        "--output-root".into(),
        evidence_root
            .to_str()
            .ok_or_else(|| "chemin de preuve non UTF-8".to_string())?
            .into(),
        "--output-dir".into(),
        output_root
            .to_str()
            .ok_or_else(|| "chemin de destination non UTF-8".to_string())?
            .into(),
        "--scale".into(),
        scale.to_string(),
        "--device".into(),
        device.into(),
        "--dtype".into(),
        if engine_id == MFLUX_ENGINE_ID {
            "fp16"
        } else {
            "uint8"
        }
        .into(),
    ]);
    for parameter in parameters {
        arguments.push("--param".into());
        arguments.push(parameter);
    }
    let mut seen_item_overlays = std::collections::BTreeSet::new();
    for overlay in &request.item_parameter_overlays {
        validate_item_parameter_overlay(overlay, inputs.len())?;
        let item_id = overlay
            .split_once(':')
            .map(|(id, _)| id)
            .ok_or_else(|| "overlay d’item invalide".to_string())?;
        if !seen_item_overlays.insert(item_id) {
            return Err(format!("overlay d’item répété : {item_id}"));
        }
    }
    let mut seen_item_geometries = std::collections::BTreeSet::new();
    for overlay in &request.item_geometry_overlays {
        validate_item_geometry_overlay(overlay, inputs.len(), scale)?;
        let item_id = overlay
            .split_once(':')
            .map(|(id, _)| id)
            .ok_or_else(|| "overlay d’échelle invalide".to_string())?;
        if !seen_item_geometries.insert(item_id) {
            return Err(format!("overlay d’échelle répété : {item_id}"));
        }
    }
    let mut seen_item_formats = std::collections::BTreeSet::new();
    for overlay in &request.item_format_overlays {
        validate_item_format_overlay(overlay, inputs.len(), &output_format)?;
        let item_id = overlay
            .split_once(':')
            .map(|(id, _)| id)
            .ok_or_else(|| "overlay de format invalide".to_string())?;
        if !seen_item_formats.insert(item_id) {
            return Err(format!("overlay de format répété : {item_id}"));
        }
    }
    let mut seen_item_models = std::collections::BTreeSet::new();
    for overlay in &request.item_model_overlays {
        validate_item_model_overlay(overlay, inputs.len(), engine_id)?;
        let item_id = overlay
            .split_once(':')
            .map(|(id, _)| id)
            .ok_or_else(|| "overlay de moteur invalide".to_string())?;
        if !seen_item_models.insert(item_id) {
            return Err(format!("overlay de moteur répété : {item_id}"));
        }
    }
    if !request.item_order.is_empty() {
        let expected: std::collections::BTreeSet<String> = (1..=inputs.len())
            .map(|index| format!("item-{index:06}"))
            .collect();
        let mut seen = std::collections::BTreeSet::new();
        for item_id in &request.item_order {
            if !expected.contains(item_id) || !seen.insert(item_id.clone()) {
                return Err("ordre d’exécution invalide".into());
            }
        }
        if seen != expected {
            return Err("ordre d’exécution incomplet".into());
        }
    }
    let overlay_argument_count = 2
        * (request.item_parameter_overlays.len()
            + request.item_geometry_overlays.len()
            + request.item_format_overlays.len()
            + request.item_model_overlays.len())
        + usize::from(!request.item_order.is_empty()) * 2;
    let use_item_contract =
        desktop_batch_needs_item_contract(arguments.len(), overlay_argument_count);
    if use_item_contract {
        let contract_path = write_desktop_item_contract(&evidence_root, request)?;
        arguments.push("--item-contract".into());
        arguments.push(
            contract_path
                .to_str()
                .ok_or_else(|| "chemin de contrat d’item non UTF-8".to_string())?
                .into(),
        );
    } else {
        for overlay in &request.item_parameter_overlays {
            arguments.push("--item-param".into());
            arguments.push(overlay.clone());
        }
        for overlay in &request.item_geometry_overlays {
            arguments.push("--item-geometry".into());
            arguments.push(overlay.clone());
        }
        for overlay in &request.item_format_overlays {
            arguments.push("--item-format".into());
            arguments.push(overlay.clone());
        }
        for overlay in &request.item_model_overlays {
            arguments.push("--item-model".into());
            arguments.push(overlay.clone());
        }
        if !request.item_order.is_empty() {
            arguments.push("--item-order".into());
            arguments.push(request.item_order.join(","));
        }
    }
    arguments.extend([
        format!("--name-suffix=-upscaled-{scale}x"),
        "--output-format".into(),
        output_format,
        "--on-conflict".into(),
        "rename".into(),
        "--json".into(),
        "--progress".into(),
        "jsonl".into(),
    ]);
    Ok(BatchExecution {
        interpreter,
        arguments,
        environment,
        expected_batch_directory: None,
    })
}

fn build_resume_batch_execution(request: &UpscaleBatchRequest) -> Result<BatchExecution, String> {
    if !request.input_paths.is_empty()
        || request.output_root.is_some()
        || request.scale.is_some()
        || request.output_format.is_some()
        || request.engine_id.is_some()
        || request.domain.is_some()
        || request.treatment_profile.is_some()
        || !request.item_parameter_overlays.is_empty()
        || !request.item_geometry_overlays.is_empty()
        || !request.item_format_overlays.is_empty()
        || !request.item_model_overlays.is_empty()
        || !request.item_order.is_empty()
    {
        return Err("la reprise utilise exclusivement les réglages figés de la file".into());
    }
    let resume_path = request
        .resume_batch
        .as_deref()
        .ok_or_else(|| "dossier de reprise manquant".to_string())?;
    let (batch_directory, batch, _) = canonical_batch_directory(resume_path)?;
    if batch.items.is_empty() || batch.items.len() > MAX_BATCH_IMAGES {
        return Err("taille de file d’attente locale non prise en charge".into());
    }
    let scale = batch
        .scale
        .filter(|value| *value == 2.0 || *value == 4.0)
        .ok_or_else(|| "seules les files 2× ou 4× sont reprises dans l’app".to_string())?;
    let seed = batch
        .seed
        .ok_or_else(|| "la file ne contient pas de graine reproductible".to_string())?;
    let recipe = batch
        .model_session
        .recipe
        .as_ref()
        .ok_or_else(|| "recette figée absente de la file".to_string())?;
    let treatment_profile =
        treatment_profile_from_recipe(&batch.model_id, &recipe.intent, &batch.parameters)?;
    let output_directory = Path::new(&batch.output_directory)
        .canonicalize()
        .map_err(|error| format!("destination de file inaccessible : {error}"))?;
    let evidence_root = Path::new(&batch.output_root)
        .canonicalize()
        .map_err(|error| format!("racine de preuve inaccessible : {error}"))?;
    require_path_below(&batch_directory, &evidence_root, "la file")?;

    let (interpreter, _) = resolve_runtime()?;
    let (_, _, _, environment) = batch_engine_environment(
        &interpreter,
        &batch.model_id,
        &recipe.domain,
        treatment_profile,
    )?;
    let mut arguments = vec!["batch".into(), "run".into()];
    for item in &batch.items {
        let (source, _, _) = canonical_image(&item.input.source_path)?;
        arguments.push(
            source
                .to_str()
                .ok_or_else(|| "chemin source non UTF-8".to_string())?
                .into(),
        );
    }
    arguments.extend([
        "--model".into(),
        batch.model_id.clone(),
        "--intent".into(),
        recipe.intent.clone(),
        "--domain".into(),
        recipe.domain.clone(),
        "--output-root".into(),
        evidence_root.display().to_string(),
        "--output-dir".into(),
        output_directory.display().to_string(),
        "--scale".into(),
        scale.to_string(),
        "--device".into(),
        batch.device.clone(),
        "--dtype".into(),
        batch.dtype.clone(),
        "--seed".into(),
        seed.to_string(),
    ]);
    for (key, value) in &batch.parameters {
        arguments.push("--param".into());
        arguments.push(parameter_argument(key, value)?);
    }
    arguments.push(if batch.preserve_tree {
        "--preserve-tree".into()
    } else {
        "--flatten".into()
    });
    arguments.extend([
        format!("--name-suffix={}", batch.name_suffix),
        "--output-format".into(),
        batch.delivery_spec.format.clone(),
    ]);
    if let Some(quality) = batch.delivery_spec.quality {
        arguments.extend(["--quality".into(), quality.to_string()]);
    }
    if let Some(template) = &batch.name_template {
        arguments.extend(["--name-template".into(), template.clone()]);
        let hash = batch
            .plan_hash
            .as_ref()
            .ok_or("empreinte du batch absente")?;
        arguments.extend(["--expected-plan-hash".into(), hash.clone()]);
    }
    arguments.extend([
        "--bit-depth".into(),
        batch.delivery_spec.bit_depth.unwrap_or(8).to_string(),
        "--on-conflict".into(),
        batch.conflict_policy.clone(),
        "--resume".into(),
        batch_directory.display().to_string(),
    ]);
    for item_id in &request.rerun_item_ids {
        arguments.extend(["--rerun-item".into(), item_id.clone()]);
    }
    arguments.extend(["--json".into(), "--progress".into(), "jsonl".into()]);
    Ok(BatchExecution {
        interpreter,
        arguments,
        environment,
        expected_batch_directory: Some(batch_directory),
    })
}

#[tauri::command]
pub fn prepare_image(path: String, app: tauri::AppHandle) -> Result<PreparedImage, String> {
    let (canonical, extension, metadata) = canonical_image(&path)?;
    app.asset_protocol_scope()
        .allow_file(&canonical)
        .map_err(|error| format!("aperçu local non autorisé : {error}"))?;
    let file_name = canonical
        .file_name()
        .and_then(|value| value.to_str())
        .ok_or_else(|| "nom de fichier non UTF-8".to_string())?
        .to_string();
    Ok(describe_prepared_image(
        canonical,
        file_name,
        extension,
        metadata.len(),
    ))
}

fn describe_prepared_image(
    canonical: PathBuf,
    file_name: String,
    extension: String,
    size_bytes: u64,
) -> PreparedImage {
    let precision = crate::image_header::inspect_source_precision(&canonical, &extension).ok();
    PreparedImage {
        path: canonical.display().to_string(),
        file_name,
        extension,
        size_bytes,
        width: precision.as_ref().and_then(|value| value.width),
        height: precision.as_ref().and_then(|value| value.height),
        bit_depth: precision.as_ref().map(|value| value.bit_depth),
        mode: precision.as_ref().map(|value| value.mode.to_string()),
        native16_admissible: precision
            .as_ref()
            .is_some_and(|value| value.native16_admissible),
        native16_unavailable_reason: precision
            .as_ref()
            .and_then(|value| value.native16_unavailable_reason.map(str::to_string)),
    }
}

fn valid_inventory_relative_source(value: &str) -> bool {
    let path = Path::new(value);
    !value.is_empty()
        && value.len() <= 1024
        && !path.is_absolute()
        && path
            .components()
            .all(|component| matches!(component, std::path::Component::Normal(_)))
}

fn checked_batch_folder_inventory(
    result: BatchInventoryMachineResult,
) -> Result<BatchFolderInventory, String> {
    if result.items.len() > MAX_BATCH_IMAGES || result.rejections.len() > 256 {
        return Err("inventaire de dossier trop volumineux".into());
    }
    let mut items = Vec::with_capacity(result.items.len());
    for item in result.items {
        if item.path.is_empty() || !valid_inventory_relative_source(&item.relative_source) {
            return Err("inventaire de dossier invalide".into());
        }
        items.push(BatchFolderInventoryItem {
            path: item.path,
            relative_source: item.relative_source,
        });
    }
    Ok(BatchFolderInventory {
        items,
        rejections: result
            .rejections
            .into_iter()
            .map(|rejection| BatchFolderInventoryRejection {
                path: rejection.path,
                code: rejection.code,
                message: rejection.message,
            })
            .collect(),
        truncated: result.truncated,
        recursive: result.recursive,
        limit: result.limit,
        visited: result.visited,
    })
}

fn inventory_batch_folder_blocking(
    path: &str,
    recursive: bool,
) -> Result<BatchFolderInventory, String> {
    if path.is_empty() {
        return Err("choisis un dossier local".into());
    }
    let (interpreter, _) = resolve_runtime()?;
    let recursive_flag = if recursive {
        "--recursive"
    } else {
        "--no-recursive"
    };
    let output = run_python(
        &interpreter,
        &[
            "batch",
            "inventory",
            path,
            recursive_flag,
            "--preserve-tree",
            "--json",
        ],
    )?;
    let envelope: MachineEnvelope<BatchInventoryMachineResult> = parse_machine_envelope(&output)?;
    if envelope.status == "failed" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        return Err("l’inventaire du dossier n’a pas répondu".into());
    }
    if envelope.status != "succeeded" && envelope.status != "partial" {
        return Err("l’inventaire du dossier a renvoyé un statut inattendu".into());
    }
    checked_batch_folder_inventory(
        envelope
            .result
            .ok_or_else(|| "inventaire absent de la réponse locale".to_string())?,
    )
}

#[tauri::command]
pub async fn inventory_batch_folder(
    path: String,
    recursive: bool,
) -> Result<BatchFolderInventory, String> {
    tauri::async_runtime::spawn_blocking(move || inventory_batch_folder_blocking(&path, recursive))
        .await
        .map_err(|error| format!("inventaire local interrompu : {error}"))?
}

fn assign_batch_item_ids_blocking(paths: Vec<String>) -> Result<Vec<BatchItemIdentity>, String> {
    if paths.is_empty() {
        return Ok(Vec::new());
    }
    if paths.len() > MAX_BATCH_IMAGES {
        return Err(format!(
            "identités d’item limitées à {MAX_BATCH_IMAGES} chemins"
        ));
    }
    let (interpreter, _) = resolve_runtime()?;
    let mut arguments = vec!["batch".to_string(), "item-ids".into()];
    arguments.extend(paths);
    arguments.push("--json".into());
    let refs: Vec<&str> = arguments.iter().map(String::as_str).collect();
    let output = run_python(&interpreter, &refs)?;
    let envelope: MachineEnvelope<BatchItemIdsMachineResult> = parse_machine_envelope(&output)?;
    if envelope.status == "failed" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        return Err("l’attribution des identifiants d’item n’a pas répondu".into());
    }
    if envelope.status != "succeeded" {
        return Err("l’attribution des identifiants d’item a renvoyé un statut inattendu".into());
    }
    let result = envelope
        .result
        .ok_or_else(|| "identités d’item absentes de la réponse locale".to_string())?;
    if result.items.len() > MAX_BATCH_IMAGES {
        return Err("identités d’item trop nombreuses".into());
    }
    Ok(result
        .items
        .into_iter()
        .map(|item| BatchItemIdentity {
            path: item.path,
            item_id: item.item_id,
        })
        .collect())
}

#[tauri::command]
pub async fn assign_batch_item_ids(paths: Vec<String>) -> Result<Vec<BatchItemIdentity>, String> {
    tauri::async_runtime::spawn_blocking(move || assign_batch_item_ids_blocking(paths))
        .await
        .map_err(|error| format!("attribution des identifiants interrompue : {error}"))?
}

fn build_runtime_probe_with_action(controller: &DesktopController, repair: bool) -> RuntimeProbe {
    let resolved = (|| {
        let (interpreter, version) = resolve_runtime()?;
        let working_directory = interpreter_working_directory(&interpreter);
        let controller_probe = if repair {
            controller.repair(&interpreter.program, &working_directory)?
        } else {
            controller.probe(&interpreter.program, &working_directory)?
        };
        if controller_probe.core_version() != Some(version.as_str()) {
            return Err("le contrôleur local et le runtime n’annoncent pas la même version".into());
        }
        let mflux = probe_mflux_runtime(&interpreter);
        Ok::<_, String>((interpreter, version, controller_probe, mflux))
    })();
    match resolved {
        Ok((interpreter, version, controller, mflux)) => {
            let mut engines = vec![UpscaleEngineProbe {
                source: None,
                engine_id: LANCZOS_ENGINE_ID.into(),
                label: "Fidèle · Lanczos".into(),
                available: true,
                experimental: false,
                runtime_id: "pillow-lanczos".into(),
                provider: "pillow-cpu".into(),
                device: "cpu".into(),
                dtype: "uint8".into(),
                detail: "CPU local, déterministe et compatible avec tous les Mac".into(),
            }];
            let (mflux_available, mflux_detail, mflux_source) = match mflux {
                Ok(runtime) => (
                    true,
                    format!(
                        "MFLUX {} · poids SeedVR2 3B vérifiés · exécution hors ligne",
                        runtime.version
                    ),
                    Some(runtime.interpreter.source),
                ),
                Err(error) => (false, error, None),
            };
            engines.push(UpscaleEngineProbe {
                source: mflux_source,
                engine_id: MFLUX_ENGINE_ID.into(),
                label: "Détails IA · MLX".into(),
                available: mflux_available,
                experimental: true,
                runtime_id: "mflux-seedvr2".into(),
                provider: "mlx-metal".into(),
                device: "mlx".into(),
                dtype: "fp16-q8".into(),
                detail: mflux_detail,
            });
            RuntimeProbe {
                available: true,
                version: Some(version),
                interpreter: Some(interpreter.label),
                source: Some(interpreter.source),
                total_memory_bytes: host_total_memory_bytes(),
                detail: if mflux_available {
                    "Lanczos CPU et SeedVR2/MLX prêts, entièrement locaux".into()
                } else {
                    "Lanczos CPU prêt ; SeedVR2/MLX reste optionnel".into()
                },
                controller,
                engines,
            }
        }
        Err(error) => RuntimeProbe {
            available: false,
            version: None,
            interpreter: None,
            source: None,
            total_memory_bytes: host_total_memory_bytes(),
            detail: error,
            controller: DesktopControllerProbe::unavailable(),
            engines: Vec::new(),
        },
    }
}

fn build_runtime_probe(controller: &DesktopController) -> RuntimeProbe {
    build_runtime_probe_with_action(controller, false)
}

#[tauri::command]
pub async fn probe_upscale_runtime(
    controller: State<'_, DesktopController>,
) -> Result<RuntimeProbe, String> {
    let controller = controller.inner().clone();
    tauri::async_runtime::spawn_blocking(move || build_runtime_probe(&controller))
        .await
        .map_err(|error| format!("vérification locale interrompue : {error}"))
}

#[tauri::command]
pub async fn repair_upscale_runtime(
    controller: State<'_, DesktopController>,
) -> Result<RuntimeProbe, String> {
    let controller = controller.inner().clone();
    tauri::async_runtime::spawn_blocking(move || build_runtime_probe_with_action(&controller, true))
        .await
        .map_err(|error| format!("réparation locale interrompue : {error}"))
}

fn support_identifier(value: &str, label: &str) -> Result<String, String> {
    if value.is_empty()
        || value.len() > 80
        || !value.bytes().enumerate().all(|(index, character)| {
            character.is_ascii_alphanumeric()
                || (index > 0 && matches!(character, b'.' | b'_' | b'+' | b'(' | b')' | b'-'))
        })
    {
        return Err(format!(
            "le diagnostic expurgé refuse une valeur {label} non partageable"
        ));
    }
    Ok(value.to_string())
}

fn support_runtime_source_class(source: Option<&str>) -> &'static str {
    match source {
        Some("sidecar intégré") => "bundled-sidecar",
        Some("RASTER_UPSCALE_PYTHON") => "configured-environment",
        Some("environnement du projet") => "project-environment",
        Some("PATH local") => "local-path",
        None => "unresolved",
        Some(_) => "unknown",
    }
}

fn support_core_reason_code(detail: &str) -> &'static str {
    let detail = detail.to_lowercase();
    if detail.contains("doit être un chemin absolu") {
        "configured-runtime-invalid"
    } else if detail.contains("interpréteur configuré introuvable") {
        "configured-runtime-missing"
    } else if detail.contains("dépassé") {
        "core-probe-timeout"
    } else {
        "core-runtime-unavailable"
    }
}

fn support_engine_reason_code(detail: &str) -> &'static str {
    let detail = detail.to_lowercase();
    if detail.contains("runtime mlx absent") {
        "optional-runtime-missing"
    } else if detail.contains("poids") {
        "model-assets-unverified"
    } else if detail.contains("catalogue") {
        "model-catalog-invalid"
    } else if detail.contains("dépassé") {
        "optional-probe-timeout"
    } else if detail.contains("mlx/metal") {
        "accelerator-unavailable"
    } else {
        "optional-runtime-unavailable"
    }
}

fn support_operating_system() -> &'static str {
    match std::env::consts::OS {
        "macos" => "macos",
        "linux" => "linux",
        "windows" => "windows",
        _ => "unknown",
    }
}

#[cfg(target_os = "macos")]
fn support_os_version() -> Option<String> {
    let output = Command::new("/usr/bin/sw_vers")
        .arg("-productVersion")
        .output()
        .ok()?;
    if !output.status.success() {
        return None;
    }
    let version = String::from_utf8(output.stdout).ok()?;
    support_identifier(version.trim(), "de version macOS").ok()
}

#[cfg(not(target_os = "macos"))]
fn support_os_version() -> Option<String> {
    None
}

fn build_support_diagnostic(probe: &RuntimeProbe) -> Result<SupportDiagnosticDocument, String> {
    let engines = if probe.available {
        probe
            .engines
            .iter()
            .map(|engine| {
                Ok(SupportDiagnosticEngine {
                    engine_id: support_identifier(&engine.engine_id, "d’identifiant moteur")?,
                    available: engine.available,
                    experimental: engine.experimental,
                    runtime_id: support_identifier(&engine.runtime_id, "de runtime moteur")?,
                    provider: support_identifier(&engine.provider, "de fournisseur moteur")?,
                    device: support_identifier(&engine.device, "de périphérique moteur")?,
                    dtype: support_identifier(&engine.dtype, "de précision moteur")?,
                    reason_code: (!engine.available)
                        .then(|| support_engine_reason_code(&engine.detail)),
                })
            })
            .collect::<Result<Vec<_>, String>>()?
    } else {
        Vec::new()
    };
    let status = if !probe.available {
        "unavailable"
    } else if !engines.is_empty() && engines.iter().all(|engine| engine.available) {
        "ready"
    } else {
        "degraded"
    };
    let created_at_unix_ms = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_err(|_| "horloge locale invalide pour le diagnostic expurgé".to_string())?
        .as_millis();
    let mut document = SupportDiagnosticDocument {
        schema_version: 1,
        document_type: "support-diagnostic",
        created_at_unix_ms,
        diagnostic_id: "0".repeat(64),
        application: SupportDiagnosticApplication {
            product: "raster-upscale",
            app_version: support_identifier(env!("CARGO_PKG_VERSION"), "de version app")?,
            runtime_version: probe
                .version
                .as_deref()
                .map(|version| support_identifier(version, "de version runtime"))
                .transpose()?,
            runtime_source_class: support_runtime_source_class(probe.source.as_deref()),
        },
        platform: SupportDiagnosticPlatform {
            os: support_operating_system(),
            os_version: support_os_version(),
            architecture: support_identifier(std::env::consts::ARCH, "d’architecture")?,
            total_memory_bytes: probe.total_memory_bytes,
        },
        runtime: SupportDiagnosticRuntime {
            core_available: probe.available,
            status,
            core_reason_code: (!probe.available).then(|| support_core_reason_code(&probe.detail)),
            engines,
        },
        privacy: SupportDiagnosticPrivacy {
            profile: "support-safe-v1",
            status: "verified",
            local_only: true,
            inspection: "allowlist-and-string-scan",
            excluded_fields: SUPPORT_DIAGNOSTIC_EXCLUDED_FIELDS,
            omission_count: SUPPORT_DIAGNOSTIC_EXCLUDED_FIELDS.len(),
            redaction_count: 0,
        },
    };
    let identity_material = serde_json::to_vec(&document)
        .map_err(|error| format!("identité du diagnostic expurgé invalide : {error}"))?;
    document.diagnostic_id = hex::encode(Sha256::digest(identity_material));
    let serialized = serde_json::to_value(&document)
        .map_err(|error| format!("diagnostic expurgé invalide : {error}"))?;
    assert_support_diagnostic_safe(&serialized)?;
    Ok(document)
}

fn unsafe_support_string(value: &str) -> bool {
    let lower = value.to_ascii_lowercase();
    let windows_drive = value.as_bytes().get(1) == Some(&b':')
        && value
            .as_bytes()
            .get(2)
            .is_some_and(|character| matches!(character, b'\\' | b'/'));
    value.starts_with('/')
        || value.starts_with("\\\\")
        || windows_drive
        || lower.contains("/users/")
        || lower.contains("\\users\\")
        || lower.contains("bearer ")
        || lower.contains("password=")
        || lower.contains("secret=")
        || lower.contains("token=")
        || lower.contains("api_key=")
        || lower.contains("access_key=")
}

fn assert_support_diagnostic_safe(value: &serde_json::Value) -> Result<(), String> {
    match value {
        serde_json::Value::String(text) if unsafe_support_string(text) => Err(
            "le contrôle de confidentialité a bloqué une valeur sensible ; aucun fichier n’a été créé"
                .into(),
        ),
        serde_json::Value::Array(values) => {
            for value in values {
                assert_support_diagnostic_safe(value)?;
            }
            Ok(())
        }
        serde_json::Value::Object(values) => {
            for value in values.values() {
                assert_support_diagnostic_safe(value)?;
            }
            Ok(())
        }
        _ => Ok(()),
    }
}

fn write_support_diagnostic(
    destination: &Path,
    probe: &RuntimeProbe,
) -> Result<SupportDiagnosticExport, String> {
    if !destination.is_absolute()
        || !destination
            .extension()
            .and_then(|value| value.to_str())
            .is_some_and(|value| value.eq_ignore_ascii_case("json"))
    {
        return Err("le diagnostic doit utiliser un chemin absolu terminé par .json".into());
    }
    let file_name = destination
        .file_name()
        .and_then(|value| value.to_str())
        .ok_or_else(|| "nom de diagnostic non UTF-8".to_string())?
        .to_string();
    let parent = destination
        .parent()
        .ok_or_else(|| "dossier du diagnostic absent".to_string())?
        .canonicalize()
        .map_err(|error| format!("dossier du diagnostic inaccessible : {error}"))?;
    if !parent.is_dir() {
        return Err("la destination du diagnostic n’est pas un dossier".into());
    }
    let destination = parent.join(&file_name);
    if let Ok(metadata) = fs::symlink_metadata(&destination) {
        if metadata.file_type().is_symlink() {
            return Err("le diagnostic ne peut pas remplacer un lien symbolique".into());
        }
        if !metadata.is_file() {
            return Err("la destination du diagnostic n’est pas un fichier".into());
        }
    }
    let document = build_support_diagnostic(probe)?;
    let mut bytes = serde_json::to_vec_pretty(&document)
        .map_err(|error| format!("sérialisation du diagnostic interrompue : {error}"))?;
    bytes.push(b'\n');
    if bytes.len() > MAX_SUPPORT_DIAGNOSTIC_BYTES {
        return Err("le diagnostic expurgé dépasse la limite locale de 64 Ko".into());
    }
    let serialized = serde_json::from_slice(&bytes)
        .map_err(|error| format!("relecture du diagnostic impossible : {error}"))?;
    assert_support_diagnostic_safe(&serialized)?;

    let mut temporary = None;
    let mut temporary_file = None;
    for attempt in 0..100_u8 {
        let path = parent.join(format!(
            ".raster-upscale-support-{}-{attempt}.tmp",
            std::process::id()
        ));
        match OpenOptions::new().write(true).create_new(true).open(&path) {
            Ok(file) => {
                temporary = Some(path);
                temporary_file = Some(file);
                break;
            }
            Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => continue,
            Err(error) => {
                return Err(format!(
                    "impossible de préparer le diagnostic expurgé : {error}"
                ));
            }
        }
    }
    let temporary =
        temporary.ok_or_else(|| "aucun nom temporaire de diagnostic disponible".to_string())?;
    let mut file =
        temporary_file.ok_or_else(|| "fichier temporaire de diagnostic absent".to_string())?;
    if let Err(error) = file.write_all(&bytes).and_then(|_| file.sync_all()) {
        let _ = fs::remove_file(&temporary);
        return Err(format!(
            "écriture du diagnostic expurgé interrompue : {error}"
        ));
    }
    drop(file);
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if let Err(error) = fs::set_permissions(&temporary, fs::Permissions::from_mode(0o600)) {
            let _ = fs::remove_file(&temporary);
            return Err(format!("permissions du diagnostic invalides : {error}"));
        }
    }
    if let Err(error) = fs::rename(&temporary, &destination) {
        let _ = fs::remove_file(&temporary);
        return Err(format!(
            "impossible de finaliser le diagnostic expurgé : {error}"
        ));
    }
    let canonical = destination
        .canonicalize()
        .map_err(|error| format!("diagnostic créé mais inaccessible : {error}"))?;
    Ok(SupportDiagnosticExport {
        path: canonical.display().to_string(),
        file_name,
        diagnostic_id: document.diagnostic_id,
        privacy_profile: document.privacy.profile,
        omitted_field_count: document.privacy.omission_count,
    })
}

fn audition_profile(
    profile: &str,
    domain: &str,
) -> Result<
    (
        &'static str,
        &'static str,
        &'static str,
        &'static str,
        serde_json::Value,
    ),
    String,
> {
    match profile {
        "lanczos-faithful" => {
            validated_recipe_domain(LANCZOS_ENGINE_ID, domain)?;
            Ok((
                LANCZOS_ENGINE_ID,
                "faithful",
                "cpu",
                "uint8",
                serde_json::json!({"reducing_gap": 3.0, "sharpening": 0.0}),
            ))
        }
        "lanczos-crisp" => {
            validated_recipe_domain(LANCZOS_ENGINE_ID, domain)?;
            Ok((
                LANCZOS_ENGINE_ID,
                "restore",
                "cpu",
                "uint8",
                serde_json::json!({"reducing_gap": 3.0, "sharpening": 0.65}),
            ))
        }
        "seedvr2-balanced" => {
            validated_recipe_domain(MFLUX_ENGINE_ID, domain)?;
            Ok((
                MFLUX_ENGINE_ID,
                "creative-experimental",
                "mlx",
                "fp16",
                serde_json::json!({
                    "quantize_bits": 8,
                    "softness": 0.0,
                    "mlx_cache_limit_gb": 0
                }),
            ))
        }
        _ => Err("le profil d’audition local n’est pas autorisé".into()),
    }
}

fn audition_cache_directory(root: &Path) -> Result<PathBuf, String> {
    fs::create_dir_all(root)
        .map_err(|error| format!("création du cache local impossible : {error}"))?;
    let canonical_root = root
        .canonicalize()
        .map_err(|error| format!("cache local inaccessible : {error}"))?;
    let directory = canonical_root.join("roi-auditions-v1");
    match fs::symlink_metadata(&directory) {
        Ok(metadata) if metadata.file_type().is_symlink() || !metadata.is_dir() => {
            return Err("le cache d’audition doit être un dossier non symbolique".into());
        }
        Ok(_) => {}
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => fs::create_dir(&directory)
            .map_err(|value| format!("création du cache d’audition impossible : {value}"))?,
        Err(error) => return Err(format!("cache d’audition inaccessible : {error}")),
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&directory, fs::Permissions::from_mode(0o700))
            .map_err(|error| format!("permissions du cache d’audition invalides : {error}"))?;
    }
    let canonical = directory
        .canonicalize()
        .map_err(|error| format!("cache d’audition non résolu : {error}"))?;
    if canonical.parent() != Some(canonical_root.as_path()) {
        return Err("le cache d’audition sort du dossier local autorisé".into());
    }
    Ok(canonical)
}

fn is_sha256(value: &str) -> bool {
    value.len() == 64
        && value
            .bytes()
            .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
}

fn is_false(value: &bool) -> bool {
    !*value
}

fn verified_sha256(value: &str) -> Option<String> {
    is_sha256(value).then(|| value.to_string())
}

fn checked_optional_sha(value: &Option<String>) -> Option<Option<String>> {
    match value {
        None => Some(None),
        Some(text) if is_sha256(text) => Some(Some(text.clone())),
        Some(_) => None,
    }
}

fn created_file_facts(delivery: &BatchDelivery) -> Option<CreatedFileFacts> {
    if delivery.verification_status != "verified"
        || delivery.metadata_detail_status.as_deref() != Some("complete")
    {
        return None;
    }
    let source_icc = checked_optional_sha(&delivery.source_icc_profile_sha256)?;
    let output_icc = checked_optional_sha(&delivery.output_icc_profile_sha256)?;
    let color = if source_icc.is_none() && output_icc.is_none() {
        "absent"
    } else if source_icc == output_icc {
        "same"
    } else {
        "different"
    };
    let reading_order = delivery.orientation_policy.as_deref()
        == Some("require-normalized-strip-tag")
        && delivery.exif_present == Some(false)
        && delivery.output_orientation.is_none()
        && matches!(delivery.source_orientation, None | Some(1));
    let orientation = if reading_order {
        "reading-order"
    } else if delivery
        .output_orientation
        .is_some_and(|value| (1..=8).contains(&value))
    {
        "tag-remains"
    } else {
        "unknown"
    };
    Some(CreatedFileFacts {
        color: color.to_string(),
        source_icc_profile_sha256: source_icc,
        output_icc_profile_sha256: output_icc,
        orientation: orientation.to_string(),
        source_orientation: delivery
            .source_orientation
            .filter(|value| (1..=8).contains(value)),
        output_orientation: delivery
            .output_orientation
            .filter(|value| (1..=8).contains(value)),
    })
}

fn recipe_hash_from_evidence(evidence: &RunEvidence) -> Option<String> {
    evidence
        .context
        .get("recipe")
        .and_then(|recipe| recipe.get("recipe_hash"))
        .and_then(serde_json::Value::as_str)
        .and_then(verified_sha256)
}

fn invention_allowed_from_evidence(intent: Option<&str>, evidence: &RunEvidence) -> bool {
    if intent == Some(CREATIVE_EXPERIMENTAL_INTENT) {
        return true;
    }
    evidence
        .context
        .get("recipe")
        .and_then(|recipe| recipe.get("passes"))
        .and_then(serde_json::Value::as_array)
        .is_some_and(|passes| {
            passes.iter().any(|pass| {
                pass.get("invention_allowed")
                    .and_then(serde_json::Value::as_bool)
                    == Some(true)
            })
        })
}

fn audition_roi_in_bounds(rect: &AuditionPixelRect) -> bool {
    (32..=1024).contains(&rect.width) && (32..=1024).contains(&rect.height)
}

fn write_private_json(path: &Path, value: &serde_json::Value) -> Result<(), String> {
    let payload = serde_json::to_vec_pretty(value)
        .map_err(|error| format!("preuve d’audition Lab invalide : {error}"))?;
    let temporary = path.with_extension("json.tmp");
    if let Err(error) = fs::write(&temporary, payload) {
        let _ = fs::remove_file(&temporary);
        return Err(format!(
            "écriture de la preuve d’audition Lab impossible : {error}"
        ));
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if let Err(error) = fs::set_permissions(&temporary, fs::Permissions::from_mode(0o600)) {
            let _ = fs::remove_file(&temporary);
            return Err(format!(
                "permissions de la preuve d’audition Lab invalides : {error}"
            ));
        }
    }
    if let Err(error) = fs::rename(&temporary, path) {
        let _ = fs::remove_file(&temporary);
        return Err(format!(
            "finalisation de la preuve d’audition Lab impossible : {error}"
        ));
    }
    Ok(())
}

fn copy_regular_file(from: &Path, to: &Path) -> Result<(), String> {
    let metadata = fs::symlink_metadata(from)
        .map_err(|error| format!("plan d’audition inaccessible : {error}"))?;
    if metadata.file_type().is_symlink() || !metadata.is_file() {
        return Err("le plan d’audition n’est pas un fichier régulier".into());
    }
    fs::copy(from, to).map_err(|error| format!("copie du plan d’audition impossible : {error}"))?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(to, fs::Permissions::from_mode(0o600))
            .map_err(|error| format!("permissions du plan d’audition invalides : {error}"))?;
    }
    Ok(())
}

fn lab_candidate_from_result(
    candidate: &AuditionCandidateResponse,
) -> Option<AuditionLabCandidate> {
    if !is_sha256(&candidate.recipe_sha256) || !is_sha256(&candidate.treatment_sha256) {
        return None;
    }
    let runtime = candidate.runtime.as_ref();
    Some(AuditionLabCandidate {
        candidate_id: candidate.candidate_id.clone(),
        label: candidate.label.clone(),
        model_id: candidate.model_id.clone(),
        recipe_sha256: candidate.recipe_sha256.clone(),
        treatment_sha256: candidate.treatment_sha256.clone(),
        status: candidate.status.clone(),
        cache_hit: candidate.cache_hit,
        runtime_id: runtime.map(|value| value.runtime_id.clone()),
        provider: runtime.map(|value| value.provider.clone()),
        device: runtime.map(|value| value.device.clone()),
        dtype: runtime.map(|value| value.dtype.clone()),
    })
}

fn audition_lab_from_parts(
    plan: &AuditionPlanRecord,
    summary: &StoredAuditionLab,
) -> Option<AuditionLabEvidence> {
    if plan.document_type != "audition-roi-plan"
        || plan.schema_version != 1
        || !is_sha256(&plan.plan_sha256)
        || !is_sha256(&plan.source_sha256)
        || !matches!(plan.scale, 2 | 4)
        || !audition_roi_in_bounds(&plan.roi)
        || summary.document_type != "audition-roi-lab"
        || summary.plan_sha256 != plan.plan_sha256
        || !is_sha256(&summary.crop_sha256)
        || !is_sha256(&summary.source_roi_sha256)
        || summary.candidates.len() != plan.candidates.len()
        || !(2..=4).contains(&summary.candidates.len())
    {
        return None;
    }
    let candidates = summary
        .candidates
        .iter()
        .zip(plan.candidates.iter())
        .map(|(stored, planned)| {
            if stored.candidate_id != planned.candidate_id
                || stored.model_id != planned.model_id
                || stored.recipe_sha256 != planned.recipe_sha256
                || stored.treatment_sha256 != planned.treatment_sha256
                || !is_sha256(&stored.recipe_sha256)
            {
                return None;
            }
            Some(AuditionLabCandidate {
                candidate_id: stored.candidate_id.clone(),
                label: stored.label.clone(),
                model_id: stored.model_id.clone(),
                recipe_sha256: stored.recipe_sha256.clone(),
                treatment_sha256: stored.treatment_sha256.clone(),
                status: stored.status.clone(),
                cache_hit: stored.cache_hit,
                runtime_id: stored
                    .runtime
                    .as_ref()
                    .map(|value| value.runtime_id.clone()),
                provider: stored.runtime.as_ref().map(|value| value.provider.clone()),
                device: stored.runtime.as_ref().map(|value| value.device.clone()),
                dtype: stored.runtime.as_ref().map(|value| value.dtype.clone()),
            })
        })
        .collect::<Option<Vec<_>>>()?;
    Some(AuditionLabEvidence {
        plan_sha256: plan.plan_sha256.clone(),
        source_sha256: plan.source_sha256.clone(),
        scale: plan.scale,
        roi: plan.roi.clone(),
        crop: plan.crop.clone(),
        output_roi: plan.output_roi.clone(),
        context_pixels: plan.context_pixels,
        crop_cache_hit: summary.crop_cache_hit,
        crop_sha256: summary.crop_sha256.clone(),
        source_roi_sha256: summary.source_roi_sha256.clone(),
        candidates,
    })
}

fn verified_audition_lab_evidence(inner_run: &Path) -> Option<AuditionLabEvidence> {
    let plan: AuditionPlanRecord = read_json_file(
        &inner_run.join(AUDITION_LAB_PLAN_RELATIVE),
        "plan d’audition",
    )
    .ok()?;
    let summary: StoredAuditionLab = read_json_file(
        &inner_run.join(AUDITION_LAB_SUMMARY_RELATIVE),
        "résumé d’audition Lab",
    )
    .ok()?;
    audition_lab_from_parts(&plan, &summary)
}

fn difficulty_signal_allowed(signal_id: &str) -> bool {
    DIFFICULTY_SIGNAL_IDS.contains(&signal_id)
}

fn difficulty_value_label(value: &serde_json::Value) -> Option<String> {
    match value {
        serde_json::Value::Null => None,
        serde_json::Value::Bool(flag) => Some(if *flag { "oui".into() } else { "non".into() }),
        serde_json::Value::Number(number) => {
            number
                .as_f64()
                .filter(|value| value.is_finite())
                .map(|value| {
                    if (value.abs() > 0.0 && value.abs() < 0.0001) || value.abs() >= 100_000.0 {
                        format!("{value:.3e}")
                    } else {
                        format!("{value}")
                    }
                })
        }
        serde_json::Value::String(text) if !text.trim().is_empty() => Some(text.clone()),
        _ => None,
    }
}

fn difficulty_category_for(signal_id: &str, category: &str) -> Option<&'static str> {
    if !difficulty_signal_allowed(signal_id) {
        return None;
    }
    if category == "clipping" || signal_id.starts_with("clipping_") {
        return Some("clipping");
    }
    if category == "redgradation" || signal_id.starts_with("redgrad_") {
        return Some("redgradation");
    }
    if signal_id.starts_with("face_art_") {
        return Some("face_art");
    }
    None
}

fn postprocess_relative(evidence: &RunEvidence) -> String {
    evidence
        .artifacts
        .get("postprocess_diagnostics")
        .and_then(serde_json::Value::as_str)
        .filter(|value| !value.is_empty() && !Path::new(value).is_absolute())
        .unwrap_or(POSTPROCESS_DIAGNOSTICS_RELATIVE)
        .to_string()
}

fn verified_postprocess_signals(
    inner_run: &Path,
    evidence: &RunEvidence,
) -> Option<Vec<DifficultySignal>> {
    let relative = postprocess_relative(evidence);
    let path = inner_run.join(&relative);
    if path
        .symlink_metadata()
        .ok()
        .is_none_or(|metadata| metadata.file_type().is_symlink() || !metadata.is_file())
    {
        return None;
    }
    if let Some(expected) = evidence
        .adapter_metrics
        .get("postprocess_diagnostics_sha256")
        .and_then(serde_json::Value::as_str)
    {
        if !is_sha256(expected) {
            return None;
        }
        let actual = sha256_file(&path, "postprocess").ok()?;
        if actual != expected {
            return None;
        }
    }
    let stored: StoredPostprocessDiagnostics = read_json_file(&path, "postprocess").ok()?;
    if stored.document_type != "postprocess-diagnostics" {
        return None;
    }
    let mut signals = Vec::new();
    for signal in stored.signals {
        if signal.availability != "observed" {
            continue;
        }
        let Some(category) = difficulty_category_for(&signal.signal_id, &signal.category) else {
            continue;
        };
        let Some(value_label) = difficulty_value_label(&signal.value) else {
            continue;
        };
        if signal.label.trim().is_empty()
            || signal.unit.trim().is_empty()
            || signal.protocol.trim().is_empty()
            || signal.limitation.trim().is_empty()
        {
            continue;
        }
        signals.push(DifficultySignal {
            signal_id: signal.signal_id,
            category: category.to_string(),
            label: signal.label,
            value_label,
            unit: signal.unit,
            protocol: signal.protocol,
            calibration: signal.calibration,
            availability: signal.availability,
            limitation: signal.limitation,
        });
    }
    Some(signals)
}

fn difficulty_signals_from_quality_metrics(
    metrics: &BTreeMap<String, serde_json::Value>,
    existing: &[DifficultySignal],
) -> Vec<DifficultySignal> {
    let mut signals = Vec::new();
    for signal_id in DIFFICULTY_SIGNAL_IDS {
        if existing.iter().any(|signal| signal.signal_id == *signal_id) {
            continue;
        }
        let Some(value) = metrics.get(*signal_id) else {
            continue;
        };
        let Some(value_label) = difficulty_value_label(value) else {
            continue;
        };
        let Some(category) = difficulty_category_for(signal_id, "") else {
            continue;
        };
        let (label, unit, protocol, limitation) = match *signal_id {
            id if id.starts_with("clipping_") => (
                "Clipping encodé",
                "fraction",
                "encoded-rgb-clipping-reference-free-v1",
                "Les extrema RGB encodés peuvent être intentionnels.",
            ),
            id if id.starts_with("redgrad_") => (
                "Redégradation vers la source",
                "code-value",
                "redgradation-cycle-v1",
                "La consistance de cycle n’est pas un score d’hallucination calibré.",
            ),
            _ => (
                "Haute fréquence / artefact portrait",
                "code-value",
                "portrait-artifact-v1",
                "Proxy structurel de ROI, pas un détecteur de visage ni un verdict.",
            ),
        };
        signals.push(DifficultySignal {
            signal_id: (*signal_id).to_string(),
            category: category.to_string(),
            label: label.to_string(),
            value_label,
            unit: unit.to_string(),
            protocol: protocol.to_string(),
            calibration: "uncalibrated".to_string(),
            availability: "observed".to_string(),
            limitation: limitation.to_string(),
        });
    }
    signals
}

fn difficulty_rois_from_quality_metrics(
    metrics: &BTreeMap<String, serde_json::Value>,
) -> Vec<DifficultyRoi> {
    let Some(entries) = metrics
        .get("roi_metrics")
        .and_then(serde_json::Value::as_object)
    else {
        return Vec::new();
    };
    let mut rois = Vec::new();
    for (roi_id, raw) in entries {
        if roi_id.is_empty() || roi_id.len() > 80 {
            continue;
        }
        let Some(object) = raw.as_object() else {
            continue;
        };
        let label = object
            .get("label")
            .and_then(serde_json::Value::as_str)
            .unwrap_or(roi_id)
            .trim();
        if label.is_empty() || label.len() > 80 {
            continue;
        }
        let Some(box_object) = object.get("box").and_then(serde_json::Value::as_object) else {
            continue;
        };
        let Some(x) = box_object.get("x").and_then(serde_json::Value::as_u64) else {
            continue;
        };
        let Some(y) = box_object.get("y").and_then(serde_json::Value::as_u64) else {
            continue;
        };
        let Some(width) = box_object.get("width").and_then(serde_json::Value::as_u64) else {
            continue;
        };
        let Some(height) = box_object.get("height").and_then(serde_json::Value::as_u64) else {
            continue;
        };
        if width == 0 || height == 0 || x > u32::MAX as u64 || y > u32::MAX as u64 {
            continue;
        }
        let mut readings = Vec::new();
        for signal_id in DIFFICULTY_SIGNAL_IDS {
            let Some(value) = object.get(*signal_id) else {
                continue;
            };
            let Some(value_label) = difficulty_value_label(value) else {
                continue;
            };
            readings.push(DifficultyRoiReading {
                signal_id: (*signal_id).to_string(),
                value_label,
            });
        }
        rois.push(DifficultyRoi {
            roi_id: roi_id.clone(),
            label: label.to_string(),
            x: x as u32,
            y: y as u32,
            width: width as u32,
            height: height as u32,
            readings,
        });
        if rois.len() >= 8 {
            break;
        }
    }
    rois.sort_by(|left, right| left.roi_id.cmp(&right.roi_id));
    rois
}

fn verified_difficulty_map(inner_run: &Path, evidence: &RunEvidence) -> Option<DifficultyMap> {
    let mut signals = verified_postprocess_signals(inner_run, evidence).unwrap_or_default();
    signals.extend(difficulty_signals_from_quality_metrics(
        &evidence.quality_metrics,
        &signals,
    ));
    signals.sort_by(|left, right| {
        left.category
            .cmp(&right.category)
            .then_with(|| left.signal_id.cmp(&right.signal_id))
    });
    let rois = difficulty_rois_from_quality_metrics(&evidence.quality_metrics);
    if signals.is_empty() && rois.is_empty() {
        return None;
    }
    Some(DifficultyMap { signals, rois })
}

const MAX_RECORDED_TILE_SEAMS: usize = 64;

fn optional_tile_boundaries(
    metrics: &BTreeMap<String, serde_json::Value>,
    key: &str,
    extent: u32,
) -> Option<Vec<u32>> {
    let Some(value) = metrics.get(key) else {
        return Some(Vec::new());
    };
    let array = value.as_array()?;
    if array.len() > MAX_RECORDED_TILE_SEAMS {
        return None;
    }
    let mut boundaries = Vec::new();
    for item in array {
        let Some(pixel) = json_u32(item) else {
            return None;
        };
        if pixel == 0 || pixel >= extent {
            return None;
        }
        boundaries.push(pixel);
    }
    boundaries.sort_unstable();
    boundaries.dedup();
    Some(boundaries)
}

fn verified_tile_seams(
    evidence: &RunEvidence,
    output_width: u32,
    output_height: u32,
) -> Option<TileSeams> {
    if output_width == 0 || output_height == 0 {
        return None;
    }
    let vertical_px = optional_tile_boundaries(
        &evidence.adapter_metrics,
        "tile_vertical_boundaries_px",
        output_width,
    )?;
    let horizontal_px = optional_tile_boundaries(
        &evidence.adapter_metrics,
        "tile_horizontal_boundaries_px",
        output_height,
    )?;
    if vertical_px.is_empty() && horizontal_px.is_empty() {
        return None;
    }
    let tile_count = evidence
        .adapter_metrics
        .get("tile_count")
        .and_then(json_u32)
        .filter(|count| {
            *count >= 2 && *count <= (MAX_RECORDED_TILE_SEAMS * MAX_RECORDED_TILE_SEAMS) as u32
        });
    Some(TileSeams {
        vertical_px,
        horizontal_px,
        tile_count,
        protocol: "recorded-tile-boundaries-v1".into(),
        limitation: "Frontières enregistrées par l’adapteur. Pas un verdict de couture calibré."
            .into(),
    })
}

fn latest_audition_for_source(
    cache_root: &Path,
    source_sha256: &str,
    scale: Option<u8>,
) -> Option<AuditionResponse> {
    let root = cache_root.join("auditions-v1");
    let mut ranked: Vec<(u8, std::time::SystemTime, PathBuf)> = Vec::new();
    for entry in fs::read_dir(&root).ok()?.flatten() {
        let path = entry.path();
        let metadata = match fs::symlink_metadata(&path) {
            Ok(value) if value.is_dir() && !value.file_type().is_symlink() => value,
            _ => continue,
        };
        let name = path
            .file_name()
            .and_then(|value| value.to_str())
            .unwrap_or("");
        if !is_sha256(name) {
            continue;
        }
        let plan: AuditionPlanRecord = match read_json_file(&path.join("plan.json"), "plan") {
            Ok(value) => value,
            Err(_) => continue,
        };
        if plan.source_sha256 != source_sha256 || plan.plan_sha256 != name {
            continue;
        }
        let scale_rank = if scale == Some(plan.scale) { 0 } else { 1 };
        let modified = metadata.modified().unwrap_or(std::time::UNIX_EPOCH);
        ranked.push((scale_rank, modified, path));
    }
    ranked.sort_by(|left, right| left.0.cmp(&right.0).then(right.1.cmp(&left.1)));
    let workspace = ranked.into_iter().next()?.2;
    read_json_file(&workspace.join("audition.json"), "audition").ok()
}

fn persist_audition_lab_evidence(
    inner_run: &Path,
    audition: &AuditionResponse,
) -> Result<AuditionLabEvidence, String> {
    let plan_source = Path::new(&audition.audition_directory).join("plan.json");
    let candidates = audition
        .candidates
        .iter()
        .map(lab_candidate_from_result)
        .collect::<Option<Vec<_>>>()
        .ok_or_else(|| "candidats d’audition incomplets".to_string())?;
    if candidates.len() != audition.plan.candidates.len() {
        return Err("le résumé d’audition contredit son plan".into());
    }
    copy_regular_file(&plan_source, &inner_run.join(AUDITION_LAB_PLAN_RELATIVE))?;
    let stored_candidates = audition.candidates.iter().map(|candidate| {
        let runtime = candidate.runtime.as_ref().map(|runtime| {
            serde_json::json!({
                "runtime_id": runtime.runtime_id,
                "provider": runtime.provider,
                "device": runtime.device,
                "dtype": runtime.dtype,
                "fingerprint_sha256": runtime.fingerprint_sha256,
            })
        });
        serde_json::json!({
            "candidate_id": candidate.candidate_id,
            "label": candidate.label,
            "model_id": candidate.model_id,
            "recipe_sha256": candidate.recipe_sha256,
            "treatment_sha256": candidate.treatment_sha256,
            "status": candidate.status,
            "cache_hit": candidate.cache_hit,
            "runtime": runtime,
        })
    });
    write_private_json(
        &inner_run.join(AUDITION_LAB_SUMMARY_RELATIVE),
        &serde_json::json!({
            "schema_version": 1,
            "document_type": "audition-roi-lab",
            "plan_sha256": audition.plan.plan_sha256,
            "crop_cache_hit": audition.crop_cache_hit,
            "crop_sha256": audition.crop.crop_sha256,
            "source_roi_sha256": audition.crop.source_roi_sha256,
            "candidates": stored_candidates.collect::<Vec<_>>(),
        }),
    )?;
    verified_audition_lab_evidence(inner_run)
        .ok_or_else(|| "preuve d’audition Lab illisible après copie".to_string())
}

fn inner_run_and_source(batch_directory: &Path) -> Result<(PathBuf, String), String> {
    let batch: BatchRecord = read_json_file(&batch_directory.join("batch.json"), "preuve batch")?;
    if batch.items.len() != 1 {
        return Err("la preuve batch ne contient pas exactement une image".into());
    }
    let item = batch
        .items
        .into_iter()
        .next()
        .ok_or_else(|| "preuve de run absente".to_string())?;
    let source_sha256 = item.input.source_sha256;
    if !is_sha256(&source_sha256) {
        return Err("empreinte de source absente de la preuve".into());
    }
    let relative = item
        .run_directory
        .ok_or_else(|| "dossier du run absent de la preuve".to_string())?;
    let run_directory = batch_directory
        .join(relative)
        .canonicalize()
        .map_err(|error| format!("run prouvé mais inaccessible : {error}"))?;
    require_path_below(&run_directory, batch_directory, "le run")?;
    Ok((run_directory, source_sha256))
}

fn enrich_audition_lab_on_batch(
    cache_root: Option<&Path>,
    batch_directory: &Path,
    scale: Option<u8>,
    response: &mut UpscaleResponse,
) {
    let Ok((inner_run, source_sha256)) = inner_run_and_source(batch_directory) else {
        return;
    };
    if let Some(existing) = verified_audition_lab_evidence(&inner_run) {
        response.audition_lab = Some(existing);
        return;
    }
    let Some(cache) = cache_root else {
        return;
    };
    let Some(audition) = latest_audition_for_source(cache, &source_sha256, scale) else {
        return;
    };
    if let Ok(evidence) = persist_audition_lab_evidence(&inner_run, &audition) {
        response.audition_lab = Some(evidence);
    }
}

fn audition_cache_from_app(app: &tauri::AppHandle) -> Option<PathBuf> {
    audition_cache_directory(&app.path().app_cache_dir().ok()?).ok()
}

fn json_u32(value: &serde_json::Value) -> Option<u32> {
    if let Some(int) = value.as_u64() {
        return u32::try_from(int).ok();
    }
    if let Some(int) = value.as_i64() {
        return u32::try_from(int).ok();
    }
    let number = value.as_f64()?;
    if !number.is_finite() || number.fract() != 0.0 || number < 0.0 || number > f64::from(u32::MAX)
    {
        return None;
    }
    Some(number as u32)
}

fn relative_faithful_intermediate(relative: &str) -> Option<&Path> {
    if relative != FAITHFUL_INTERMEDIATE_RELATIVE {
        return None;
    }
    let path = Path::new(relative);
    if path.is_absolute()
        || path.components().any(|component| {
            matches!(
                component,
                Component::ParentDir | Component::Prefix(_) | Component::RootDir
            )
        })
    {
        return None;
    }
    Some(path)
}

fn verified_faithful_intermediate(
    intent: Option<&str>,
    inner_run: &Path,
    output_path: &Path,
    output_width: u32,
    output_height: u32,
    evidence: &RunEvidence,
) -> Option<FaithfulIntermediate> {
    if intent != Some(CREATIVE_EXPERIMENTAL_INTENT) {
        return None;
    }
    let claimed_relative = evidence
        .artifacts
        .get("faithful_intermediate")
        .and_then(serde_json::Value::as_str)?;
    let claimed = evidence
        .context
        .get("recipe")?
        .get("faithful_intermediate")?;
    if claimed.get("artifact").and_then(serde_json::Value::as_str) != Some(claimed_relative) {
        return None;
    }
    let relative = relative_faithful_intermediate(claimed_relative)?;
    let sha256 = claimed.get("sha256").and_then(serde_json::Value::as_str)?;
    if !is_sha256(sha256) {
        return None;
    }
    let claimed_width = claimed.get("width").and_then(json_u32)?;
    let claimed_height = claimed.get("height").and_then(json_u32)?;
    if claimed_width != output_width || claimed_height != output_height {
        return None;
    }
    let joined = inner_run.join(relative);
    let metadata = fs::symlink_metadata(&joined).ok()?;
    if metadata.file_type().is_symlink() || !metadata.is_file() {
        return None;
    }
    let canonical = joined.canonicalize().ok()?;
    require_path_below(&canonical, inner_run, "l’intermédiaire fidèle").ok()?;
    if image_extension(&canonical).ok()?.as_str() != "png" {
        return None;
    }
    if canonical == output_path {
        return None;
    }
    let actual = sha256_file(&canonical, "intermédiaire fidèle").ok()?;
    if actual != sha256 {
        return None;
    }
    let precision = crate::image_header::inspect_source_precision(&canonical, "png").ok()?;
    let width = precision.width?;
    let height = precision.height?;
    if width != claimed_width || height != claimed_height {
        return None;
    }
    Some(FaithfulIntermediate {
        path: canonical.display().to_string(),
        sha256: actual,
        width,
        height,
        size_bytes: metadata.len(),
    })
}

fn allow_faithful_intermediate_preview(app: &tauri::AppHandle, result: &mut UpscaleResponse) {
    let Some(path) = result
        .faithful_intermediate
        .as_ref()
        .map(|item| item.path.clone())
    else {
        return;
    };
    if app.asset_protocol_scope().allow_file(&path).is_err() {
        result.faithful_intermediate = None;
    }
}

fn validate_audition_result(
    result: AuditionResponse,
    request: &AuditionRequest,
    source: &Path,
    cache_root: &Path,
) -> Result<AuditionResponse, String> {
    if result.schema_version != 1 || result.document_type != "audition-roi-result" {
        return Err("le résultat d’audition utilise un contrat inconnu".into());
    }
    if result.plan.schema_version != 1
        || result.plan.document_type != "audition-roi-plan"
        || result.plan.scale != request.scale
        || result.plan.roi != request.roi
        || !is_sha256(&result.plan.plan_sha256)
        || result.crop.plan_sha256 != result.plan.plan_sha256
        || result.crop.source_sha256 != result.plan.source_sha256
        || result.crop.metadata_policy != "icc-only-exif-stripped"
    {
        return Err("le plan d’audition contredit la demande locale".into());
    }
    if request
        .context_pixels
        .is_some_and(|value| value != result.plan.context_pixels)
        || !(16..=128).contains(&result.plan.context_pixels)
    {
        return Err("la marge du résultat d’audition est invalide".into());
    }
    let (source_width, source_height) = sips_image_dimensions(source)?;
    let plan_dimensions = (result.plan.source_width, result.plan.source_height);
    if (plan_dimensions != (source_width, source_height)
        && plan_dimensions != (source_height, source_width))
        || result.plan.source_sha256 != sha256_file(source, "source de l’audition")?
    {
        return Err("la source du résultat d’audition a changé".into());
    }
    let crop_right = result
        .plan
        .crop
        .x
        .checked_add(result.plan.crop.width)
        .ok_or_else(|| "géométrie de crop hors limites".to_string())?;
    let crop_bottom = result
        .plan
        .crop
        .y
        .checked_add(result.plan.crop.height)
        .ok_or_else(|| "géométrie de crop hors limites".to_string())?;
    let roi_right = result
        .plan
        .roi
        .x
        .checked_add(result.plan.roi.width)
        .ok_or_else(|| "géométrie de zone hors limites".to_string())?;
    let roi_bottom = result
        .plan
        .roi
        .y
        .checked_add(result.plan.roi.height)
        .ok_or_else(|| "géométrie de zone hors limites".to_string())?;
    if result.plan.crop.x > result.plan.roi.x
        || result.plan.crop.y > result.plan.roi.y
        || crop_right < roi_right
        || crop_bottom < roi_bottom
        || crop_right > result.plan.source_width
        || crop_bottom > result.plan.source_height
        || result.plan.source_width == 0
        || result.plan.source_height == 0
        || result.plan.source_width > 100_000
        || result.plan.source_height > 100_000
    {
        return Err("la géométrie du résultat d’audition est invalide".into());
    }
    let expected_output = AuditionPixelRect {
        x: (result.plan.roi.x - result.plan.crop.x) * u32::from(result.plan.scale),
        y: (result.plan.roi.y - result.plan.crop.y) * u32::from(result.plan.scale),
        width: result.plan.roi.width * u32::from(result.plan.scale),
        height: result.plan.roi.height * u32::from(result.plan.scale),
    };
    if result.plan.output_roi != expected_output {
        return Err("la géométrie du résultat d’audition est invalide".into());
    }

    let evidence_root = cache_root
        .join("auditions-v1")
        .canonicalize()
        .map_err(|error| format!("racine de preuve d’audition inaccessible : {error}"))?;
    let workspace = Path::new(&result.audition_directory)
        .canonicalize()
        .map_err(|error| format!("preuve d’audition inaccessible : {error}"))?;
    if workspace.parent() != Some(evidence_root.as_path())
        || workspace.file_name().and_then(|value| value.to_str())
            != Some(result.plan.plan_sha256.as_str())
    {
        return Err("la preuve d’audition sort du cache local autorisé".into());
    }
    let stored: AuditionResponse = read_json_file(&workspace.join("audition.json"), "audition")?;
    if stored != result {
        return Err("la réponse d’audition contredit sa preuve locale".into());
    }
    let crop = Path::new(&result.crop.path)
        .canonicalize()
        .map_err(|error| format!("crop d’audition inaccessible : {error}"))?;
    if crop.parent() != Some(workspace.as_path())
        || crop.file_name().and_then(|value| value.to_str()) != Some("crop.png")
        || !is_sha256(&result.crop.crop_sha256)
        || result.crop.crop_sha256 != sha256_file(&crop, "crop d’audition")?
        || (result.crop.width, result.crop.height)
            != (result.plan.crop.width, result.plan.crop.height)
        || sips_image_dimensions(&crop)? != (result.crop.width, result.crop.height)
    {
        return Err("le crop d’audition ne correspond pas à sa preuve".into());
    }
    let source_roi = Path::new(&result.crop.source_roi_path)
        .canonicalize()
        .map_err(|error| format!("zone source d’audition inaccessible : {error}"))?;
    if source_roi.parent() != Some(workspace.as_path())
        || source_roi.file_name().and_then(|value| value.to_str()) != Some("source-roi.png")
        || !is_sha256(&result.crop.source_roi_sha256)
        || result.crop.source_roi_sha256 != sha256_file(&source_roi, "zone source d’audition")?
        || sips_image_dimensions(&source_roi)? != (result.plan.roi.width, result.plan.roi.height)
    {
        return Err("la zone source d’audition ne correspond pas à sa preuve".into());
    }

    if !(2..=4).contains(&result.candidates.len())
        || result.candidates.len() != request.candidates.len()
        || result.plan.candidates.len() != request.candidates.len()
    {
        return Err("le résultat d’audition ne contient pas les candidats demandés".into());
    }
    let mut succeeded = 0_usize;
    for (index, ((candidate, planned), requested)) in result
        .candidates
        .iter()
        .zip(&result.plan.candidates)
        .zip(&request.candidates)
        .enumerate()
    {
        let expected_id = format!("candidate-{}", index + 1);
        let (expected_model, _, _, _, _) = audition_profile(&requested.profile, &requested.domain)?;
        if candidate.candidate_id != expected_id
            || planned.candidate_id != expected_id
            || candidate.label != requested.label
            || planned.label != requested.label
            || candidate.model_id != expected_model
            || planned.model_id != expected_model
            || planned.seed != Some(42)
            || candidate.recipe_sha256 != planned.recipe_sha256
            || candidate.treatment_sha256 != planned.treatment_sha256
            || candidate.plan_sha256 != result.plan.plan_sha256
            || !is_sha256(&candidate.recipe_sha256)
            || !is_sha256(&candidate.treatment_sha256)
        {
            return Err("l’identité d’un candidat d’audition est invalide".into());
        }
        match candidate.status.as_str() {
            "succeeded" => {
                succeeded += 1;
                let cache_key = candidate
                    .cache_key
                    .as_deref()
                    .filter(|value| is_sha256(value))
                    .ok_or_else(|| "clé de cache d’audition invalide".to_string())?;
                let output = Path::new(
                    candidate
                        .output_path
                        .as_deref()
                        .ok_or_else(|| "sortie d’audition absente".to_string())?,
                )
                .canonicalize()
                .map_err(|error| format!("sortie d’audition inaccessible : {error}"))?;
                let candidate_root = output
                    .parent()
                    .ok_or_else(|| "dossier de sortie d’audition absent".to_string())?;
                if output.file_name().and_then(|value| value.to_str()) != Some("output.png")
                    || candidate_root.file_name().and_then(|value| value.to_str())
                        != Some(cache_key)
                    || !candidate_root.starts_with(&workspace)
                    || candidate.output_width != Some(result.plan.output_roi.width)
                    || candidate.output_height != Some(result.plan.output_roi.height)
                    || sips_image_dimensions(&output)?
                        != (result.plan.output_roi.width, result.plan.output_roi.height)
                    || candidate.output_sha256.as_deref()
                        != Some(sha256_file(&output, "sortie d’audition")?.as_str())
                    || candidate.runtime.as_ref().is_none_or(|runtime| {
                        runtime.runtime_id.is_empty()
                            || runtime.provider.is_empty()
                            || runtime.device.is_empty()
                            || runtime.dtype.is_empty()
                            || !is_sha256(&runtime.fingerprint_sha256)
                    })
                    || candidate.reproducibility_status.is_none()
                    || candidate.error.is_some()
                {
                    return Err("la sortie d’un candidat d’audition est invalide".into());
                }
                let run_directory = Path::new(
                    candidate
                        .run_directory
                        .as_deref()
                        .ok_or_else(|| "preuve de candidat absente".to_string())?,
                )
                .canonicalize()
                .map_err(|error| format!("preuve de candidat inaccessible : {error}"))?;
                if !run_directory.starts_with(candidate_root) {
                    return Err("la preuve d’un candidat sort du cache autorisé".into());
                }
            }
            "failed"
                if candidate.output_path.is_none()
                    && candidate.output_sha256.is_none()
                    && candidate.cache_key.is_none()
                    && candidate.run_directory.is_none()
                    && candidate.runtime.is_none()
                    && candidate
                        .error
                        .as_ref()
                        .is_some_and(|value| !value.is_empty()) => {}
            _ => return Err("l’état d’un candidat d’audition est invalide".into()),
        }
    }
    let expected_status = if succeeded == result.candidates.len() {
        "succeeded"
    } else if succeeded > 0 {
        "partial"
    } else {
        "failed"
    };
    if result.status != expected_status {
        return Err("le statut d’audition contredit ses candidats".into());
    }
    Ok(result)
}

fn run_audition_blocking(
    request: AuditionRequest,
    cache_root: PathBuf,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: UpscaleTasks,
    controller: DesktopController,
    _task_guard: UpscaleTaskGuard,
) -> Result<AuditionResponse, String> {
    if !matches!(request.scale, 2 | 4) {
        return Err("l’audition accepte uniquement 2× ou 4×".into());
    }
    if !(32..=1024).contains(&request.roi.width)
        || !(32..=1024).contains(&request.roi.height)
        || request
            .context_pixels
            .is_some_and(|value| !(16..=128).contains(&value))
        || !(2..=4).contains(&request.candidates.len())
    {
        return Err("la zone ou le nombre de candidats d’audition est hors limites".into());
    }
    let profiles = request
        .candidates
        .iter()
        .map(|candidate| candidate.profile.as_str())
        .collect::<HashSet<_>>();
    if profiles.len() != request.candidates.len() {
        return Err("chaque candidat d’audition doit utiliser un profil distinct".into());
    }
    let labels = request
        .candidates
        .iter()
        .map(|candidate| candidate.label.as_str())
        .collect::<HashSet<_>>();
    if labels.len() != request.candidates.len() {
        return Err("chaque candidat d’audition doit porter un nom distinct".into());
    }
    let (source, _, _) = canonical_image(&request.input_path)?;
    let (source_width, source_height) = sips_image_dimensions(&source)?;
    let fits_dimensions = |width: u32, height: u32| {
        request.roi.x.saturating_add(request.roi.width) <= width
            && request.roi.y.saturating_add(request.roi.height) <= height
    };
    if !fits_dimensions(source_width, source_height)
        && !fits_dimensions(source_height, source_width)
    {
        return Err("la zone d’audition dépasse l’image source".into());
    }
    let source_value = source
        .to_str()
        .ok_or_else(|| "chemin source non UTF-8".to_string())?;
    let cache_value = cache_root
        .to_str()
        .ok_or_else(|| "chemin de cache non UTF-8".to_string())?;
    let (interpreter, _) = resolve_runtime()?;
    let needs_mflux = request
        .candidates
        .iter()
        .any(|candidate| candidate.profile == "seedvr2-balanced");
    let environment = if needs_mflux {
        let runtime = probe_mflux_runtime(&interpreter)?;
        let mut values = mflux_parent_environment(&runtime.interpreter);
        values.push((
            OsString::from("RASTER_UPSCALE_MFLUX_MODEL_PATH"),
            runtime.model_root.as_os_str().to_owned(),
        ));
        values
    } else {
        Vec::new()
    };
    let mut arguments = vec![
        "audition".into(),
        "run".into(),
        source_value.into(),
        "--cache-root".into(),
        cache_value.into(),
        "--scale".into(),
        request.scale.to_string(),
        "--roi".into(),
        format!(
            "{},{},{},{}",
            request.roi.x, request.roi.y, request.roi.width, request.roi.height
        ),
    ];
    if let Some(context_pixels) = request.context_pixels {
        arguments.push("--context-pixels".into());
        arguments.push(context_pixels.to_string());
    }
    for (index, candidate) in request.candidates.iter().enumerate() {
        if candidate.label.trim() != candidate.label
            || candidate.label.is_empty()
            || candidate.label.chars().count() > 40
            || candidate.label.chars().any(char::is_control)
        {
            return Err("le nom d’un candidat d’audition est invalide".into());
        }
        let (model, intent, device, dtype, parameters) =
            audition_profile(&candidate.profile, &candidate.domain)?;
        let specification = serde_json::json!({
            "candidate_id": format!("candidate-{}", index + 1),
            "label": candidate.label,
            "model_id": model,
            "intent": intent,
            "domain": candidate.domain,
            "device": device,
            "dtype": dtype,
            "seed": 42,
            "parameters": parameters,
            "model_path": null
        });
        arguments.push("--candidate".into());
        arguments.push(
            serde_json::to_string(&specification)
                .map_err(|error| format!("candidat d’audition invalide : {error}"))?,
        );
    }
    arguments.extend(["--json".into(), "--progress".into(), "jsonl".into()]);
    let output = run_python_streaming(
        &controller,
        &interpreter,
        "audition.run",
        &arguments,
        &environment,
        &operation_id,
        on_event,
        &tasks,
    )?;
    let envelope: MachineEnvelope<AuditionResponse> = parse_machine_envelope(&output)?;
    if !matches!(envelope.status.as_str(), "succeeded" | "partial") {
        let error = envelope
            .error
            .ok_or_else(|| "échec d’audition sans erreur structurée".to_string())?;
        return Err(format!("{} : {}", error.code, error.message));
    }
    let result = envelope
        .result
        .ok_or_else(|| "résultat d’audition absent".to_string())?;
    let valid_exit =
        output.status.success() || (result.status == "failed" && output.status.code() == Some(1));
    if !valid_exit {
        return Err("le processus d’audition a renvoyé un état incohérent".into());
    }
    validate_audition_result(result, &request, &source, &cache_root)
}

struct SingleUpscaleExecution {
    arguments: Vec<String>,
    interpreter: Interpreter,
    environment: Vec<(OsString, OsString)>,
    input_path: PathBuf,
    output_root: PathBuf,
    evidence_root: PathBuf,
    output_format: String,
    bit_depth: u8,
    geometry: crate::output_geometry::OutputGeometry,
}

fn batch_geometry(batch: &BatchRecord) -> Result<crate::output_geometry::OutputGeometry, String> {
    use crate::output_geometry::OutputGeometry;
    let geometry = match &batch.geometry_request {
        Some(value) => OutputGeometry::from_core(value.clone())?,
        None => {
            OutputGeometry::from_core(serde_json::json!({"mode": "scale", "scale": batch.scale}))?
        }
    };
    if geometry.scale().map(f64::from) != batch.scale {
        return Err("le facteur historique contredit la géométrie de la preuve".into());
    }
    Ok(geometry)
}

#[derive(Debug, Deserialize, Serialize)]
pub struct OutputPlanCheck {
    code: String,
    status: String,
    detail: String,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct PlannedOutputGeometry {
    source_width: u32,
    source_height: u32,
    target_width: u32,
    target_height: u32,
    effective_scale_x: f64,
    effective_scale_y: f64,
    aspect_ratio_changed: bool,
    actual_megapixels: f64,
    requested: serde_json::Value,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleOutputPlan {
    plan_hash: String,
    can_execute: bool,
    output_path: String,
    conflict_action: String,
    geometry: PlannedOutputGeometry,
    checks: Vec<OutputPlanCheck>,
    #[serde(skip_serializing_if = "Option::is_none")]
    source_bit_depth: Option<u8>,
    #[serde(skip_serializing_if = "Option::is_none")]
    source_icc_profile_sha256: Option<String>,
}

#[derive(Deserialize)]
struct OutputPreflight {
    dry_run: bool,
    plan: OutputPreflightPlan,
}

#[derive(Deserialize)]
struct OutputPreflightPlan {
    command: String,
    plan_hash: String,
    can_execute: bool,
    intent: OutputPreflightIntent,
    checks: Vec<OutputPlanCheck>,
}

#[derive(Deserialize)]
struct OutputPreflightIntent {
    #[serde(default)]
    name_template: Option<String>,
    geometry_request: serde_json::Value,
    inputs: Vec<OutputPreflightInput>,
    output_directory: String,
}

#[derive(Deserialize)]
struct OutputPreflightInput {
    source_path: String,
    source_sha256: String,
    destination: String,
    conflict_action: String,
    geometry: PlannedOutputGeometry,
    #[serde(default)]
    source_bit_depth: Option<u8>,
    #[serde(default)]
    source_icc_profile_sha256: Option<String>,
}

fn preview_upscale_blocking(
    request: UpscaleRequest,
    cancellation: Option<(&UpscaleTasks, &str)>,
) -> Result<UpscaleOutputPlan, String> {
    use crate::output_geometry::OutputGeometry;
    let execution = build_single_upscale_execution(&request)?;
    let mut arguments = execution.arguments;
    arguments.insert(arguments.len() - 3, "--dry-run".into());
    // The read-only preflight has no worker to interrupt. Keep its child bounded and
    // poll the operation flag; never signal a PID after the child has been reaped.
    let mut command = Command::new(&execution.interpreter.program);
    command
        .args(["-m", "raster_upscale"])
        .args(&arguments)
        .current_dir(interpreter_working_directory(&execution.interpreter))
        .env("PYTHONUTF8", "1")
        .envs(execution.environment.iter().cloned());
    let output = run_command_with_timeout_and_cancel(
        &mut command,
        RUNTIME_PROBE_TIMEOUT,
        "du plan de sortie",
        cancellation,
    )?;
    let envelope: MachineEnvelope<OutputPreflight> = parse_machine_envelope(&output)?;
    let preflight = envelope.result.ok_or_else(|| {
        envelope.error.map_or_else(
            || "prévisualisation locale absente ; vérifie le runtime installé".into(),
            |error| format!("{} : {}", error.code, error.message),
        )
    })?;
    let plan = preflight.plan;
    if !preflight.dry_run
        || plan.command != "batch.run"
        || !is_sha256(&plan.plan_hash)
        || plan.intent.inputs.len() != 1
        || plan.intent.name_template != request.name_template
        || Path::new(&plan.intent.output_directory) != execution.output_root
        || OutputGeometry::from_core(plan.intent.geometry_request)? != execution.geometry
        || plan.can_execute != output.status.success()
    {
        return Err("le plan local contredit la demande de sortie".into());
    }
    let input = plan
        .intent
        .inputs
        .into_iter()
        .next()
        .ok_or("image absente du plan")?;
    let geometry = &input.geometry;
    if Path::new(&input.source_path) != execution.input_path
        || input.source_sha256 != sha256_file(&execution.input_path, "source du plan")?
        || Path::new(&input.destination).parent() != Some(execution.output_root.as_path())
        || !matches!(input.conflict_action.as_str(), "use" | "rename")
        || [
            geometry.source_width,
            geometry.source_height,
            geometry.target_width,
            geometry.target_height,
        ]
        .contains(&0)
        || [
            geometry.effective_scale_x,
            geometry.effective_scale_y,
            geometry.actual_megapixels,
        ]
        .iter()
        .any(|value| !value.is_finite() || *value <= 0.0)
        || OutputGeometry::from_core(geometry.requested.clone())? != execution.geometry
    {
        return Err("dimensions ou source incohérentes dans la prévisualisation".into());
    }
    Ok(UpscaleOutputPlan {
        plan_hash: plan.plan_hash,
        can_execute: plan.can_execute,
        output_path: input.destination,
        conflict_action: input.conflict_action,
        geometry: input.geometry,
        checks: plan.checks,
        source_bit_depth: input.source_bit_depth,
        source_icc_profile_sha256: input.source_icc_profile_sha256,
    })
}

#[tauri::command]
pub async fn preview_upscale(
    request: UpscaleRequest,
    operation_id: String,
    tasks: State<'_, UpscaleTasks>,
) -> Result<UpscaleOutputPlan, String> {
    let tasks = tasks.inner().clone();
    let guard = tasks.reserve(&operation_id)?;
    tauri::async_runtime::spawn_blocking(move || {
        let _guard = guard;
        preview_upscale_blocking(request, Some((&tasks, &operation_id)))
    })
    .await
    .map_err(|error| format!("vérification de sortie interrompue : {error}"))?
}

fn build_single_upscale_execution(
    request: &UpscaleRequest,
) -> Result<SingleUpscaleExecution, String> {
    use crate::output_geometry::OutputGeometry;
    let geometry = match (&request.geometry, request.scale) {
        (Some(geometry), None) => geometry.clone(),
        (None, Some(scale)) => OutputGeometry::Scale { scale },
        _ => return Err("choisis une seule cible de dimensions".into()),
    };
    geometry.validate()?;
    if request
        .expected_plan_hash
        .as_ref()
        .is_some_and(|value| !is_sha256(value))
    {
        return Err("empreinte du plan de sortie invalide".into());
    }
    let (input_path, extension, _) = canonical_image(&request.input_path)?;
    let output_root = canonical_output_root(&request.output_root)?;
    let output_format = validated_output_format(&request.output_format)?;
    let evidence_root = output_root.join(".raster-upscale-evidence");
    if let Ok(metadata) = fs::symlink_metadata(&evidence_root) {
        if metadata.file_type().is_symlink() {
            return Err("le dossier de preuve ne peut pas être un lien symbolique".into());
        }
        if !metadata.is_dir() {
            return Err(".raster-upscale-evidence existe mais n’est pas un dossier".into());
        }
    }
    let precision = crate::image_header::inspect_source_precision(&input_path, &extension).ok();
    let source_bit_depth = precision.as_ref().map(|value| value.bit_depth).unwrap_or(8);
    if source_bit_depth == 16 {
        if request.engine_id != LANCZOS_ENGINE_ID {
            return Err("SeedVR2 refuse les sources 16 bits ; choisis Lanczos fidèle.".into());
        }
        if !matches!(output_format.as_str(), "png" | "tiff") {
            return Err("Le master 16 bits n’admet que PNG et TIFF.".into());
        }
        if matches!(
            geometry,
            crate::output_geometry::OutputGeometry::Physical { .. }
        ) {
            return Err("Le master 16 bits n’admet pas de dimensions physiques / PPI.".into());
        }
        if precision
            .as_ref()
            .is_some_and(|value| !value.native16_admissible)
        {
            return Err(precision
                .as_ref()
                .and_then(|value| value.native16_unavailable_reason)
                .unwrap_or("cette source 16 bits n’est pas admise")
                .into());
        }
    }
    let bit_depth = if precision
        .as_ref()
        .is_some_and(|value| value.native16_admissible)
    {
        16u8
    } else {
        8u8
    };
    let domain = validated_recipe_domain(&request.engine_id, &request.domain)?;
    let (model, intent, profile_parameters) =
        recipe_execution_contract(&request.treatment_profile, &domain)?;
    if request.engine_id != model {
        return Err("le moteur et le profil de traitement ne concordent pas".into());
    }
    let parameters = profile_parameters
        .into_iter()
        .map(str::to_string)
        .collect::<Vec<_>>();
    let (interpreter, _) = resolve_runtime()?;
    let input = input_path
        .to_str()
        .ok_or_else(|| "chemin source non UTF-8".to_string())?;
    let destination = output_root
        .to_str()
        .ok_or_else(|| "chemin de destination non UTF-8".to_string())?;
    let evidence = evidence_root
        .to_str()
        .ok_or_else(|| "chemin de preuve non UTF-8".to_string())?;
    let name_suffix = geometry.scale().map_or_else(
        || "--name-suffix=-upscaled".into(),
        |scale| format!("--name-suffix=-upscaled-{scale}x"),
    );
    let (device, dtype, environment) = match request.engine_id.as_str() {
        LANCZOS_ENGINE_ID => ("cpu", "uint8", Vec::<(OsString, OsString)>::new()),
        MFLUX_ENGINE_ID => {
            let runtime = probe_mflux_runtime(&interpreter)?;
            let mut environment = mflux_parent_environment(&runtime.interpreter);
            environment.push((
                OsString::from("RASTER_UPSCALE_MFLUX_MODEL_PATH"),
                runtime.model_root.as_os_str().to_owned(),
            ));
            ("mlx", "fp16", environment)
        }
        _ => {
            return Err("le moteur doit être Lanczos fidèle ou SeedVR2/MLX expérimental".into());
        }
    };
    let mut arguments = vec![
        "batch".to_string(),
        "run".to_string(),
        input.to_string(),
        "--model".to_string(),
        model.to_string(),
        "--intent".to_string(),
        intent.to_string(),
        "--domain".to_string(),
        domain,
        "--output-root".to_string(),
        evidence.to_string(),
        "--output-dir".to_string(),
        destination.to_string(),
        "--device".to_string(),
        device.to_string(),
        "--dtype".to_string(),
        dtype.to_string(),
    ];
    arguments.extend(geometry.arguments()?);
    if let Some(template) = &request.name_template {
        if template.is_empty() || template.len() > 200 || template.starts_with("--") {
            return Err("règle de nommage invalide (1 à 200 octets)".into());
        }
        arguments.extend(["--name-template".into(), template.clone()]);
    }
    if let Some(hash) = &request.expected_plan_hash {
        arguments.extend(["--expected-plan-hash".into(), hash.clone()]);
    }
    for parameter in parameters {
        arguments.push("--param".into());
        arguments.push(parameter);
    }
    arguments.extend([
        name_suffix,
        "--output-format".into(),
        output_format.clone(),
        "--on-conflict".into(),
        "rename".into(),
        "--json".into(),
        "--progress".into(),
        "jsonl".into(),
    ]);
    if bit_depth == 16 {
        let json_at = arguments.len() - 3;
        arguments.splice(json_at..json_at, ["--bit-depth".into(), "16".into()]);
    }
    Ok(SingleUpscaleExecution {
        arguments,
        interpreter,
        environment,
        input_path,
        output_root,
        evidence_root,
        output_format,
        bit_depth,
        geometry,
    })
}

fn run_upscale_blocking(
    request: UpscaleRequest,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: UpscaleTasks,
    controller: DesktopController,
    _task_guard: UpscaleTaskGuard,
) -> Result<UpscaleResponse, String> {
    let SingleUpscaleExecution {
        arguments,
        interpreter,
        environment,
        input_path: _,
        output_root,
        evidence_root,
        output_format,
        bit_depth,
        geometry,
    } = build_single_upscale_execution(&request)?;
    if (geometry.scale().is_none() || request.name_template.is_some())
        && request.expected_plan_hash.is_none()
    {
        return Err("vérifie les dimensions de sortie avant de lancer le traitement".into());
    }
    let output = run_python_streaming(
        &controller,
        &interpreter,
        "batch.run",
        &arguments,
        &environment,
        &operation_id,
        on_event,
        &tasks,
    )?;
    let envelope: MachineEnvelope<BatchRunResult> = parse_machine_envelope(&output)?;
    if envelope.status != "succeeded" || !output.status.success() {
        if let Some(error) = envelope.error {
            return Err(format!("{} : {}", error.code, error.message));
        }
        let stderr = bounded_text(&output.stderr);
        return Err(if stderr.is_empty() {
            "le traitement local a échoué sans détail".into()
        } else {
            stderr
        });
    }
    let result = envelope
        .result
        .ok_or_else(|| "résultat absent de la réponse locale".to_string())?;
    if result.succeeded != 1 || result.failed != 0 || result.outputs.len() != 1 {
        return Err(format!(
            "résultat de livraison inattendu pour {} : {} réussite(s), {} échec(s)",
            result.batch_id, result.succeeded, result.failed
        ));
    }
    if result.delivery_spec.format != output_format {
        return Err("le format livré diffère du format demandé".into());
    }
    if result.delivery_spec.bit_depth.unwrap_or(8) != bit_depth {
        return Err("la profondeur livrée diffère de la profondeur demandée".into());
    }

    let canonical_evidence_root = evidence_root
        .canonicalize()
        .map_err(|error| format!("dossier de preuve inaccessible : {error}"))?;
    require_path_below(
        &canonical_evidence_root,
        &output_root,
        "le dossier de preuve",
    )?;
    let batch_directory = Path::new(&result.batch_directory)
        .canonicalize()
        .map_err(|error| format!("preuve annoncée mais inaccessible : {error}"))?;
    require_path_below(
        &batch_directory,
        &canonical_evidence_root,
        "la session de preuve",
    )?;
    let batch: BatchRecord = read_json_file(&batch_directory.join("batch.json"), "preuve batch")?;
    if batch_geometry(&batch)? != geometry
        || batch.name_template != request.name_template
        || request.expected_plan_hash.as_ref().is_some_and(|hash| {
            result.plan_hash.as_ref() != Some(hash) || batch.plan_hash.as_ref() != Some(hash)
        })
    {
        return Err("la géométrie ou l’empreinte livrée contredit le plan confirmé".into());
    }
    if batch.items.len() != 1 {
        return Err("la preuve batch ne contient pas exactement une image".into());
    }
    let item = batch
        .items
        .into_iter()
        .next()
        .ok_or_else(|| "preuve de livraison absente".to_string())?;
    let delivery = item
        .delivery
        .ok_or_else(|| "contrat de livraison absent de la preuve".to_string())?;
    if delivery.format != output_format {
        return Err("la preuve de livraison contredit le format demandé".into());
    }
    if (delivery.width, delivery.height) != (item.input.target_width, item.input.target_height) {
        return Err("la livraison contredit les dimensions planifiées".into());
    }

    let announced_output = result
        .outputs
        .first()
        .ok_or_else(|| "sortie absente de la réponse locale".to_string())?;
    let output_path = Path::new(announced_output)
        .canonicalize()
        .map_err(|error| format!("sortie annoncée mais inaccessible : {error}"))?;
    require_path_below(&output_path, &output_root, "la sortie")?;
    image_extension(&output_path)?;
    let delivered_output = item
        .delivered_output
        .as_deref()
        .ok_or_else(|| "chemin livré absent de la preuve".to_string())?;
    let delivered_output = Path::new(delivered_output)
        .canonicalize()
        .map_err(|error| format!("sortie prouvée mais inaccessible : {error}"))?;
    let delivery_path = Path::new(&delivery.path)
        .canonicalize()
        .map_err(|error| format!("artefact livré mais inaccessible : {error}"))?;
    if output_path != delivered_output || output_path != delivery_path {
        return Err("les chemins de sortie et de preuve ne concordent pas".into());
    }

    let run_relative = item
        .run_directory
        .as_deref()
        .ok_or_else(|| "dossier du run absent de la preuve".to_string())?;
    let run_directory = batch_directory
        .join(run_relative)
        .canonicalize()
        .map_err(|error| format!("run prouvé mais inaccessible : {error}"))?;
    require_path_below(&run_directory, &batch_directory, "le run")?;
    let run_evidence: RunEvidence =
        read_json_file(&run_directory.join("run.json"), "preuve du run")?;

    let job_journal = Path::new(&result.job_journal)
        .canonicalize()
        .map_err(|error| format!("journal annoncé mais inaccessible : {error}"))?;
    require_path_below(&job_journal, &batch_directory, "le journal")?;

    let recipe_intent = batch
        .model_session
        .recipe
        .as_ref()
        .map(|recipe| recipe.intent.clone());
    let recipe_domain = batch
        .model_session
        .recipe
        .as_ref()
        .map(|recipe| recipe.domain.clone());
    let batch_runtime = batch
        .model_session
        .runtime
        .ok_or_else(|| "preuve runtime absente du batch".to_string())?;
    let resolved = batch_runtime.resolved;
    let runtime = UpscaleRuntime {
        status: batch_runtime.status,
        runtime_id: resolved.as_ref().and_then(|value| value.runtime_id.clone()),
        framework: resolved.as_ref().and_then(|value| value.framework.clone()),
        provider: resolved.as_ref().and_then(|value| value.provider.clone()),
        device: resolved.as_ref().and_then(|value| value.device.clone()),
        dtype: resolved.as_ref().and_then(|value| value.dtype.clone()),
    };
    let output_size_bytes = fs::metadata(&output_path)
        .map_err(|error| format!("taille de sortie inaccessible : {error}"))?
        .len();
    let faithful_intermediate = verified_faithful_intermediate(
        recipe_intent.as_deref(),
        &run_directory,
        &output_path,
        delivery.width,
        delivery.height,
        &run_evidence,
    );
    Ok(UpscaleResponse {
        name_template: batch.name_template,
        run_id: item
            .run_id
            .ok_or_else(|| "identifiant du run absent de la preuve".to_string())?,
        run_directory: batch_directory.display().to_string(),
        output_path: output_path.display().to_string(),
        job_journal: job_journal.display().to_string(),
        status: "succeeded".into(),
        scale: geometry.scale(),
        geometry,
        duration_ms: duration_ms_from_run(&run_evidence),
        reproducibility_status: batch
            .model_session
            .reproducibility_status
            .ok_or_else(|| "statut de reproductibilité absent du batch".to_string())?,
        quality_metrics: scalar_quality_metrics(&run_evidence.quality_metrics),
        runtime,
        output_format,
        output_width: delivery.width,
        output_height: delivery.height,
        output_size_bytes,
        conflict_action: item.input.conflict_action,
        delivery_verification_status: delivery.verification_status.clone(),
        engine_id: request.engine_id,
        intent: recipe_intent.clone(),
        domain: recipe_domain,
        output_bit_depth: bit_depth,
        faithful_intermediate,
        recipe_hash: recipe_hash_from_evidence(&run_evidence),
        output_sha256: verified_sha256(&delivery.sha256),
        invention_allowed: invention_allowed_from_evidence(recipe_intent.as_deref(), &run_evidence),
        audition_lab: verified_audition_lab_evidence(&run_directory),
        difficulty_map: verified_difficulty_map(&run_directory, &run_evidence),
        tile_seams: verified_tile_seams(&run_evidence, delivery.width, delivery.height),
        created_file_facts: created_file_facts(&delivery),
    })
}

fn build_upscale_inspection(path: &str) -> Result<UpscaleInspection, String> {
    let (batch_directory, batch, job) = canonical_batch_directory(path)?;
    if batch.items.len() != 1 {
        return Err("la preuve doit contenir exactement une image pour être restaurée".into());
    }
    if !matches!(job.state.as_str(), "succeeded" | "partial") {
        return Err("la preuve ne décrit pas un traitement terminé".into());
    }

    let output_root = Path::new(&batch.output_directory)
        .canonicalize()
        .map_err(|error| format!("destination du run inaccessible : {error}"))?;
    let geometry = batch_geometry(&batch)?;
    let output_format = validated_output_format(&batch.delivery_spec.format)?;
    let recipe = batch
        .model_session
        .recipe
        .as_ref()
        .ok_or_else(|| "recette absente de la preuve".to_string())?;
    validated_recipe_domain(&batch.model_id, &recipe.domain)?;
    let runtime_record = batch
        .model_session
        .runtime
        .as_ref()
        .ok_or_else(|| "preuve runtime absente du run".to_string())?;
    let resolved = runtime_record.resolved.as_ref();
    let runtime = UpscaleRuntime {
        status: runtime_record.status.clone(),
        runtime_id: resolved.and_then(|value| value.runtime_id.clone()),
        framework: resolved.and_then(|value| value.framework.clone()),
        provider: resolved.and_then(|value| value.provider.clone()),
        device: resolved.and_then(|value| value.device.clone()),
        dtype: resolved.and_then(|value| value.dtype.clone()),
    };

    let item = batch
        .items
        .into_iter()
        .next()
        .ok_or_else(|| "preuve du run absente".to_string())?;
    if item.status != "succeeded" {
        return Err("le run n’a pas de sortie réussie à restaurer".into());
    }
    let run_id = item
        .run_id
        .ok_or_else(|| "identifiant du run absent de la preuve".to_string())?;
    let run_relative = item
        .run_directory
        .as_deref()
        .ok_or_else(|| "dossier du run absent de la preuve".to_string())?;
    let run_directory = batch_directory
        .join(run_relative)
        .canonicalize()
        .map_err(|error| format!("run prouvé mais inaccessible : {error}"))?;
    require_path_below(&run_directory, &batch_directory, "le run")?;
    let run_evidence: RunEvidence =
        read_json_file(&run_directory.join("run.json"), "preuve du run")?;
    if run_evidence.run_id != run_id {
        return Err("l’identifiant du run contredit sa preuve".into());
    }

    let delivery = item
        .delivery
        .ok_or_else(|| "contrat de livraison absent de la preuve".to_string())?;
    if delivery.format != output_format {
        return Err("la preuve de livraison contredit le format du run".into());
    }
    let delivered_output = item
        .delivered_output
        .as_deref()
        .ok_or_else(|| "chemin livré absent de la preuve".to_string())?;
    let output_path = Path::new(delivered_output)
        .canonicalize()
        .map_err(|error| format!("sortie prouvée mais inaccessible : {error}"))?;
    require_path_below(&output_path, &output_root, "la sortie")?;
    image_extension(&output_path)?;
    let delivery_path = Path::new(&delivery.path)
        .canonicalize()
        .map_err(|error| format!("artefact livré mais inaccessible : {error}"))?;
    if output_path != delivery_path {
        return Err("la sortie et sa preuve de livraison ne concordent pas".into());
    }
    let delivered_output_sha256 = item
        .delivered_output_sha256
        .as_deref()
        .ok_or_else(|| "empreinte de sortie absente de la preuve".to_string())?;
    let actual_output_sha256 = sha256_file(&output_path, "sortie prouvée")?;
    if actual_output_sha256 != delivered_output_sha256 || actual_output_sha256 != delivery.sha256 {
        return Err("la sortie locale ne correspond plus à son empreinte de preuve".into());
    }

    let (source_path, extension, source_metadata) = canonical_image(&item.input.source_path)?;
    if sha256_file(&source_path, "source prouvée")? != item.input.source_sha256 {
        return Err("la source locale ne correspond plus à son empreinte de preuve".into());
    }
    let source_file_name = source_path
        .file_name()
        .and_then(|value| value.to_str())
        .ok_or_else(|| "nom de source non UTF-8".to_string())?
        .to_string();
    let job_journal = batch_directory
        .join("job.json")
        .canonicalize()
        .map_err(|error| format!("journal du run inaccessible : {error}"))?;
    require_path_below(&job_journal, &batch_directory, "le journal")?;
    let output_size_bytes = fs::metadata(&output_path)
        .map_err(|error| format!("taille de sortie inaccessible : {error}"))?
        .len();
    let reproducibility_status = batch
        .model_session
        .reproducibility_status
        .ok_or_else(|| "statut de reproductibilité absent du run".to_string())?;

    Ok(UpscaleInspection {
        source: describe_prepared_image(
            source_path,
            source_file_name,
            extension,
            source_metadata.len(),
        ),
        output_root: output_root.display().to_string(),
        result: UpscaleResponse {
            name_template: batch.name_template,
            run_id,
            run_directory: batch_directory.display().to_string(),
            output_path: output_path.display().to_string(),
            job_journal: job_journal.display().to_string(),
            status: "succeeded".into(),
            scale: geometry.scale(),
            geometry,
            duration_ms: duration_ms_from_run(&run_evidence),
            reproducibility_status,
            quality_metrics: scalar_quality_metrics(&run_evidence.quality_metrics),
            runtime,
            output_format,
            output_width: delivery.width,
            output_height: delivery.height,
            output_size_bytes,
            conflict_action: item.input.conflict_action,
            delivery_verification_status: delivery.verification_status.clone(),
            engine_id: batch.model_id,
            intent: Some(recipe.intent.clone()),
            domain: Some(recipe.domain.clone()),
            output_bit_depth: batch.delivery_spec.bit_depth.unwrap_or(8),
            faithful_intermediate: verified_faithful_intermediate(
                Some(recipe.intent.as_str()),
                &run_directory,
                &output_path,
                delivery.width,
                delivery.height,
                &run_evidence,
            ),
            recipe_hash: recipe_hash_from_evidence(&run_evidence),
            output_sha256: verified_sha256(&actual_output_sha256),
            invention_allowed: invention_allowed_from_evidence(
                Some(recipe.intent.as_str()),
                &run_evidence,
            ),
            audition_lab: verified_audition_lab_evidence(&run_directory),
            difficulty_map: verified_difficulty_map(&run_directory, &run_evidence),
            tile_seams: verified_tile_seams(&run_evidence, delivery.width, delivery.height),
            created_file_facts: created_file_facts(&delivery),
        },
    })
}

fn latest_upscale_run_registry_root(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    app.path()
        .app_local_data_dir()
        .map_err(|error| format!("index local du dernier résultat indisponible : {error}"))
}

fn prepare_latest_upscale_run_registry(root: &Path) -> Result<PathBuf, String> {
    match fs::symlink_metadata(root) {
        Ok(metadata) if metadata.file_type().is_symlink() => {
            return Err("l’index du dernier résultat ne peut pas être un lien symbolique".into());
        }
        Ok(metadata) if !metadata.is_dir() => {
            return Err("l’index du dernier résultat n’est pas un dossier".into());
        }
        Ok(_) => {}
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => {
            fs::create_dir_all(root)
                .map_err(|error| format!("création de l’index local impossible : {error}"))?;
        }
        Err(error) => return Err(format!("index local inaccessible : {error}")),
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(root, fs::Permissions::from_mode(0o700))
            .map_err(|error| format!("permissions de l’index local invalides : {error}"))?;
    }
    root.canonicalize()
        .map_err(|error| format!("index local inaccessible : {error}"))
}

fn write_latest_upscale_run_pointer(root: &Path, run_directory: &Path) -> Result<(), String> {
    let (run_directory, _, _) = canonical_batch_directory(
        run_directory
            .to_str()
            .ok_or_else(|| "chemin du dernier résultat non UTF-8".to_string())?,
    )?;
    let root = prepare_latest_upscale_run_registry(root)?;
    let destination = root.join(LATEST_UPSCALE_RUN_POINTER_FILE);
    if let Ok(metadata) = fs::symlink_metadata(&destination) {
        if metadata.file_type().is_symlink() {
            return Err("l’index du dernier résultat refuse un lien symbolique".into());
        }
        if !metadata.is_file() {
            return Err("l’index du dernier résultat n’est pas un fichier".into());
        }
    }
    let updated_at_unix_ms = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_err(|_| "horloge locale invalide pour l’index du dernier résultat".to_string())?
        .as_millis();
    let pointer = LatestUpscaleRunPointer {
        schema_version: 1,
        run_directory: run_directory.display().to_string(),
        updated_at_unix_ms,
    };
    let mut bytes = serde_json::to_vec_pretty(&pointer)
        .map_err(|error| format!("index du dernier résultat invalide : {error}"))?;
    bytes.push(b'\n');
    if bytes.len() as u64 > MAX_LATEST_UPSCALE_RUN_POINTER_BYTES {
        return Err("l’index du dernier résultat dépasse 16 Ko".into());
    }

    let mut temporary = None;
    let mut temporary_file = None;
    for attempt in 0..100_u8 {
        let path = root.join(format!(
            ".latest-upscale-run-{}-{attempt}.tmp",
            std::process::id()
        ));
        match OpenOptions::new().write(true).create_new(true).open(&path) {
            Ok(file) => {
                temporary = Some(path);
                temporary_file = Some(file);
                break;
            }
            Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => continue,
            Err(error) => {
                return Err(format!(
                    "préparation de l’index du dernier résultat impossible : {error}"
                ));
            }
        }
    }
    let temporary = temporary
        .ok_or_else(|| "aucun nom temporaire d’index du dernier résultat disponible".to_string())?;
    let mut file = temporary_file
        .ok_or_else(|| "fichier temporaire de l’index du dernier résultat absent".to_string())?;
    if let Err(error) = file.write_all(&bytes).and_then(|_| file.sync_all()) {
        let _ = fs::remove_file(&temporary);
        return Err(format!(
            "écriture de l’index du dernier résultat interrompue : {error}"
        ));
    }
    drop(file);
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if let Err(error) = fs::set_permissions(&temporary, fs::Permissions::from_mode(0o600)) {
            let _ = fs::remove_file(&temporary);
            return Err(format!(
                "permissions de l’index du dernier résultat invalides : {error}"
            ));
        }
    }
    if let Err(error) = fs::rename(&temporary, &destination) {
        let _ = fs::remove_file(&temporary);
        return Err(format!(
            "publication de l’index du dernier résultat impossible : {error}"
        ));
    }
    fs::File::open(&root)
        .and_then(|directory| directory.sync_all())
        .map_err(|error| format!("synchronisation de l’index local impossible : {error}"))?;
    Ok(())
}

fn read_latest_upscale_run_pointer(root: &Path) -> Result<Option<LatestUpscaleRunPointer>, String> {
    match fs::symlink_metadata(root) {
        Ok(metadata) if metadata.file_type().is_symlink() => {
            return Err("l’index du dernier résultat ne peut pas être un lien symbolique".into());
        }
        Ok(metadata) if !metadata.is_dir() => {
            return Err("l’index du dernier résultat n’est pas un dossier".into());
        }
        Ok(_) => {}
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(error) => return Err(format!("index local inaccessible : {error}")),
    }
    let path = root.join(LATEST_UPSCALE_RUN_POINTER_FILE);
    let metadata = match fs::symlink_metadata(&path) {
        Ok(metadata) => metadata,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(error) => {
            return Err(format!(
                "raccourci du dernier résultat inaccessible : {error}"
            ));
        }
    };
    if metadata.file_type().is_symlink() {
        return Err("le raccourci du dernier résultat ne peut pas être un lien symbolique".into());
    }
    if !metadata.is_file() || metadata.len() > MAX_LATEST_UPSCALE_RUN_POINTER_BYTES {
        return Err("le raccourci du dernier résultat est invalide ou trop volumineux".into());
    }
    let bytes = fs::read(&path).map_err(|error| {
        format!("lecture du raccourci du dernier résultat impossible : {error}")
    })?;
    let pointer: LatestUpscaleRunPointer = serde_json::from_slice(&bytes)
        .map_err(|error| format!("raccourci du dernier résultat invalide : {error}"))?;
    if pointer.schema_version != 1
        || pointer.run_directory.trim().is_empty()
        || !Path::new(&pointer.run_directory).is_absolute()
    {
        return Err(
            "le raccourci du dernier résultat utilise un contrat non pris en charge".into(),
        );
    }
    Ok(Some(pointer))
}

fn discover_latest_upscale_run_at(
    root: &Path,
    legacy_candidate: Option<&str>,
) -> Result<Option<UpscaleInspection>, String> {
    let mut pointer_error = None;
    let pointer = match read_latest_upscale_run_pointer(root) {
        Ok(pointer) => pointer,
        Err(error) => {
            pointer_error = Some(error);
            None
        }
    };
    let mut candidates = Vec::with_capacity(2);
    if let Some(candidate) = legacy_candidate.filter(|value| !value.trim().is_empty()) {
        candidates.push(candidate.to_string());
    }
    if let Some(pointer) = pointer
        && !candidates.contains(&pointer.run_directory)
    {
        candidates.push(pointer.run_directory);
    }
    if candidates.is_empty() {
        return pointer_error.map_or(Ok(None), Err);
    }

    let mut last_error = pointer_error;
    for candidate in candidates {
        match build_upscale_inspection(&candidate) {
            Ok(inspection) => {
                let _ = write_latest_upscale_run_pointer(
                    root,
                    Path::new(&inspection.result.run_directory),
                );
                return Ok(Some(inspection));
            }
            Err(error) => last_error = Some(error),
        }
    }
    Err(format!(
        "Dernier résultat non restauré : {}",
        last_error.unwrap_or_else(|| "aucune preuve locale vérifiable".into())
    ))
}

fn forget_latest_upscale_run_at(root: &Path) -> Result<bool, String> {
    let path = root.join(LATEST_UPSCALE_RUN_POINTER_FILE);
    let metadata = match fs::symlink_metadata(&path) {
        Ok(metadata) => metadata,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(false),
        Err(error) => {
            return Err(format!(
                "raccourci du dernier résultat inaccessible : {error}"
            ));
        }
    };
    if metadata.file_type().is_symlink() || !metadata.is_file() {
        return Err("le raccourci du dernier résultat refuse une cible non régulière".into());
    }
    fs::remove_file(&path)
        .map_err(|error| format!("oubli du raccourci du dernier résultat impossible : {error}"))?;
    Ok(true)
}

fn effective_item_delivery_format<'a>(item: &'a BatchItemRecord, batch_format: &'a str) -> &'a str {
    item.execution
        .as_ref()
        .and_then(|execution| execution.delivery_spec.as_ref())
        .map(|spec| spec.format.as_str())
        .unwrap_or(batch_format)
}

fn effective_item_delivery_bit_depth(
    item: &BatchItemRecord,
    batch_bit_depth: Option<u8>,
) -> Option<u8> {
    item.execution
        .as_ref()
        .and_then(|execution| execution.delivery_spec.as_ref())
        .and_then(|spec| spec.bit_depth)
        .or(batch_bit_depth)
}

fn item_delivery_source(item: &BatchItemRecord) -> &'static str {
    match item
        .execution
        .as_ref()
        .and_then(|execution| execution.source.as_deref())
    {
        Some("override") => "override",
        Some(_) => "inherit",
        None => "inherited-batch",
    }
}

fn delivery_extension_matches(extension: &str, format: &str) -> bool {
    matches!(
        (format, extension),
        ("png", "png") | ("jpeg", "jpg" | "jpeg") | ("webp", "webp") | ("tiff", "tif" | "tiff")
    )
}

fn verify_succeeded_item_delivery(
    item: &BatchItemRecord,
    delivery: &BatchDelivery,
    canonical_output: &Path,
    expected_format: &str,
    expected_bit_depth: Option<u8>,
) -> Result<(), String> {
    let extension = image_extension(canonical_output)?;
    if delivery.format != expected_format
        || !delivery_extension_matches(&extension, expected_format)
    {
        return Err("la sortie et sa preuve de livraison ne concordent pas".into());
    }
    if delivery.width != item.input.target_width || delivery.height != item.input.target_height {
        return Err("les dimensions livrées ne correspondent pas au contrat d’item".into());
    }
    if let (Some(expected), Some(actual)) = (expected_bit_depth, delivery.bit_depth)
        && actual != expected
    {
        return Err("la profondeur livrée ne correspond pas au contrat d’item".into());
    }
    let actual_hash = sha256_file(canonical_output, "la sortie")?;
    if actual_hash != delivery.sha256 {
        return Err("la sortie et sa preuve de livraison ne concordent pas".into());
    }
    if let Some(recorded) = item.delivered_output_sha256.as_deref()
        && recorded != actual_hash
    {
        return Err("la sortie et sa preuve de livraison ne concordent pas".into());
    }
    Ok(())
}

struct SucceededItemDelivery {
    output_path: Option<String>,
    output_size_bytes: Option<u64>,
    output_width: Option<u32>,
    output_height: Option<u32>,
    verification: Option<String>,
}

fn is_missing_delivery_error(error: &str) -> bool {
    let folded = error.to_ascii_lowercase();
    folded.contains("inaccessible") && !folded.contains("ne concordent")
}

fn read_succeeded_item_delivery(
    item: &BatchItemRecord,
    output_root: &Path,
    expected_format: &str,
    expected_bit_depth: Option<u8>,
) -> Result<SucceededItemDelivery, String> {
    let delivered = item
        .delivered_output
        .as_deref()
        .ok_or_else(|| "sortie réussie absente de la preuve".to_string())?;
    let canonical_output = Path::new(delivered)
        .canonicalize()
        .map_err(|error| format!("sortie de file inaccessible : {error}"))?;
    require_path_below(&canonical_output, output_root, "la sortie")?;
    let delivery = item
        .delivery
        .as_ref()
        .ok_or_else(|| "preuve de livraison absente".to_string())?;
    let delivery_path = Path::new(&delivery.path)
        .canonicalize()
        .map_err(|error| format!("preuve de livraison inaccessible : {error}"))?;
    if canonical_output != delivery_path {
        return Err("la sortie et sa preuve de livraison ne concordent pas".into());
    }
    verify_succeeded_item_delivery(
        item,
        delivery,
        &canonical_output,
        expected_format,
        expected_bit_depth,
    )?;
    let size = fs::metadata(&canonical_output)
        .map_err(|error| format!("taille de sortie inaccessible : {error}"))?
        .len();
    Ok(SucceededItemDelivery {
        output_path: Some(canonical_output.display().to_string()),
        output_size_bytes: Some(size),
        output_width: Some(delivery.width),
        output_height: Some(delivery.height),
        verification: Some(delivery.verification_status.clone()),
    })
}

fn build_batch_response(
    batch_directory: &Path,
    status_override: Option<&str>,
    duration_ms: u128,
) -> Result<UpscaleBatchResponse, String> {
    build_batch_response_with_delivery_policy(batch_directory, status_override, duration_ms, true)
}

fn build_inspect_batch_response(batch_directory: &Path) -> Result<UpscaleBatchResponse, String> {
    build_batch_response_with_delivery_policy(batch_directory, None, 0, false)
}

fn build_batch_response_with_delivery_policy(
    batch_directory: &Path,
    status_override: Option<&str>,
    duration_ms: u128,
    strict_deliveries: bool,
) -> Result<UpscaleBatchResponse, String> {
    let (canonical_directory, batch, job) =
        canonical_batch_directory(&batch_directory.display().to_string())?;
    let output_root = Path::new(&batch.output_directory)
        .canonicalize()
        .map_err(|error| format!("destination de file inaccessible : {error}"))?;
    let scale = batch
        .scale
        .filter(|value| *value == 2.0 || *value == 4.0)
        .map(|value| value as u8)
        .ok_or_else(|| "facteur de file non pris en charge dans l’app".to_string())?;
    let job_journal = canonical_directory
        .join("job.json")
        .canonicalize()
        .map_err(|error| format!("journal de file annoncé mais inaccessible : {error}"))?;
    require_path_below(&job_journal, &canonical_directory, "le journal")?;

    let recipe_intent = batch
        .model_session
        .recipe
        .as_ref()
        .map(|recipe| recipe.intent.clone());
    let recipe_domain = batch
        .model_session
        .recipe
        .as_ref()
        .map(|recipe| recipe.domain.clone());

    let runtime = if let Some(record) = batch.model_session.runtime.as_ref() {
        let resolved = record.resolved.as_ref();
        UpscaleRuntime {
            status: record.status.clone(),
            runtime_id: resolved.and_then(|value| value.runtime_id.clone()),
            framework: resolved.and_then(|value| value.framework.clone()),
            provider: resolved.and_then(|value| value.provider.clone()),
            device: resolved.and_then(|value| value.device.clone()),
            dtype: resolved.and_then(|value| value.dtype.clone()),
        }
    } else {
        UpscaleRuntime {
            status: "pending".into(),
            runtime_id: None,
            framework: None,
            provider: None,
            device: None,
            dtype: None,
        }
    };
    let mut succeeded = 0;
    let mut failed = 0;
    let mut skipped = 0;
    let mut items = Vec::with_capacity(batch.items.len());
    let batch_format = batch.delivery_spec.format.clone();
    let batch_bit_depth = batch.delivery_spec.bit_depth;
    for item in batch.items {
        match item.status.as_str() {
            "succeeded" => succeeded += 1,
            "failed" => failed += 1,
            "skipped" => skipped += 1,
            _ => {}
        }
        let file_name = Path::new(&item.input.source_path)
            .file_name()
            .and_then(|value| value.to_str())
            .ok_or_else(|| "nom d’image de file non UTF-8".to_string())?
            .to_string();
        let expected_format = effective_item_delivery_format(&item, &batch_format).to_string();
        let expected_bit_depth = effective_item_delivery_bit_depth(&item, batch_bit_depth);
        let delivery_source = item_delivery_source(&item).to_string();
        let (
            output_path,
            output_size_bytes,
            output_width,
            output_height,
            verification,
            recovered_error,
        ) = if item.status == "succeeded" {
            match read_succeeded_item_delivery(
                    &item,
                    &output_root,
                    &expected_format,
                    expected_bit_depth,
                ) {
                    Ok(delivery) => (
                        delivery.output_path,
                        delivery.output_size_bytes,
                        delivery.output_width,
                        delivery.output_height,
                        delivery.verification,
                        None,
                    ),
                    Err(error) if !strict_deliveries && is_missing_delivery_error(&error) => (
                        None,
                        None,
                        None,
                        None,
                        None,
                        Some(
                            "Livraison introuvable à l’emplacement enregistré. Relocaliser le dossier de preuves, ou oublier uniquement le raccourci."
                                .to_string(),
                        ),
                    ),
                    Err(error) => return Err(error),
                }
        } else {
            (None, None, None, None, None, None)
        };
        items.push(UpscaleBatchItem {
            item_id: item.input.item_id,
            source_path: item.input.source_path,
            file_name,
            source_width: item.input.source_width,
            source_height: item.input.source_height,
            target_width: item.input.target_width,
            target_height: item.input.target_height,
            status: item.status,
            output_path,
            output_size_bytes,
            output_width,
            output_height,
            output_format: expected_format,
            output_bit_depth: expected_bit_depth,
            delivery_source,
            conflict_action: item.input.conflict_action,
            delivery_verification_status: verification,
            error: item.error.or(recovered_error),
            attempt_count: item.attempts.len(),
        });
    }
    let paused = job
        .transitions
        .last()
        .and_then(|transition| transition.details.get("control"))
        .and_then(serde_json::Value::as_str)
        == Some("pause");
    let status = status_override.map(str::to_string).unwrap_or_else(|| {
        if paused {
            return "paused".into();
        }
        match job.state.as_str() {
            "succeeded" if failed == 0 => "succeeded",
            "partial" | "succeeded" => "partial",
            "interrupted" | "running" | "pending" => "interrupted",
            "failed" => "failed",
            _ => "interrupted",
        }
        .into()
    });
    Ok(UpscaleBatchResponse {
        batch_id: batch.batch_id,
        batch_directory: canonical_directory.display().to_string(),
        job_journal: job_journal.display().to_string(),
        status,
        scale,
        output_format: batch.delivery_spec.format,
        output_root: output_root.display().to_string(),
        engine_id: batch.model_id,
        intent: recipe_intent,
        domain: recipe_domain,
        duration_ms,
        reproducibility_status: batch
            .model_session
            .reproducibility_status
            .unwrap_or_else(|| "pending".into()),
        runtime,
        succeeded,
        failed,
        skipped,
        attempts: job.attempts.len(),
        items,
    })
}

fn run_upscale_batch_blocking(
    request: UpscaleBatchRequest,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: UpscaleTasks,
    controller: DesktopController,
    _task_guard: UpscaleTaskGuard,
) -> Result<UpscaleBatchResponse, String> {
    let execution = if request.resume_batch.is_some() {
        build_resume_batch_execution(&request)?
    } else {
        build_new_batch_execution(&request)?
    };
    let started = Instant::now();
    let output = run_python_streaming(
        &controller,
        &execution.interpreter,
        "batch.run",
        &execution.arguments,
        &execution.environment,
        &operation_id,
        on_event,
        &tasks,
    )?;
    let envelope: MachineEnvelope<BatchRunResult> = parse_machine_envelope(&output)?;
    let (batch_directory, response_status) = match envelope.status.as_str() {
        "succeeded" | "partial" => {
            let result = envelope
                .result
                .ok_or_else(|| "résultat absent de la réponse batch".to_string())?;
            let paused = result.paused;
            if result.delivery_spec.format
                != request
                    .output_format
                    .as_deref()
                    .unwrap_or(&result.delivery_spec.format)
            {
                return Err("le format livré diffère du format demandé".into());
            }
            if result.succeeded + result.failed + result.skipped == 0 && !paused {
                return Err("la file d’attente locale ne contient aucun résultat".into());
            }
            let announced = Path::new(&result.batch_directory)
                .canonicalize()
                .map_err(|error| format!("file annoncée mais inaccessible : {error}"))?;
            if let Some(expected) = execution.expected_batch_directory.as_ref()
                && &announced != expected
            {
                return Err("la reprise a répondu avec une autre file".into());
            }
            (
                announced,
                if paused {
                    "paused".into()
                } else {
                    envelope.status
                },
            )
        }
        "failed" => {
            let error = envelope
                .error
                .ok_or_else(|| "échec batch sans erreur structurée".to_string())?;
            if error.code.ends_with(".interrupted") && error.retryable {
                let announced = error
                    .details
                    .get("batch_directory")
                    .and_then(serde_json::Value::as_str)
                    .ok_or_else(|| "file interrompue sans dossier de reprise".to_string())?;
                let announced = Path::new(announced)
                    .canonicalize()
                    .map_err(|value| format!("file interrompue inaccessible : {value}"))?;
                if let Some(expected) = execution.expected_batch_directory.as_ref()
                    && &announced != expected
                {
                    return Err("l’interruption concerne une autre file".into());
                }
                (announced, "interrupted".into())
            } else {
                return Err(format!("{} : {}", error.code, error.message));
            }
        }
        _ => return Err("statut batch local non reconnu".into()),
    };
    build_batch_response(
        &batch_directory,
        Some(&response_status),
        started.elapsed().as_millis(),
    )
}

#[tauri::command]
pub async fn run_upscale_batch(
    request: UpscaleBatchRequest,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: State<'_, UpscaleTasks>,
    controller: State<'_, DesktopController>,
    app: tauri::AppHandle,
) -> Result<UpscaleBatchResponse, String> {
    let tasks = tasks.inner().clone();
    let controller = controller.inner().clone();
    let task_guard = tasks.reserve(&operation_id)?;
    let response = tauri::async_runtime::spawn_blocking(move || {
        run_upscale_batch_blocking(
            request,
            operation_id,
            on_event,
            tasks,
            controller,
            task_guard,
        )
    })
    .await
    .map_err(|error| format!("file d’attente locale interrompue : {error}"))??;
    allow_batch_preview_assets(&app, &response)?;
    Ok(response)
}

#[tauri::command]
pub fn inspect_upscale_batch(
    path: String,
    app: tauri::AppHandle,
) -> Result<UpscaleBatchResponse, String> {
    let (batch_directory, _, _) = canonical_batch_directory(&path)?;
    let response = build_inspect_batch_response(&batch_directory)?;
    allow_batch_preview_assets_with_policy(&app, &response, false)?;
    Ok(response)
}

#[tauri::command]
pub async fn inspect_upscale_run(
    path: String,
    app: tauri::AppHandle,
) -> Result<UpscaleInspection, String> {
    let mut inspection =
        tauri::async_runtime::spawn_blocking(move || build_upscale_inspection(&path))
            .await
            .map_err(|error| format!("vérification du run interrompue : {error}"))??;
    if let Ok(root) = latest_upscale_run_registry_root(&app) {
        let _ =
            write_latest_upscale_run_pointer(&root, Path::new(&inspection.result.run_directory));
    }
    for asset in [&inspection.source.path, &inspection.result.output_path] {
        app.asset_protocol_scope()
            .allow_file(asset)
            .map_err(|error| format!("aperçu du run non autorisé : {error}"))?;
    }
    allow_faithful_intermediate_preview(&app, &mut inspection.result);
    let cache = audition_cache_from_app(&app);
    let batch_directory = inspection.result.run_directory.clone();
    let scale = inspection.result.scale;
    enrich_audition_lab_on_batch(
        cache.as_deref(),
        Path::new(&batch_directory),
        scale,
        &mut inspection.result,
    );
    Ok(inspection)
}

#[tauri::command]
pub async fn discover_latest_upscale_run(
    candidate_path: Option<String>,
    app: tauri::AppHandle,
) -> Result<Option<UpscaleInspection>, String> {
    let root = latest_upscale_run_registry_root(&app)?;
    let mut inspection = tauri::async_runtime::spawn_blocking(move || {
        discover_latest_upscale_run_at(&root, candidate_path.as_deref())
    })
    .await
    .map_err(|error| format!("découverte du dernier résultat interrompue : {error}"))??;
    if let Some(inspection) = inspection.as_mut() {
        for asset in [&inspection.source.path, &inspection.result.output_path] {
            app.asset_protocol_scope()
                .allow_file(asset)
                .map_err(|error| format!("aperçu du dernier résultat non autorisé : {error}"))?;
        }
        allow_faithful_intermediate_preview(&app, &mut inspection.result);
        let cache = audition_cache_from_app(&app);
        let batch_directory = inspection.result.run_directory.clone();
        let scale = inspection.result.scale;
        enrich_audition_lab_on_batch(
            cache.as_deref(),
            Path::new(&batch_directory),
            scale,
            &mut inspection.result,
        );
    }
    Ok(inspection)
}

#[tauri::command]
pub fn forget_latest_upscale_run(app: tauri::AppHandle) -> Result<bool, String> {
    forget_latest_upscale_run_at(&latest_upscale_run_registry_root(&app)?)
}

fn batch_preview_paths<'a>(
    source_path: &'a str,
    output_path: Option<&'a str>,
) -> impl Iterator<Item = &'a str> {
    std::iter::once(source_path).chain(output_path)
}

fn allow_batch_preview_assets(
    app: &tauri::AppHandle,
    response: &UpscaleBatchResponse,
) -> Result<(), String> {
    allow_batch_preview_assets_with_policy(app, response, true)
}

fn allow_batch_preview_assets_with_policy(
    app: &tauri::AppHandle,
    response: &UpscaleBatchResponse,
    strict: bool,
) -> Result<(), String> {
    for item in &response.items {
        for path in batch_preview_paths(&item.source_path, item.output_path.as_deref()) {
            let canonical = match Path::new(path).canonicalize() {
                Ok(path) => path,
                Err(error) if strict => {
                    return Err(format!("aperçu de file inaccessible : {error}"));
                }
                Err(_) => continue,
            };
            if let Err(error) = image_extension(&canonical) {
                if strict {
                    return Err(error);
                }
                continue;
            }
            if let Err(error) = app.asset_protocol_scope().allow_file(&canonical) {
                if strict {
                    return Err(format!("aperçu de file non autorisé : {error}"));
                }
            }
        }
    }
    Ok(())
}

#[tauri::command]
pub async fn run_audition(
    request: AuditionRequest,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: State<'_, UpscaleTasks>,
    controller: State<'_, DesktopController>,
    app: tauri::AppHandle,
) -> Result<AuditionResponse, String> {
    let cache_root = audition_cache_directory(
        &app.path()
            .app_cache_dir()
            .map_err(|error| format!("cache macOS indisponible : {error}"))?,
    )?;
    let tasks = tasks.inner().clone();
    let controller = controller.inner().clone();
    let task_guard = tasks.reserve(&operation_id)?;
    let response = tauri::async_runtime::spawn_blocking(move || {
        run_audition_blocking(
            request,
            cache_root,
            operation_id,
            on_event,
            tasks,
            controller,
            task_guard,
        )
    })
    .await
    .map_err(|error| format!("audition locale interrompue : {error}"))??;
    app.asset_protocol_scope()
        .allow_file(&response.crop.source_roi_path)
        .map_err(|error| format!("zone source d’audition non autorisée : {error}"))?;
    for candidate in &response.candidates {
        if let Some(path) = candidate.output_path.as_ref() {
            app.asset_protocol_scope()
                .allow_file(path)
                .map_err(|error| format!("aperçu d’audition non autorisé : {error}"))?;
        }
    }
    Ok(response)
}

#[tauri::command]
pub async fn run_upscale(
    request: UpscaleRequest,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: State<'_, UpscaleTasks>,
    controller: State<'_, DesktopController>,
    app: tauri::AppHandle,
) -> Result<UpscaleResponse, String> {
    let tasks = tasks.inner().clone();
    let controller = controller.inner().clone();
    let task_guard = tasks.reserve(&operation_id)?;
    let mut response = tauri::async_runtime::spawn_blocking(move || {
        run_upscale_blocking(
            request,
            operation_id,
            on_event,
            tasks,
            controller,
            task_guard,
        )
    })
    .await
    .map_err(|error| format!("traitement local interrompu : {error}"))??;
    if let Ok(root) = latest_upscale_run_registry_root(&app) {
        let _ = write_latest_upscale_run_pointer(&root, Path::new(&response.run_directory));
    }
    app.asset_protocol_scope()
        .allow_file(&response.output_path)
        .map_err(|error| format!("sortie créée mais aperçu non autorisé : {error}"))?;
    allow_faithful_intermediate_preview(&app, &mut response);
    let cache = audition_cache_from_app(&app);
    let batch_directory = response.run_directory.clone();
    let scale = response.scale;
    enrich_audition_lab_on_batch(
        cache.as_deref(),
        Path::new(&batch_directory),
        scale,
        &mut response,
    );
    Ok(response)
}

#[tauri::command]
pub fn cancel_upscale(
    operation_id: String,
    tasks: State<'_, UpscaleTasks>,
) -> Result<bool, String> {
    match tasks.request_cancel(&operation_id)? {
        CancelRequest::Missing => Ok(false),
        CancelRequest::PendingSpawn => Ok(true),
        CancelRequest::Running(pid) => {
            interrupt_process(pid)?;
            Ok(true)
        }
    }
}

#[tauri::command]
pub fn pause_upscale(operation_id: String, tasks: State<'_, UpscaleTasks>) -> Result<bool, String> {
    match tasks.request_pause(&operation_id)? {
        PauseRequest::Missing => Ok(false),
        PauseRequest::PendingReady => Ok(true),
        PauseRequest::Running(pid) => {
            pause_process(pid)?;
            Ok(true)
        }
    }
}

#[tauri::command]
pub async fn import_upscale_recipe(
    app: tauri::AppHandle,
) -> Result<Option<UpscaleRecipeSummary>, String> {
    let selected = app
        .dialog()
        .file()
        .set_title("Importer une recette Raster Upscale")
        .add_filter("Recette Raster Upscale", &["json"])
        .blocking_pick_file();
    let Some(selected) = selected else {
        return Ok(None);
    };
    let path = selected
        .into_path()
        .map_err(|error| format!("recette sélectionnée invalide : {error}"))?;
    tauri::async_runtime::spawn_blocking(move || import_recipe_from_path(&path))
        .await
        .map_err(|error| format!("import de recette interrompu : {error}"))?
        .map(Some)
}

#[tauri::command]
pub async fn export_upscale_recipe(
    engine_id: String,
    domain: String,
    treatment_profile: String,
    app: tauri::AppHandle,
) -> Result<Option<UpscaleRecipeSummary>, String> {
    let suggested_name = suggested_recipe_name(&treatment_profile, &domain)?;
    let selected = app
        .dialog()
        .file()
        .set_title("Exporter la recette locale")
        .set_file_name(suggested_name)
        .add_filter("Recette Raster Upscale", &["json"])
        .blocking_save_file();
    let Some(selected) = selected else {
        return Ok(None);
    };
    let path = selected
        .into_path()
        .map_err(|error| format!("destination de recette invalide : {error}"))?;
    tauri::async_runtime::spawn_blocking(move || {
        export_recipe_to_path(&path, &engine_id, &domain, &treatment_profile)
    })
    .await
    .map_err(|error| format!("export de recette interrompu : {error}"))?
    .map(Some)
}

#[tauri::command]
pub async fn export_support_diagnostic(
    app: tauri::AppHandle,
    controller: State<'_, DesktopController>,
) -> Result<Option<SupportDiagnosticExport>, String> {
    let selected = app
        .dialog()
        .file()
        .set_title("Exporter un diagnostic expurgé")
        .set_file_name("raster-upscale-diagnostic.json")
        .add_filter("Diagnostic Raster Upscale", &["json"])
        .blocking_save_file();
    let Some(selected) = selected else {
        return Ok(None);
    };
    let path = selected
        .into_path()
        .map_err(|error| format!("destination de diagnostic invalide : {error}"))?;
    let controller = controller.inner().clone();
    tauri::async_runtime::spawn_blocking(move || {
        let probe = build_runtime_probe(&controller);
        write_support_diagnostic(&path, &probe)
    })
    .await
    .map_err(|error| format!("export du diagnostic interrompu : {error}"))?
    .map(Some)
}

#[tauri::command]
pub async fn list_model_catalog(
    controller: State<'_, DesktopController>,
) -> Result<ModelCatalogSnapshot, String> {
    let controller = controller.inner().clone();
    tauri::async_runtime::spawn_blocking(move || list_model_catalog_blocking(&controller))
        .await
        .map_err(|error| format!("lecture du catalogue interrompue : {error}"))?
}

#[tauri::command]
pub async fn verify_model_assets(model_id: String) -> Result<ModelVerificationSnapshot, String> {
    tauri::async_runtime::spawn_blocking(move || verify_model_assets_blocking(&model_id))
        .await
        .map_err(|error| format!("vérification du modèle interrompue : {error}"))?
}

#[tauri::command]
pub async fn install_local_model_asset(
    model_id: String,
    asset_id: String,
    accepted_license: String,
    source_path: String,
    replace_existing: bool,
) -> Result<ModelAssetInstallationSnapshot, String> {
    tauri::async_runtime::spawn_blocking(move || {
        install_local_model_asset_blocking(
            &model_id,
            &asset_id,
            &accepted_license,
            &source_path,
            replace_existing,
        )
    })
    .await
    .map_err(|error| format!("installation locale interrompue : {error}"))?
}

#[tauri::command]
pub async fn download_model_asset(
    model_id: String,
    asset_id: String,
    accepted_license: String,
    replace_existing: bool,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: State<'_, UpscaleTasks>,
    controller: State<'_, DesktopController>,
) -> Result<ModelAssetInstallationSnapshot, String> {
    let tasks = tasks.inner().clone();
    let controller = controller.inner().clone();
    let task_guard = tasks.reserve(&operation_id)?;
    tauri::async_runtime::spawn_blocking(move || {
        download_model_asset_blocking(
            &model_id,
            &asset_id,
            &accepted_license,
            replace_existing,
            operation_id,
            on_event,
            tasks,
            controller,
            task_guard,
        )
    })
    .await
    .map_err(|error| format!("téléchargement du modèle interrompu : {error}"))?
}

#[tauri::command]
pub async fn remove_local_model(model_id: String) -> Result<ModelRemovalSnapshot, String> {
    tauri::async_runtime::spawn_blocking(move || remove_local_model_blocking(&model_id))
        .await
        .map_err(|error| format!("suppression locale interrompue : {error}"))?
}

fn commercial_challenge_corpus(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    let bundled = app
        .path()
        .resolve(COMMERCIAL_CHALLENGE_RESOURCE, BaseDirectory::Resource)
        .map_err(|error| format!("ressource du challenge non résolue : {error}"))?;
    if bundled.is_file() {
        return bundled
            .canonicalize()
            .map_err(|error| format!("ressource du challenge inaccessible : {error}"));
    }
    if cfg!(debug_assertions) {
        let fallback = repo_root().join(COMMERCIAL_CHALLENGE_RESOURCE);
        if fallback.is_file() {
            return fallback
                .canonicalize()
                .map_err(|error| format!("corpus de développement inaccessible : {error}"));
        }
    }
    Err("le corpus compact du challenge n’est pas intégré à cette app macOS".into())
}

#[tauri::command]
pub async fn export_commercial_challenge(
    app: tauri::AppHandle,
) -> Result<Option<CommercialChallengeExport>, String> {
    let selected = app
        .dialog()
        .file()
        .set_title("Choisir où créer le challenge externe")
        .blocking_pick_folder();
    let Some(selected) = selected else {
        return Ok(None);
    };
    let parent = selected
        .into_path()
        .map_err(|error| format!("destination du challenge invalide : {error}"))?;
    let corpus = commercial_challenge_corpus(&app)?;
    tauri::async_runtime::spawn_blocking(move || {
        export_commercial_challenge_to_parent(&corpus, &parent)
    })
    .await
    .map_err(|error| format!("export du challenge interrompu : {error}"))?
    .map(Some)
}

#[tauri::command]
pub async fn import_commercial_challenge(
    app: tauri::AppHandle,
    application: String,
    application_version: String,
    model_name: String,
    preset: String,
    execution_mode: String,
    output_color_space: String,
) -> Result<Option<CommercialChallengeImport>, String> {
    let metadata = CommercialImportMetadataDocument {
        application: normalized_commercial_import_field(&application, "l’application", 120)?,
        application_version: normalized_commercial_import_field(
            &application_version,
            "la version de l’application",
            80,
        )?,
        model_name: normalized_commercial_import_field(&model_name, "le modèle", 160)?,
        preset: normalized_commercial_import_field(&preset, "le preset", 160)?,
        execution_mode: match execution_mode.as_str() {
            "local" | "cloud" => execution_mode,
            _ => return Err("le mode d’exécution doit être local ou cloud".into()),
        },
        output_color_space: normalized_commercial_import_field(
            &output_color_space,
            "l’espace couleur de sortie",
            120,
        )?,
    };
    let selected = app
        .dialog()
        .file()
        .set_title("Choisir le challenge externe complété")
        .blocking_pick_folder();
    let Some(selected) = selected else {
        return Ok(None);
    };
    let challenge_directory = selected
        .into_path()
        .map_err(|error| format!("challenge externe invalide : {error}"))?;
    let output_root = app
        .path()
        .app_local_data_dir()
        .map_err(|error| format!("stockage local de l’app indisponible : {error}"))?
        .join("commercial-challenge-imports-v1");
    tauri::async_runtime::spawn_blocking(move || {
        import_commercial_challenge_from_directory(&challenge_directory, &output_root, metadata)
    })
    .await
    .map_err(|error| format!("import commercial interrompu : {error}"))?
    .map(Some)
}

#[tauri::command]
pub fn reveal_commercial_challenge(path: String) -> Result<(), String> {
    let candidate = Path::new(&path);
    if !candidate.is_absolute() {
        return Err("le chemin du challenge doit être absolu".into());
    }
    let root = candidate
        .canonicalize()
        .map_err(|error| format!("challenge externe inaccessible : {error}"))?;
    if !root.is_dir() {
        return Err("le challenge externe doit être un dossier".into());
    }
    let manifest = root.join("challenge.json");
    let metadata = fs::symlink_metadata(&manifest)
        .map_err(|error| format!("manifeste du challenge inaccessible : {error}"))?;
    if metadata.file_type().is_symlink()
        || !metadata.is_file()
        || metadata.len() > MAX_COMMERCIAL_CHALLENGE_MANIFEST_BYTES
    {
        return Err("le manifeste du challenge n’est pas un JSON local borné".into());
    }
    let document: CommercialChallengeDocument =
        read_json_file(&manifest, "manifeste du challenge")?;
    if document.schema_version != 2 || document.kind != "commercial-challenge" {
        return Err("le dossier sélectionné n’est pas un challenge Raster Upscale v2".into());
    }
    #[cfg(target_os = "macos")]
    {
        Command::new("open")
            .arg("-R")
            .arg(&manifest)
            .spawn()
            .map_err(|error| format!("impossible d’ouvrir le Finder : {error}"))?;
        Ok(())
    }
    #[cfg(not(target_os = "macos"))]
    {
        Err("la révélation du challenge est disponible sur macOS".into())
    }
}

#[tauri::command]
pub fn reveal_output(path: String) -> Result<(), String> {
    let (canonical, _, _) = canonical_image(&path)?;
    #[cfg(target_os = "macos")]
    {
        Command::new("open")
            .arg("-R")
            .arg(&canonical)
            .spawn()
            .map_err(|error| format!("impossible d’ouvrir le Finder : {error}"))?;
        Ok(())
    }
    #[cfg(not(target_os = "macos"))]
    {
        let _ = canonical;
        Err("la révélation de fichier est disponible sur macOS".into())
    }
}

fn comparison_preview_cache_directory(root: &Path) -> Result<PathBuf, String> {
    fs::create_dir_all(root)
        .map_err(|error| format!("cache d’aperçus macOS inaccessible : {error}"))?;
    let canonical_root = root
        .canonicalize()
        .map_err(|error| format!("cache macOS non résolu : {error}"))?;
    let directory = canonical_root.join("comparison-previews-v1");
    if let Ok(metadata) = fs::symlink_metadata(&directory) {
        if metadata.file_type().is_symlink() {
            return Err("le cache d’aperçus ne peut pas être un lien symbolique".into());
        }
        if !metadata.is_dir() {
            return Err("le cache d’aperçus doit être un dossier".into());
        }
    } else {
        fs::create_dir(&directory)
            .map_err(|error| format!("impossible de créer le cache d’aperçus : {error}"))?;
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&directory, fs::Permissions::from_mode(0o700))
            .map_err(|error| format!("permissions du cache d’aperçus invalides : {error}"))?;
    }
    let canonical = directory
        .canonicalize()
        .map_err(|error| format!("cache d’aperçus non résolu : {error}"))?;
    if !canonical.starts_with(&canonical_root) {
        return Err("le cache d’aperçus sort du dossier local autorisé".into());
    }
    Ok(canonical)
}

#[cfg(target_os = "macos")]
fn sips_image_properties(path: &Path) -> Result<SipsProperties, String> {
    let output = Command::new("/usr/bin/sips")
        .args([
            "-g",
            "pixelWidth",
            "-g",
            "pixelHeight",
            "-g",
            "bitsPerSample",
            "-g",
            "space",
            "-g",
            "hasAlpha",
        ])
        .arg(path)
        .output()
        .map_err(|error| format!("ImageIO macOS inaccessible : {error}"))?;
    if !output.status.success() {
        return Err(format!(
            "propriétés ImageIO illisibles : {}",
            bounded_text(&output.stderr)
        ));
    }
    let text = String::from_utf8_lossy(&output.stdout);
    let mut width = None;
    let mut height = None;
    let mut bits_per_sample = None;
    let mut space = None;
    let mut has_alpha = false;
    for line in text.lines().map(str::trim) {
        if let Some(value) = line.strip_prefix("pixelWidth:") {
            width = value.trim().parse::<u32>().ok();
        } else if let Some(value) = line.strip_prefix("pixelHeight:") {
            height = value.trim().parse::<u32>().ok();
        } else if let Some(value) = line.strip_prefix("bitsPerSample:") {
            bits_per_sample = value.trim().parse::<u8>().ok();
        } else if let Some(value) = line.strip_prefix("space:") {
            let trimmed = value.trim();
            if !trimmed.is_empty() {
                space = Some(trimmed.to_string());
            }
        } else if let Some(value) = line.strip_prefix("hasAlpha:") {
            has_alpha = value.trim().eq_ignore_ascii_case("yes");
        }
    }
    match (width, height) {
        (Some(width), Some(height)) if width > 0 && height > 0 => Ok(SipsProperties {
            width,
            height,
            bits_per_sample: bits_per_sample.unwrap_or(8),
            space: space.unwrap_or_else(|| "RGB".into()),
            has_alpha,
        }),
        _ => Err("ImageIO macOS n’a pas renvoyé de dimensions exploitables".into()),
    }
}

#[cfg(target_os = "macos")]
fn sips_image_dimensions(path: &Path) -> Result<(u32, u32), String> {
    let properties = sips_image_properties(path)?;
    Ok((properties.width, properties.height))
}

#[cfg(not(target_os = "macos"))]
fn sips_image_dimensions(_: &Path) -> Result<(u32, u32), String> {
    Err("les aperçus bornés sont disponibles sur macOS".into())
}

fn comparison_preview_key(path: &Path, metadata: &fs::Metadata) -> Result<String, String> {
    let modified = metadata
        .modified()
        .map_err(|error| format!("date de l’image comparative inaccessible : {error}"))?
        .duration_since(std::time::UNIX_EPOCH)
        .map_err(|_| "date de l’image comparative invalide".to_string())?;
    let mut digest = Sha256::new();
    digest.update(b"comparison-preview-v1\0");
    digest.update(path.to_string_lossy().as_bytes());
    digest.update(metadata.len().to_le_bytes());
    digest.update(modified.as_nanos().to_le_bytes());
    digest.update(MAX_COMPARISON_PREVIEW_EDGE.to_le_bytes());
    Ok(hex::encode(digest.finalize()))
}

fn valid_cached_comparison_preview(path: &Path) -> Result<Option<(u32, u32)>, String> {
    let metadata = match fs::symlink_metadata(path) {
        Ok(metadata) => metadata,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(error) => return Err(format!("cache d’aperçu inaccessible : {error}")),
    };
    if metadata.file_type().is_symlink() {
        return Err("un aperçu en cache ne peut pas être un lien symbolique".into());
    }
    if !metadata.is_file() || metadata.len() > MAX_COMPARISON_PREVIEW_BYTES {
        fs::remove_file(path).map_err(|error| {
            format!("aperçu en cache invalide impossible à remplacer : {error}")
        })?;
        return Ok(None);
    }
    match sips_image_dimensions(path) {
        Ok((width, height))
            if width > 0
                && height > 0
                && width <= MAX_COMPARISON_PREVIEW_EDGE
                && height <= MAX_COMPARISON_PREVIEW_EDGE =>
        {
            Ok(Some((width, height)))
        }
        _ => {
            fs::remove_file(path).map_err(|error| {
                format!("aperçu en cache illisible impossible à remplacer : {error}")
            })?;
            Ok(None)
        }
    }
}

#[cfg(target_os = "macos")]
fn generate_comparison_preview(source: &Path, destination: &Path) -> Result<(u32, u32), String> {
    let nonce = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_err(|_| "horloge locale invalide".to_string())?
        .as_nanos();
    let temporary = destination.with_file_name(format!(
        ".raster-upscale-preview-{}-{nonce}.tmp.png",
        std::process::id()
    ));
    let output = Command::new("/usr/bin/sips")
        .args([
            "--resampleHeightWidthMax",
            &MAX_COMPARISON_PREVIEW_EDGE.to_string(),
            "--setProperty",
            "format",
            "png",
        ])
        .arg(source)
        .arg("--out")
        .arg(&temporary)
        .output()
        .map_err(|error| format!("préparation ImageIO macOS impossible : {error}"))?;
    if !output.status.success() {
        let _ = fs::remove_file(&temporary);
        return Err(format!(
            "préparation de l’aperçu interrompue : {}",
            bounded_text(&output.stderr)
        ));
    }
    let metadata = fs::symlink_metadata(&temporary)
        .map_err(|error| format!("aperçu macOS créé mais inaccessible : {error}"))?;
    if !metadata.is_file()
        || metadata.file_type().is_symlink()
        || metadata.len() > MAX_COMPARISON_PREVIEW_BYTES
    {
        let _ = fs::remove_file(&temporary);
        return Err("l’aperçu macOS créé est invalide ou dépasse 96 Mo".into());
    }
    let dimensions = match sips_image_dimensions(&temporary) {
        Ok(dimensions) => dimensions,
        Err(error) => {
            let _ = fs::remove_file(&temporary);
            return Err(error);
        }
    };
    if dimensions.0 > MAX_COMPARISON_PREVIEW_EDGE || dimensions.1 > MAX_COMPARISON_PREVIEW_EDGE {
        let _ = fs::remove_file(&temporary);
        return Err("ImageIO macOS n’a pas respecté la limite d’aperçu".into());
    }
    if destination.exists() {
        let _ = fs::remove_file(&temporary);
        return valid_cached_comparison_preview(destination)?
            .ok_or_else(|| "aperçu concurrent absent après sa création".to_string());
    } else {
        if let Err(error) = fs::rename(&temporary, destination) {
            let _ = fs::remove_file(&temporary);
            return Err(format!("impossible de finaliser l’aperçu local : {error}"));
        }
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(destination, fs::Permissions::from_mode(0o600))
            .map_err(|error| format!("permissions de l’aperçu local invalides : {error}"))?;
    }
    Ok(dimensions)
}

#[cfg(not(target_os = "macos"))]
fn generate_comparison_preview(_: &Path, _: &Path) -> Result<(u32, u32), String> {
    Err("les aperçus bornés sont disponibles sur macOS".into())
}

fn prepare_comparison_preview_at(
    source: &Path,
    cache_directory: &Path,
) -> Result<ComparisonPreview, String> {
    let metadata = fs::metadata(source)
        .map_err(|error| format!("image comparative inaccessible : {error}"))?;
    let (source_width, source_height) = sips_image_dimensions(source)?;
    if source_width <= MAX_COMPARISON_PREVIEW_EDGE && source_height <= MAX_COMPARISON_PREVIEW_EDGE {
        return Ok(ComparisonPreview {
            source_path: source.display().to_string(),
            preview_path: source.display().to_string(),
            source_width,
            source_height,
            preview_width: source_width,
            preview_height: source_height,
            optimized: false,
            cache_hit: false,
        });
    }
    let key = comparison_preview_key(source, &metadata)?;
    let destination = cache_directory.join(format!("{key}.png"));
    let cached = valid_cached_comparison_preview(&destination)?;
    let (preview_width, preview_height, cache_hit) = match cached {
        Some((width, height)) => (width, height, true),
        None => {
            let (width, height) = generate_comparison_preview(source, &destination)?;
            (width, height, false)
        }
    };
    Ok(ComparisonPreview {
        source_path: source.display().to_string(),
        preview_path: destination.display().to_string(),
        source_width,
        source_height,
        preview_width,
        preview_height,
        optimized: true,
        cache_hit,
    })
}

fn prune_comparison_preview_cache(
    directory: &Path,
    keep: &HashSet<PathBuf>,
    max_bytes: u64,
    max_files: usize,
) -> Result<(), String> {
    let mut files = Vec::new();
    for entry in
        fs::read_dir(directory).map_err(|error| format!("cache d’aperçus illisible : {error}"))?
    {
        let entry = entry.map_err(|error| format!("entrée de cache illisible : {error}"))?;
        let metadata = fs::symlink_metadata(entry.path())
            .map_err(|error| format!("métadonnées du cache illisibles : {error}"))?;
        if metadata.file_type().is_symlink() {
            return Err("le cache d’aperçus contient un lien symbolique inattendu".into());
        }
        if !metadata.is_file() {
            continue;
        }
        files.push((
            entry.path(),
            metadata.len(),
            metadata
                .modified()
                .unwrap_or(std::time::SystemTime::UNIX_EPOCH),
        ));
    }
    files.sort_by(|left, right| left.2.cmp(&right.2).then_with(|| left.0.cmp(&right.0)));
    let mut total_bytes = files.iter().map(|(_, size, _)| size).sum::<u64>();
    let mut total_files = files.len();
    for (path, size, _) in files {
        if total_bytes <= max_bytes && total_files <= max_files {
            break;
        }
        if keep.contains(&path) {
            continue;
        }
        fs::remove_file(&path)
            .map_err(|error| format!("ancien aperçu impossible à évincer : {error}"))?;
        total_bytes = total_bytes.saturating_sub(size);
        total_files = total_files.saturating_sub(1);
    }
    if total_bytes > max_bytes || total_files > max_files {
        return Err("les aperçus actifs dépassent la capacité bornée du cache".into());
    }
    Ok(())
}

#[tauri::command]
pub async fn prepare_comparison_previews(
    paths: Vec<String>,
    app: tauri::AppHandle,
) -> Result<Vec<ComparisonPreview>, String> {
    if paths.len() < 2
        || paths.len() > 4
        || paths.iter().collect::<HashSet<_>>().len() != paths.len()
    {
        return Err("la préparation attend deux à quatre versions distinctes".into());
    }
    let mut sources = Vec::with_capacity(paths.len());
    let mut canonical_sources = HashSet::with_capacity(paths.len());
    for requested_path in paths {
        let (canonical, _, _) = canonical_image(&requested_path)?;
        if !app.asset_protocol_scope().is_allowed(&canonical) {
            return Err("une version ne fait pas partie des aperçus autorisés".into());
        }
        if !canonical_sources.insert(canonical.clone()) {
            return Err("deux versions pointent vers le même fichier local".into());
        }
        sources.push((requested_path, canonical));
    }
    let cache_root = app
        .path()
        .app_cache_dir()
        .map_err(|error| format!("dossier de cache macOS introuvable : {error}"))?;
    let previews = tauri::async_runtime::spawn_blocking(move || {
        let cache_directory = comparison_preview_cache_directory(&cache_root)?;
        let mut previews = Vec::with_capacity(sources.len());
        for (requested_path, canonical) in sources {
            let mut preview = prepare_comparison_preview_at(&canonical, &cache_directory)?;
            preview.source_path = requested_path;
            previews.push(preview);
        }
        let keep = previews
            .iter()
            .filter(|preview| preview.optimized)
            .map(|preview| PathBuf::from(&preview.preview_path))
            .collect::<HashSet<_>>();
        prune_comparison_preview_cache(
            &cache_directory,
            &keep,
            MAX_COMPARISON_PREVIEW_CACHE_BYTES,
            MAX_COMPARISON_PREVIEW_FILES,
        )?;
        Ok::<_, String>(previews)
    })
    .await
    .map_err(|error| format!("préparation des aperçus interrompue : {error}"))??;
    for preview in &previews {
        app.asset_protocol_scope()
            .allow_file(&preview.preview_path)
            .map_err(|error| format!("aperçu borné non autorisé : {error}"))?;
    }
    Ok(previews)
}

fn bounded_master_crop_edge(requested: u32, source: u32) -> u32 {
    let source = source.max(1);
    let max_edge = source.min(MAX_MASTER_CROP_EDGE);
    let min_edge = MIN_MASTER_CROP_EDGE.min(max_edge);
    requested.clamp(min_edge, max_edge)
}

fn master_crop_rect(
    source_width: u32,
    source_height: u32,
    center_x: f64,
    center_y: f64,
    requested_width: u32,
    requested_height: u32,
) -> Result<MasterCropRect, String> {
    if source_width == 0 || source_height == 0 {
        return Err("géométrie master invalide pour le crop 1:1".into());
    }
    if !center_x.is_finite()
        || !center_y.is_finite()
        || !(0.0..=1.0).contains(&center_x)
        || !(0.0..=1.0).contains(&center_y)
    {
        return Err("le centre du crop master doit être une fraction entre 0 et 1".into());
    }
    let width = bounded_master_crop_edge(requested_width.max(1), source_width);
    let height = bounded_master_crop_edge(requested_height.max(1), source_height);
    let center_x_px = (center_x * f64::from(source_width))
        .round()
        .clamp(0.0, f64::from(source_width)) as u32;
    let center_y_px = (center_y * f64::from(source_height))
        .round()
        .clamp(0.0, f64::from(source_height)) as u32;
    let x = center_x_px
        .saturating_sub(width / 2)
        .min(source_width.saturating_sub(width));
    let y = center_y_px
        .saturating_sub(height / 2)
        .min(source_height.saturating_sub(height));
    Ok(MasterCropRect {
        x,
        y,
        width,
        height,
    })
}

fn master_crop_cache_directory(root: &Path) -> Result<PathBuf, String> {
    fs::create_dir_all(root)
        .map_err(|error| format!("cache de crops master inaccessible : {error}"))?;
    let canonical_root = root
        .canonicalize()
        .map_err(|error| format!("cache macOS non résolu : {error}"))?;
    let directory = canonical_root.join("master-crops-v1");
    if let Ok(metadata) = fs::symlink_metadata(&directory) {
        if metadata.file_type().is_symlink() {
            return Err("le cache de crops master ne peut pas être un lien symbolique".into());
        }
        if !metadata.is_dir() {
            return Err("le cache de crops master doit être un dossier".into());
        }
    } else {
        fs::create_dir(&directory)
            .map_err(|error| format!("impossible de créer le cache de crops master : {error}"))?;
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&directory, fs::Permissions::from_mode(0o700))
            .map_err(|error| format!("permissions du cache de crops master invalides : {error}"))?;
    }
    let canonical = directory
        .canonicalize()
        .map_err(|error| format!("cache de crops master non résolu : {error}"))?;
    if !canonical.starts_with(&canonical_root) {
        return Err("le cache de crops master sort du dossier local autorisé".into());
    }
    Ok(canonical)
}

fn master_crop_key(
    path: &Path,
    metadata: &fs::Metadata,
    rect: MasterCropRect,
) -> Result<String, String> {
    let modified = metadata
        .modified()
        .map_err(|error| format!("date du master inaccessible : {error}"))?
        .duration_since(std::time::UNIX_EPOCH)
        .map_err(|_| "date du master invalide".to_string())?;
    let mut digest = Sha256::new();
    digest.update(b"master-crop-v1\0");
    digest.update(path.to_string_lossy().as_bytes());
    digest.update(metadata.len().to_le_bytes());
    digest.update(modified.as_nanos().to_le_bytes());
    digest.update(rect.x.to_le_bytes());
    digest.update(rect.y.to_le_bytes());
    digest.update(rect.width.to_le_bytes());
    digest.update(rect.height.to_le_bytes());
    Ok(hex::encode(digest.finalize()))
}

fn valid_cached_master_crop(
    path: &Path,
    rect: MasterCropRect,
) -> Result<Option<SipsProperties>, String> {
    let metadata = match fs::symlink_metadata(path) {
        Ok(metadata) => metadata,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(error) => return Err(format!("cache de crop master inaccessible : {error}")),
    };
    if metadata.file_type().is_symlink() {
        return Err("un crop master en cache ne peut pas être un lien symbolique".into());
    }
    if !metadata.is_file() || metadata.len() > MAX_MASTER_CROP_BYTES {
        fs::remove_file(path).map_err(|error| {
            format!("crop master en cache invalide impossible à remplacer : {error}")
        })?;
        return Ok(None);
    }
    match sips_image_properties(path) {
        Ok(properties)
            if properties.width == rect.width
                && properties.height == rect.height
                && properties.width > 0
                && properties.height > 0 =>
        {
            Ok(Some(properties))
        }
        _ => {
            fs::remove_file(path).map_err(|error| {
                format!("crop master en cache illisible impossible à remplacer : {error}")
            })?;
            Ok(None)
        }
    }
}

fn master_source_precision(
    path: &Path,
    extension: &str,
    properties: &SipsProperties,
) -> (u8, String, bool) {
    let bit_depth = crate::image_header::inspect_source_precision(path, extension)
        .ok()
        .map(|precision| precision.bit_depth)
        .unwrap_or(properties.bits_per_sample);
    (bit_depth, properties.space.clone(), properties.has_alpha)
}

#[cfg(target_os = "macos")]
fn generate_master_crop(
    source: &Path,
    destination: &Path,
    rect: MasterCropRect,
) -> Result<SipsProperties, String> {
    let nonce = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_err(|_| "horloge locale invalide".to_string())?
        .as_nanos();
    let temporary = destination.with_file_name(format!(
        ".raster-upscale-master-crop-{}-{nonce}.tmp.png",
        std::process::id()
    ));
    let output = Command::new("/usr/bin/sips")
        .args([
            "--cropOffset",
            &rect.y.to_string(),
            &rect.x.to_string(),
            "-c",
            &rect.height.to_string(),
            &rect.width.to_string(),
            "--setProperty",
            "format",
            "png",
        ])
        .arg(source)
        .arg("--out")
        .arg(&temporary)
        .output()
        .map_err(|error| format!("crop ImageIO macOS impossible : {error}"))?;
    if !output.status.success() {
        let _ = fs::remove_file(&temporary);
        return Err(format!(
            "extraction du crop master interrompue : {}",
            bounded_text(&output.stderr)
        ));
    }
    let metadata = fs::symlink_metadata(&temporary)
        .map_err(|error| format!("crop master créé mais inaccessible : {error}"))?;
    if !metadata.is_file()
        || metadata.file_type().is_symlink()
        || metadata.len() > MAX_MASTER_CROP_BYTES
    {
        let _ = fs::remove_file(&temporary);
        return Err("le crop master créé est invalide ou dépasse 16 Mo".into());
    }
    let properties = match sips_image_properties(&temporary) {
        Ok(properties) => properties,
        Err(error) => {
            let _ = fs::remove_file(&temporary);
            return Err(error);
        }
    };
    if properties.width != rect.width
        || properties.height != rect.height
        || properties.width > MAX_MASTER_CROP_EDGE
        || properties.height > MAX_MASTER_CROP_EDGE
    {
        let _ = fs::remove_file(&temporary);
        return Err("ImageIO macOS n’a pas respecté la géométrie du crop master".into());
    }
    if destination.exists() {
        let _ = fs::remove_file(&temporary);
        return valid_cached_master_crop(destination, rect)?
            .ok_or_else(|| "crop master concurrent absent après sa création".to_string());
    }
    if let Err(error) = fs::rename(&temporary, destination) {
        let _ = fs::remove_file(&temporary);
        return Err(format!("impossible de finaliser le crop master : {error}"));
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(destination, fs::Permissions::from_mode(0o600))
            .map_err(|error| format!("permissions du crop master invalides : {error}"))?;
    }
    Ok(properties)
}

#[cfg(not(target_os = "macos"))]
fn generate_master_crop(_: &Path, _: &Path, _: MasterCropRect) -> Result<SipsProperties, String> {
    Err("les crops master 1:1 sont disponibles sur macOS".into())
}

#[cfg(not(target_os = "macos"))]
fn sips_image_properties(_: &Path) -> Result<SipsProperties, String> {
    Err("les crops master 1:1 sont disponibles sur macOS".into())
}

fn prepare_master_crop_at(
    source: &Path,
    extension: &str,
    cache_directory: &Path,
    center_x: f64,
    center_y: f64,
    requested_width: u32,
    requested_height: u32,
) -> Result<MasterCrop, String> {
    let metadata =
        fs::metadata(source).map_err(|error| format!("master inaccessible : {error}"))?;
    let master_properties = sips_image_properties(source)?;
    let rect = master_crop_rect(
        master_properties.width,
        master_properties.height,
        center_x,
        center_y,
        requested_width,
        requested_height,
    )?;
    let (master_bit_depth, master_color_space, master_has_alpha) =
        master_source_precision(source, extension, &master_properties);
    if rect.x == 0
        && rect.y == 0
        && rect.width == master_properties.width
        && rect.height == master_properties.height
    {
        return Ok(MasterCrop {
            source_path: source.display().to_string(),
            crop_path: source.display().to_string(),
            crop_x: 0,
            crop_y: 0,
            crop_width: rect.width,
            crop_height: rect.height,
            master_width: master_properties.width,
            master_height: master_properties.height,
            master_bit_depth,
            master_color_space: master_color_space.clone(),
            master_has_alpha,
            preview_bit_depth: master_bit_depth,
            preview_color_space: master_color_space,
            preview_has_alpha: master_has_alpha,
            cache_hit: false,
        });
    }
    let key = master_crop_key(source, &metadata, rect)?;
    let destination = cache_directory.join(format!("{key}.png"));
    let (preview_properties, cache_hit) = match valid_cached_master_crop(&destination, rect)? {
        Some(properties) => (properties, true),
        None => (generate_master_crop(source, &destination, rect)?, false),
    };
    Ok(MasterCrop {
        source_path: source.display().to_string(),
        crop_path: destination.display().to_string(),
        crop_x: rect.x,
        crop_y: rect.y,
        crop_width: rect.width,
        crop_height: rect.height,
        master_width: master_properties.width,
        master_height: master_properties.height,
        master_bit_depth,
        master_color_space,
        master_has_alpha,
        preview_bit_depth: preview_properties.bits_per_sample,
        preview_color_space: preview_properties.space,
        preview_has_alpha: preview_properties.has_alpha,
        cache_hit,
    })
}

#[tauri::command]
pub async fn prepare_master_crops(
    paths: Vec<String>,
    center_x: f64,
    center_y: f64,
    width: u32,
    height: u32,
    app: tauri::AppHandle,
) -> Result<Vec<MasterCrop>, String> {
    if paths.len() < 2
        || paths.len() > 4
        || paths.iter().collect::<HashSet<_>>().len() != paths.len()
    {
        return Err("le crop master attend deux à quatre versions distinctes".into());
    }
    let mut sources = Vec::with_capacity(paths.len());
    let mut canonical_sources = HashSet::with_capacity(paths.len());
    for requested_path in paths {
        let (canonical, extension, _) = canonical_image(&requested_path)?;
        if !app.asset_protocol_scope().is_allowed(&canonical) {
            return Err("une version ne fait pas partie des aperçus autorisés".into());
        }
        if !canonical_sources.insert(canonical.clone()) {
            return Err("deux versions pointent vers le même fichier local".into());
        }
        sources.push((requested_path, canonical, extension));
    }
    let cache_root = app
        .path()
        .app_cache_dir()
        .map_err(|error| format!("dossier de cache macOS introuvable : {error}"))?;
    let crops = tauri::async_runtime::spawn_blocking(move || {
        let cache_directory = master_crop_cache_directory(&cache_root)?;
        let mut crops = Vec::with_capacity(sources.len());
        for (requested_path, canonical, extension) in sources {
            let mut crop = prepare_master_crop_at(
                &canonical,
                &extension,
                &cache_directory,
                center_x,
                center_y,
                width,
                height,
            )?;
            crop.source_path = requested_path;
            crops.push(crop);
        }
        let keep = crops
            .iter()
            .filter(|crop| crop.crop_path != crop.source_path)
            .map(|crop| PathBuf::from(&crop.crop_path))
            .collect::<HashSet<_>>();
        prune_comparison_preview_cache(
            &cache_directory,
            &keep,
            MAX_MASTER_CROP_CACHE_BYTES,
            MAX_MASTER_CROP_FILES,
        )?;
        Ok::<_, String>(crops)
    })
    .await
    .map_err(|error| format!("extraction des crops master interrompue : {error}"))??;
    for crop in &crops {
        app.asset_protocol_scope()
            .allow_file(&crop.crop_path)
            .map_err(|error| format!("crop master non autorisé : {error}"))?;
    }
    Ok(crops)
}

fn validated_comparison_export_name(value: &str) -> Result<String, String> {
    let candidate = Path::new(value);
    if value.is_empty()
        || value.len() > 128
        || candidate.components().count() != 1
        || candidate.file_name().and_then(|name| name.to_str()) != Some(value)
    {
        return Err("nom d’export PNG invalide".into());
    }
    if !candidate
        .extension()
        .and_then(|extension| extension.to_str())
        .is_some_and(|extension| extension.eq_ignore_ascii_case("png"))
    {
        return Err("l’export comparatif doit utiliser l’extension .png".into());
    }
    Ok(value.to_string())
}

fn write_comparison_png(destination: &Path, png_bytes: &[u8]) -> Result<PathBuf, String> {
    if png_bytes.len() < PNG_SIGNATURE.len() || !png_bytes.starts_with(PNG_SIGNATURE) {
        return Err("la capture reçue n’est pas un PNG valide".into());
    }
    if png_bytes.len() > MAX_COMPARISON_EXPORT_BYTES {
        return Err("la capture PNG dépasse la limite locale de 48 Mo".into());
    }
    if !destination.is_absolute() {
        return Err("le chemin d’export doit être absolu".into());
    }
    let file_name = destination
        .file_name()
        .ok_or_else(|| "nom de fichier d’export absent".to_string())?;
    let parent = destination
        .parent()
        .ok_or_else(|| "dossier d’export absent".to_string())?
        .canonicalize()
        .map_err(|error| format!("dossier d’export inaccessible : {error}"))?;
    if !parent.is_dir() {
        return Err("la destination de l’export n’est pas un dossier".into());
    }
    let destination = parent.join(file_name);
    if let Ok(metadata) = fs::symlink_metadata(&destination) {
        if metadata.file_type().is_symlink() {
            return Err("l’export ne peut pas remplacer un lien symbolique".into());
        }
        if !metadata.is_file() {
            return Err("la destination de l’export n’est pas un fichier".into());
        }
    }

    let mut temporary = None;
    let mut temporary_file = None;
    for attempt in 0..100_u8 {
        let path = parent.join(format!(
            ".raster-upscale-export-{}-{attempt}.tmp",
            std::process::id()
        ));
        match OpenOptions::new().write(true).create_new(true).open(&path) {
            Ok(file) => {
                temporary = Some(path);
                temporary_file = Some(file);
                break;
            }
            Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => continue,
            Err(error) => return Err(format!("impossible de préparer l’export PNG : {error}")),
        }
    }
    let temporary =
        temporary.ok_or_else(|| "aucun nom temporaire d’export disponible".to_string())?;
    let mut file =
        temporary_file.ok_or_else(|| "fichier temporaire d’export absent".to_string())?;
    if let Err(error) = file.write_all(png_bytes).and_then(|_| file.sync_all()) {
        let _ = fs::remove_file(&temporary);
        return Err(format!("écriture de l’export PNG interrompue : {error}"));
    }
    drop(file);
    if let Err(error) = fs::rename(&temporary, &destination) {
        let _ = fs::remove_file(&temporary);
        return Err(format!("impossible de finaliser l’export PNG : {error}"));
    }
    destination
        .canonicalize()
        .map_err(|error| format!("export PNG créé mais inaccessible : {error}"))
}

#[tauri::command]
pub fn read_comparison_image(
    path: String,
    app: tauri::AppHandle,
) -> Result<tauri::ipc::Response, String> {
    let (canonical, _, metadata) = canonical_image(&path)?;
    if !app.asset_protocol_scope().is_allowed(&canonical) {
        return Err("l’image comparative ne fait pas partie des aperçus autorisés".into());
    }
    if metadata.len() > MAX_COMPARISON_IMAGE_BYTES {
        return Err("l’image comparative dépasse la limite locale de 64 Mo".into());
    }
    let bytes = fs::read(&canonical)
        .map_err(|error| format!("image comparative locale illisible : {error}"))?;
    Ok(tauri::ipc::Response::new(bytes))
}

#[tauri::command]
pub async fn export_comparison_png(
    suggested_name: String,
    png_bytes: Vec<u8>,
    app: tauri::AppHandle,
) -> Result<Option<String>, String> {
    let suggested_name = validated_comparison_export_name(&suggested_name)?;
    if png_bytes.len() < PNG_SIGNATURE.len()
        || !png_bytes.starts_with(PNG_SIGNATURE)
        || png_bytes.len() > MAX_COMPARISON_EXPORT_BYTES
    {
        return Err("capture PNG invalide ou trop volumineuse".into());
    }
    let selected = app
        .dialog()
        .file()
        .set_title("Exporter la vue comparative")
        .set_file_name(suggested_name)
        .add_filter("Image PNG", &["png"])
        .blocking_save_file();
    let Some(selected) = selected else {
        return Ok(None);
    };
    let path = selected
        .into_path()
        .map_err(|error| format!("destination d’export invalide : {error}"))?;
    let written =
        tauri::async_runtime::spawn_blocking(move || write_comparison_png(&path, &png_bytes))
            .await
            .map_err(|error| format!("export PNG interrompu : {error}"))??;
    Ok(Some(written.display().to_string()))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::process::ExitStatus;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn legacy_run_without_timing_is_explicitly_unrecorded() {
        for payload in [
            serde_json::json!({"run_id": "legacy"}),
            serde_json::json!({"run_id": "legacy", "timings": {}}),
            serde_json::json!({"run_id": "legacy", "timings": {"total_seconds": 0.0}}),
        ] {
            let run: RunEvidence = serde_json::from_value(payload).unwrap();
            assert_eq!(duration_ms_from_run(&run), 0);
        }
        let run: RunEvidence = serde_json::from_value(serde_json::json!({
            "run_id": "recorded",
            "timings": {"total_seconds": 148.63}
        }))
        .unwrap();
        assert_eq!(duration_ms_from_run(&run), 148_630);
    }

    #[test]
    fn created_file_facts_follow_complete_delivery_proof() {
        let hash = "a".repeat(64);
        let verified = serde_json::json!({
            "path": "/tmp/out.png",
            "sha256": hash,
            "format": "png",
            "width": 2,
            "height": 2,
            "verification_status": "verified",
            "metadata_detail_status": "complete",
            "source_icc_profile_sha256": hash,
            "output_icc_profile_sha256": hash,
            "orientation_policy": "require-normalized-strip-tag",
            "source_orientation": 1,
            "output_orientation": null,
            "exif_present": false
        });
        let facts = created_file_facts(&serde_json::from_value(verified).unwrap()).unwrap();
        assert_eq!(facts.color, "same");
        assert_eq!(facts.orientation, "reading-order");
        assert_eq!(
            facts.output_icc_profile_sha256.as_deref(),
            Some(hash.as_str())
        );

        let absent = serde_json::json!({
            "path": "/tmp/out.png",
            "sha256": hash,
            "format": "png",
            "width": 2,
            "height": 2,
            "verification_status": "verified",
            "metadata_detail_status": "complete",
            "orientation_policy": "require-normalized-strip-tag",
            "exif_present": false
        });
        let facts = created_file_facts(&serde_json::from_value(absent).unwrap()).unwrap();
        assert_eq!(facts.color, "absent");
        assert_eq!(facts.orientation, "reading-order");

        let legacy = serde_json::json!({
            "path": "/tmp/out.png",
            "sha256": hash,
            "format": "png",
            "width": 2,
            "height": 2,
            "verification_status": "verified"
        });
        assert!(created_file_facts(&serde_json::from_value(legacy).unwrap()).is_none());

        let tagged = serde_json::json!({
            "path": "/tmp/out.png",
            "sha256": hash,
            "format": "png",
            "width": 2,
            "height": 2,
            "verification_status": "verified",
            "metadata_detail_status": "complete",
            "output_orientation": 6,
            "exif_present": true
        });
        let facts = created_file_facts(&serde_json::from_value(tagged).unwrap()).unwrap();
        assert_eq!(facts.orientation, "tag-remains");
        assert_eq!(facts.output_orientation, Some(6));
    }

    #[test]
    fn item_parameter_overlay_accepts_lanczos_sharpening_only() {
        assert!(validate_item_parameter_overlay("item-000001:sharpening=0.65", 2).is_ok());
        assert!(validate_item_parameter_overlay("item-000002:sharpening=0.0", 2).is_ok());
        assert!(validate_item_parameter_overlay("item-000003:sharpening=0.65", 2).is_err());
        assert!(validate_item_parameter_overlay("item-000001:reducing_gap=3.0", 1).is_err());
        assert!(validate_item_parameter_overlay("item-1:sharpening=0.65", 1).is_err());
    }

    #[test]
    fn item_geometry_overlay_accepts_the_other_product_scale_only() {
        assert!(validate_item_geometry_overlay("item-000001:scale=4", 2, 2).is_ok());
        assert!(validate_item_geometry_overlay("item-000002:scale=2", 2, 4).is_ok());
        assert!(validate_item_geometry_overlay("item-000001:scale=2", 1, 2).is_err());
        assert!(validate_item_geometry_overlay("item-000001:scale=3", 1, 2).is_err());
        assert!(validate_item_geometry_overlay("item-000003:scale=4", 2, 2).is_err());
    }

    #[test]
    fn item_format_overlay_accepts_a_different_product_format_only() {
        assert!(validate_item_format_overlay("item-000001:format=jpeg", 2, "png").is_ok());
        assert!(validate_item_format_overlay("item-000001:format=png", 1, "png").is_err());
        assert!(validate_item_format_overlay("item-000001:format=gif", 1, "png").is_err());
        assert!(validate_item_format_overlay("item-000003:format=jpeg", 2, "png").is_err());
    }

    #[test]
    fn item_model_overlay_accepts_the_other_app_engine_only() {
        assert!(
            validate_item_model_overlay("item-000001:model=mflux-seedvr2-3b", 1, "lanczos").is_ok()
        );
        assert!(validate_item_model_overlay("item-000001:model=lanczos", 1, "lanczos").is_err());
        assert!(
            validate_item_model_overlay("item-000001:model=realplksr-nomos", 1, "lanczos").is_err()
        );
    }

    #[test]
    fn two_hundred_item_overlays_use_item_contract_before_argv_overflow() {
        let two_hundred_inputs = 200;
        let flags_before_overlays = 2 + two_hundred_inputs + 16;
        let three_overlay_kinds = 2 * 3 * two_hundred_inputs;
        assert!(
            flags_before_overlays + DESKTOP_BATCH_TRAILING_FLAG_COUNT
                <= MAX_DESKTOP_BATCH_ARGUMENTS
        );
        assert!(!desktop_batch_needs_item_contract(218, 6));
        assert!(desktop_batch_needs_item_contract(
            flags_before_overlays,
            three_overlay_kinds
        ));
        assert!(
            flags_before_overlays + three_overlay_kinds + DESKTOP_BATCH_TRAILING_FLAG_COUNT
                > MAX_DESKTOP_BATCH_ARGUMENTS
        );
    }

    #[test]
    fn writes_a_bounded_desktop_item_contract() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-item-contract-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let request = UpscaleBatchRequest {
            input_paths: Vec::new(),
            output_root: None,
            scale: None,
            output_format: None,
            engine_id: None,
            domain: None,
            treatment_profile: None,
            resume_batch: None,
            rerun_item_ids: Vec::new(),
            item_parameter_overlays: vec!["item-000001:sharpening=0.65".into()],
            item_geometry_overlays: vec!["item-000002:scale=4".into()],
            item_format_overlays: vec!["item-000003:format=jpeg".into()],
            item_model_overlays: Vec::new(),
            item_order: vec!["item-000002".into(), "item-000001".into()],
        };

        let path = write_desktop_item_contract(&root, &request).unwrap();
        let payload: serde_json::Value = serde_json::from_slice(&fs::read(&path).unwrap()).unwrap();
        assert_eq!(payload["schema_version"], 1);
        assert_eq!(payload["item_param"][0], "item-000001:sharpening=0.65");
        assert_eq!(payload["item_geometry"][0], "item-000002:scale=4");
        assert_eq!(payload["item_format"][0], "item-000003:format=jpeg");
        assert_eq!(payload["item_order"][0], "item-000002");
        fs::remove_dir_all(root).unwrap();
    }

    const TINY_PNG: &[u8] = &[
        137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 73, 72, 68, 82, 0, 0, 0, 1, 0, 0, 0, 1, 8, 2,
        0, 0, 0, 144, 119, 83, 222, 0, 0, 0, 12, 73, 68, 65, 84, 120, 156, 99, 248, 207, 192, 0, 0,
        3, 1, 1, 0, 201, 254, 146, 239, 0, 0, 0, 0, 73, 69, 78, 68, 174, 66, 96, 130,
    ];

    fn fixture_dirs(root: &Path) -> (PathBuf, PathBuf, PathBuf) {
        let evidence = root.join(".raster-upscale-evidence");
        let batch_dir = evidence.join("batch-1");
        let outputs = root.join("outputs");
        fs::create_dir_all(&batch_dir).unwrap();
        fs::create_dir_all(&outputs).unwrap();
        (
            evidence.canonicalize().unwrap(),
            batch_dir.canonicalize().unwrap(),
            outputs.canonicalize().unwrap(),
        )
    }

    fn write_named_bytes(directory: &Path, name: &str, bytes: &[u8]) -> PathBuf {
        let path = directory.join(name);
        fs::write(&path, bytes).unwrap();
        path.canonicalize().unwrap()
    }

    fn succeeded_item(
        item_id: &str,
        source_name: &str,
        delivered: &Path,
        format: &str,
        source_width: u32,
        source_height: u32,
        target_width: u32,
        target_height: u32,
        bit_depth: Option<u8>,
        execution: Option<serde_json::Value>,
    ) -> serde_json::Value {
        let hash = sha256_file(delivered, "fixture").unwrap();
        let path = delivered.display().to_string();
        let mut item = serde_json::json!({
            "input": {
                "item_id": item_id,
                "source_path": format!("/tmp/{source_name}"),
                "source_sha256": "0".repeat(64),
                "source_width": source_width,
                "source_height": source_height,
                "target_width": target_width,
                "target_height": target_height,
                "conflict_action": "rename"
            },
            "status": "succeeded",
            "delivered_output": path,
            "delivered_output_sha256": hash,
            "delivery": {
                "path": path,
                "sha256": hash,
                "format": format,
                "width": target_width,
                "height": target_height,
                "verification_status": "verified"
            },
            "attempts": []
        });
        if let Some(depth) = bit_depth {
            item["delivery"]["bit_depth"] = depth.into();
        }
        if let Some(execution) = execution {
            item["execution"] = execution;
        }
        item
    }

    fn write_batch_fixture(
        batch_dir: &Path,
        evidence: &Path,
        outputs: &Path,
        format: &str,
        bit_depth: Option<u8>,
        items: Vec<serde_json::Value>,
    ) {
        let mut spec = serde_json::json!({ "format": format });
        if let Some(depth) = bit_depth {
            spec["bit_depth"] = depth.into();
        }
        let batch = serde_json::json!({
            "batch_id": "batch-1",
            "model_id": "lanczos",
            "device": "cpu",
            "dtype": "uint8",
            "seed": null,
            "scale": 2.0,
            "output_root": evidence.display().to_string(),
            "output_directory": outputs.display().to_string(),
            "preserve_tree": false,
            "name_suffix": "-upscaled-2x",
            "conflict_policy": "rename",
            "delivery_spec": spec,
            "model_session": { "reproducibility_status": "pending" },
            "items": items
        });
        fs::write(
            batch_dir.join("batch.json"),
            serde_json::to_vec(&batch).unwrap(),
        )
        .unwrap();
        fs::write(batch_dir.join("job.json"), br#"{"state":"succeeded"}"#).unwrap();
    }

    fn lanczos_batch_request(
        input_paths: Vec<String>,
        output_root: &Path,
        item_parameter_overlays: Vec<String>,
        item_geometry_overlays: Vec<String>,
        item_format_overlays: Vec<String>,
        item_order: Vec<String>,
    ) -> UpscaleBatchRequest {
        UpscaleBatchRequest {
            input_paths,
            output_root: Some(output_root.display().to_string()),
            scale: Some(2),
            output_format: Some("png".into()),
            engine_id: Some(LANCZOS_ENGINE_ID.into()),
            domain: Some("document-text".into()),
            treatment_profile: Some("lanczos-faithful".into()),
            resume_batch: None,
            rerun_item_ids: Vec::new(),
            item_parameter_overlays,
            item_geometry_overlays,
            item_format_overlays,
            item_model_overlays: Vec::new(),
            item_order,
        }
    }

    #[test]
    fn reads_mixed_png_and_jpeg_deliveries_from_a_fixture_batch() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-g05-mixed-{nonce}"));
        let (evidence, batch_dir, outputs) = fixture_dirs(&root);
        let png = write_named_bytes(&outputs, "premiere-upscaled-2x.png", TINY_PNG);
        let jpeg = write_named_bytes(&outputs, "seconde-upscaled-2x.jpg", TINY_PNG);
        write_batch_fixture(
            &batch_dir,
            &evidence,
            &outputs,
            "png",
            Some(8),
            vec![
                succeeded_item(
                    "item-000001",
                    "premiere.png",
                    &png,
                    "png",
                    1,
                    1,
                    2,
                    2,
                    Some(8),
                    Some(serde_json::json!({
                        "source": "inherit",
                        "delivery_spec": { "format": "png", "bit_depth": 8 }
                    })),
                ),
                succeeded_item(
                    "item-000002",
                    "seconde.png",
                    &jpeg,
                    "jpeg",
                    1,
                    1,
                    2,
                    2,
                    None,
                    Some(serde_json::json!({
                        "source": "override",
                        "delivery_spec": { "format": "jpeg", "quality": 92 }
                    })),
                ),
            ],
        );

        let response = build_batch_response(&batch_dir, None, 0).unwrap();
        assert_eq!(response.status, "succeeded");
        assert_eq!(response.output_format, "png");
        assert_eq!(response.items[0].output_format, "png");
        assert_eq!(response.items[0].delivery_source, "inherit");
        assert_eq!(response.items[0].output_bit_depth, Some(8));
        assert_eq!(response.items[1].output_format, "jpeg");
        assert_eq!(response.items[1].delivery_source, "override");
        assert!(
            response.items[1]
                .output_path
                .as_deref()
                .is_some_and(|path| path.ends_with(".jpg"))
        );

        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn inspect_keeps_mixed_formats_when_a_jpeg_delivery_file_is_missing() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let missing_root = env::temp_dir().join(format!("raster-upscale-g14-missing-{nonce}"));
        let (evidence, batch_dir, outputs) = fixture_dirs(&missing_root);
        let png = write_named_bytes(&outputs, "premiere-upscaled-2x.png", TINY_PNG);
        let jpeg = write_named_bytes(&outputs, "seconde-upscaled-2x.jpg", TINY_PNG);
        write_batch_fixture(
            &batch_dir,
            &evidence,
            &outputs,
            "png",
            Some(8),
            vec![
                succeeded_item(
                    "item-000001",
                    "premiere.png",
                    &png,
                    "png",
                    1,
                    1,
                    2,
                    2,
                    Some(8),
                    Some(serde_json::json!({
                        "source": "inherit",
                        "delivery_spec": { "format": "png", "bit_depth": 8 }
                    })),
                ),
                succeeded_item(
                    "item-000002",
                    "seconde.png",
                    &jpeg,
                    "jpeg",
                    1,
                    1,
                    2,
                    2,
                    None,
                    Some(serde_json::json!({
                        "source": "override",
                        "delivery_spec": { "format": "jpeg", "quality": 92 }
                    })),
                ),
            ],
        );
        fs::remove_file(&jpeg).unwrap();

        let strict = build_batch_response(&batch_dir, None, 0).unwrap_err();
        assert!(strict.contains("inaccessible"));
        let inspected = build_inspect_batch_response(&batch_dir).unwrap();
        assert_eq!(inspected.items[0].output_format, "png");
        assert_eq!(inspected.items[1].output_format, "jpeg");
        assert_eq!(inspected.items[1].delivery_source, "override");
        assert!(inspected.items[1].output_path.is_none());
        assert!(
            inspected.items[1]
                .error
                .as_deref()
                .is_some_and(|error| error.contains("Relocaliser"))
        );

        fs::remove_dir_all(missing_root).unwrap();
    }

    #[test]
    fn inherits_v6_batch_format_when_item_execution_is_absent() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-g05-v6-{nonce}"));
        let (evidence, batch_dir, outputs) = fixture_dirs(&root);
        let png = write_named_bytes(&outputs, "affiche-upscaled-2x.png", TINY_PNG);
        write_batch_fixture(
            &batch_dir,
            &evidence,
            &outputs,
            "png",
            Some(8),
            vec![succeeded_item(
                "item-000001",
                "affiche.png",
                &png,
                "png",
                160,
                120,
                320,
                240,
                Some(8),
                None,
            )],
        );

        let response = build_batch_response(&batch_dir, None, 0).unwrap();
        assert_eq!(response.items[0].output_format, "png");
        assert_eq!(response.items[0].delivery_source, "inherited-batch");
        assert_eq!(response.items[0].output_bit_depth, Some(8));

        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn reads_webp_and_tiff_deliveries_by_extension() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-g05-ext-{nonce}"));
        let (evidence, batch_dir, outputs) = fixture_dirs(&root);
        let webp = write_named_bytes(&outputs, "affiche-upscaled-2x.webp", TINY_PNG);
        let tiff = write_named_bytes(&outputs, "scan-upscaled-2x.tif", TINY_PNG);
        write_batch_fixture(
            &batch_dir,
            &evidence,
            &outputs,
            "png",
            None,
            vec![
                succeeded_item(
                    "item-000001",
                    "affiche.png",
                    &webp,
                    "webp",
                    1,
                    1,
                    2,
                    2,
                    None,
                    Some(serde_json::json!({
                        "source": "override",
                        "delivery_spec": { "format": "webp" }
                    })),
                ),
                succeeded_item(
                    "item-000002",
                    "scan.png",
                    &tiff,
                    "tiff",
                    1,
                    1,
                    2,
                    2,
                    None,
                    Some(serde_json::json!({
                        "source": "override",
                        "delivery_spec": { "format": "tiff" }
                    })),
                ),
            ],
        );

        let response = build_batch_response(&batch_dir, None, 0).unwrap();
        assert_eq!(response.items[0].output_format, "webp");
        assert_eq!(response.items[1].output_format, "tiff");

        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn rejects_deliveries_that_break_the_item_contract() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-g05-reject-{nonce}"));
        let (evidence, batch_dir, outputs) = fixture_dirs(&root);
        let png = write_named_bytes(&outputs, "affiche-upscaled-2x.png", TINY_PNG);

        write_batch_fixture(
            &batch_dir,
            &evidence,
            &outputs,
            "png",
            None,
            vec![succeeded_item(
                "item-000001",
                "affiche.png",
                &png,
                "jpeg",
                1,
                1,
                2,
                2,
                None,
                Some(serde_json::json!({
                    "source": "override",
                    "delivery_spec": { "format": "jpeg" }
                })),
            )],
        );
        assert!(
            build_batch_response(&batch_dir, None, 0)
                .unwrap_err()
                .contains("preuve de livraison")
        );
        assert!(
            build_inspect_batch_response(&batch_dir)
                .unwrap_err()
                .contains("preuve de livraison")
        );

        let mut wrong_size = succeeded_item(
            "item-000001",
            "affiche.png",
            &png,
            "png",
            1,
            1,
            2,
            2,
            None,
            None,
        );
        wrong_size["delivery"]["width"] = 4.into();
        wrong_size["delivery"]["height"] = 4.into();
        write_batch_fixture(
            &batch_dir,
            &evidence,
            &outputs,
            "png",
            None,
            vec![wrong_size],
        );
        assert!(
            build_batch_response(&batch_dir, None, 0)
                .unwrap_err()
                .contains("dimensions livrées")
        );

        let mut mutated = succeeded_item(
            "item-000001",
            "affiche.png",
            &png,
            "png",
            1,
            1,
            2,
            2,
            None,
            None,
        );
        mutated["delivery"]["sha256"] = serde_json::json!("0".repeat(64));
        write_batch_fixture(&batch_dir, &evidence, &outputs, "png", None, vec![mutated]);
        assert!(
            build_batch_response(&batch_dir, None, 0)
                .unwrap_err()
                .contains("preuve de livraison")
        );
        assert!(
            build_inspect_batch_response(&batch_dir)
                .unwrap_err()
                .contains("preuve de livraison")
        );

        let outside = write_named_bytes(&root, "stolen.png", TINY_PNG);
        let wrong_path = succeeded_item(
            "item-000001",
            "affiche.png",
            &outside,
            "png",
            1,
            1,
            2,
            2,
            None,
            None,
        );
        write_batch_fixture(
            &batch_dir,
            &evidence,
            &outputs,
            "png",
            None,
            vec![wrong_path],
        );
        assert!(
            build_batch_response(&batch_dir, None, 0)
                .unwrap_err()
                .contains("sortie")
        );

        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn two_hundred_mixed_overlays_use_the_production_item_contract() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-g07-200-{nonce}"));
        let inputs_dir = root.join("inputs");
        fs::create_dir_all(&inputs_dir).unwrap();
        let mut input_paths = Vec::with_capacity(200);
        let mut item_parameter_overlays = Vec::with_capacity(200);
        let mut item_geometry_overlays = Vec::with_capacity(200);
        let mut item_format_overlays = Vec::with_capacity(200);
        for index in 1..=200 {
            let path = inputs_dir.join(format!("img-{index:03}.png"));
            fs::write(&path, TINY_PNG).unwrap();
            input_paths.push(path.display().to_string());
            let item_id = format!("item-{index:06}");
            item_parameter_overlays.push(format!("{item_id}:sharpening=0.65"));
            item_geometry_overlays.push(format!("{item_id}:scale=4"));
            item_format_overlays.push(format!("{item_id}:format=jpeg"));
        }
        let execution = build_new_batch_execution(&lanczos_batch_request(
            input_paths,
            &root,
            item_parameter_overlays,
            item_geometry_overlays,
            item_format_overlays,
            Vec::new(),
        ))
        .unwrap();
        assert!(execution.arguments.len() <= MAX_DESKTOP_BATCH_ARGUMENTS);
        assert!(
            execution
                .arguments
                .iter()
                .any(|flag| flag == "--item-contract")
        );
        assert!(
            !execution
                .arguments
                .iter()
                .any(|flag| flag == "--item-param")
        );
        assert!(
            !execution
                .arguments
                .iter()
                .any(|flag| flag == "--item-format")
        );
        let contract_index = execution
            .arguments
            .iter()
            .position(|flag| flag == "--item-contract")
            .unwrap();
        let contract_path = Path::new(&execution.arguments[contract_index + 1]);
        assert!(contract_path.is_file());
        let encoded = fs::read(contract_path).unwrap();
        assert!(encoded.len() <= 256 * 1024);
        let payload: serde_json::Value = serde_json::from_slice(&encoded).unwrap();
        assert_eq!(payload["item_format"].as_array().unwrap().len(), 200);
        assert_eq!(payload["item_geometry"].as_array().unwrap().len(), 200);
        assert_eq!(payload["item_param"][0], "item-000001:sharpening=0.65");
        assert_eq!(payload["item_format"][199], "item-000200:format=jpeg");

        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn a_small_batch_keeps_overlays_on_argv() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-g07-one-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let input = write_named_bytes(&root, "affiche.png", TINY_PNG);
        let execution = build_new_batch_execution(&lanczos_batch_request(
            vec![input.display().to_string()],
            &root,
            vec!["item-000001:sharpening=0.65".into()],
            vec!["item-000001:scale=4".into()],
            vec!["item-000001:format=jpeg".into()],
            Vec::new(),
        ))
        .unwrap();
        assert!(
            !execution
                .arguments
                .iter()
                .any(|flag| flag == "--item-contract")
        );
        assert!(
            execution
                .arguments
                .iter()
                .any(|flag| flag == "--item-param")
        );
        assert!(
            execution
                .arguments
                .iter()
                .any(|flag| flag == "--item-format")
        );

        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn two_hundred_and_one_inputs_are_refused_before_launch() {
        let paths = (0..201)
            .map(|index| format!("/tmp/img-{index}.png"))
            .collect();
        let error = build_new_batch_execution(&lanczos_batch_request(
            paths,
            Path::new("/tmp"),
            Vec::new(),
            Vec::new(),
            Vec::new(),
            Vec::new(),
        ))
        .map(|_| ())
        .unwrap_err();
        assert!(error.contains("1 et 200"));
    }

    #[test]
    fn an_overlay_beyond_the_file_is_refused_before_launch() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-g07-bound-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let input = write_named_bytes(&root, "affiche.png", TINY_PNG);
        let error = build_new_batch_execution(&lanczos_batch_request(
            vec![input.display().to_string()],
            &root,
            Vec::new(),
            Vec::new(),
            vec!["item-000002:format=jpeg".into()],
            Vec::new(),
        ))
        .map(|_| ())
        .unwrap_err();
        assert!(error.contains("hors de la file"));
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn visual_item_order_is_forwarded_to_the_scheduler() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-g08-order-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let first = write_named_bytes(&root, "a.png", TINY_PNG);
        let second = write_named_bytes(&root, "b.png", TINY_PNG);
        let execution = build_new_batch_execution(&lanczos_batch_request(
            vec![first.display().to_string(), second.display().to_string()],
            &root,
            Vec::new(),
            Vec::new(),
            Vec::new(),
            vec!["item-000002".into(), "item-000001".into()],
        ))
        .unwrap();
        let order_index = execution
            .arguments
            .iter()
            .position(|flag| flag == "--item-order")
            .unwrap();
        assert_eq!(
            execution.arguments[order_index + 1],
            "item-000002,item-000001"
        );
        assert_eq!(
            execution.arguments[order_index + 1]
                .split(',')
                .collect::<Vec<_>>(),
            ["item-000002", "item-000001"]
        );

        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn resolves_the_packaged_sidecar_next_to_the_macos_executable() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-sidecar-resolution-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let executable = root.join("raster-upscale-evidence-app");
        let sidecar = root.join("raster-upscale-sidecar");
        fs::write(&executable, b"app").unwrap();
        fs::write(&sidecar, b"sidecar").unwrap();

        assert_eq!(
            bundled_runtime_for_executable(&executable).unwrap(),
            Some(sidecar.clone())
        );
        let interpreter = Interpreter {
            program: sidecar.into_os_string(),
            label: "sidecar Python intégré".into(),
            source: "sidecar intégré".into(),
        };
        assert_eq!(interpreter_working_directory(&interpreter), root);

        fs::remove_dir_all(interpreter_working_directory(&interpreter)).unwrap();
    }

    #[test]
    fn resolves_the_ready_to_run_macos_runtime() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-onedir-resolution-{nonce}"));
        let contents = root.join("Raster Upscale.app/Contents");
        let macos = contents.join("MacOS");
        let runtime = contents.join("Helpers/Raster Runtime.app");
        fs::create_dir_all(&macos).unwrap();
        fs::create_dir_all(runtime.join("Contents/MacOS")).unwrap();
        let executable = macos.join("raster-upscale-evidence-app");
        let sidecar = runtime.join("Contents/MacOS/raster-upscale-sidecar");
        fs::write(&executable, b"app").unwrap();
        fs::write(&sidecar, b"sidecar").unwrap();
        let resolved = bundled_runtime_for_executable(&executable).unwrap();
        // A stale old-layout binary cannot mask an incomplete new runtime.
        fs::write(macos.join("raster-upscale-sidecar"), b"old sidecar").unwrap();
        assert_eq!(
            bundled_runtime_for_executable(&executable).unwrap(),
            Some(sidecar.clone())
        );
        fs::remove_file(&sidecar).unwrap();
        assert!(
            bundled_runtime_for_executable(&executable)
                .unwrap_err()
                .contains("incomplet")
        );
        fs::remove_dir_all(&runtime).unwrap();
        fs::remove_file(macos.join("raster-upscale-sidecar")).unwrap();
        assert!(
            bundled_runtime_for_executable(&executable)
                .unwrap_err()
                .contains("absent")
        );
        assert!(
            bundled_runtime_for_executable(&root.join("target/debug/app"))
                .unwrap()
                .is_none()
        );
        fs::remove_dir_all(root).unwrap();
        assert_eq!(resolved, Some(sidecar));
    }

    #[cfg(unix)]
    fn exit_status(code: i32) -> ExitStatus {
        use std::os::unix::process::ExitStatusExt;
        ExitStatus::from_raw(code << 8)
    }

    #[test]
    fn rejects_a_profile_domain_not_declared_by_the_engine() {
        assert_eq!(
            validated_recipe_domain(LANCZOS_ENGINE_ID, "illustration-screen").unwrap(),
            "illustration-screen"
        );
        assert!(
            validated_recipe_domain(MFLUX_ENGINE_ID, "illustration-screen")
                .unwrap_err()
                .contains("ne déclare pas")
        );
    }

    #[test]
    #[cfg(unix)]
    fn stops_a_runtime_probe_that_exceeds_its_deadline() {
        let mut command = Command::new("/bin/sleep");
        command.arg("1");
        let started = Instant::now();
        let error =
            run_command_with_timeout(&mut command, Duration::from_millis(25), "runtime de test")
                .unwrap_err();
        assert!(error.contains("a dépassé"));
        assert!(started.elapsed() < Duration::from_millis(500));
    }

    #[test]
    #[cfg(unix)]
    fn cancels_a_read_only_preview_before_spawn_and_while_running() {
        let tasks = UpscaleTasks::default();
        let _guard = tasks.reserve("cancel-preview").unwrap();
        let cancellation = tasks.clone();
        let cancel_thread = thread::spawn(move || {
            thread::sleep(Duration::from_millis(75));
            assert!(matches!(
                cancellation.request_cancel("cancel-preview").unwrap(),
                CancelRequest::PendingSpawn
            ));
        });
        let started = Instant::now();
        let error = run_command_with_timeout_and_cancel(
            Command::new("/bin/sleep").arg("5"),
            Duration::from_secs(10),
            "test",
            Some((&tasks, "cancel-preview")),
        )
        .unwrap_err();
        cancel_thread.join().unwrap();
        assert!(error.contains("annulée"));
        assert!(started.elapsed() < Duration::from_secs(2));
        // An already cancelled request must never spawn even an invalid program.
        let error = run_command_with_timeout_and_cancel(
            &mut Command::new("/nonexistent-preview-test"),
            Duration::from_secs(10),
            "test",
            Some((&tasks, "cancel-preview")),
        )
        .unwrap_err();
        assert!(error.contains("annulée"));
    }

    #[test]
    #[cfg(target_os = "macos")]
    fn reads_the_mac_unified_memory_capacity() {
        assert!(host_total_memory_bytes().is_some_and(|bytes| bytes > 1_000_000_000));
    }

    #[test]
    fn exposes_the_typed_persistent_controller_in_the_runtime_probe() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let controller = DesktopController::default();
        let probe = build_runtime_probe(&controller);
        let payload = serde_json::to_value(&probe).unwrap();

        assert!(probe.available, "{}", probe.detail);
        assert_eq!(payload["controller"]["available"], true);
        assert_eq!(payload["controller"]["protocolVersion"], 1);
        assert_eq!(payload["controller"]["generation"], 1);
        assert_eq!(payload["controller"]["restartCount"], 0);
        assert_eq!(payload["controller"]["recovered"], false);
        assert_eq!(payload["controller"]["coreVersion"], payload["version"]);
        assert!(payload["controller"].get("processId").is_none());
        assert!(payload["controller"].get("controllerId").is_none());
    }

    fn support_test_probe() -> RuntimeProbe {
        RuntimeProbe {
            available: true,
            version: Some("0.5.0".into()),
            interpreter: Some("/Users/alice/private/.venv/bin/python".into()),
            source: Some("RASTER_UPSCALE_PYTHON".into()),
            total_memory_bytes: Some(32 * 1024 * 1024 * 1024),
            detail: "token=top-secret /Users/alice/private".into(),
            controller: DesktopControllerProbe::unavailable(),
            engines: vec![
                UpscaleEngineProbe {
                    source: None,
                    engine_id: LANCZOS_ENGINE_ID.into(),
                    label: "Fidèle · Lanczos".into(),
                    available: true,
                    experimental: false,
                    runtime_id: "pillow-lanczos".into(),
                    provider: "pillow-cpu".into(),
                    device: "cpu".into(),
                    dtype: "uint8".into(),
                    detail: "CPU via /Users/alice/private".into(),
                },
                UpscaleEngineProbe {
                    source: None,
                    engine_id: MFLUX_ENGINE_ID.into(),
                    label: "Détails IA · MLX".into(),
                    available: false,
                    experimental: true,
                    runtime_id: "mflux-seedvr2".into(),
                    provider: "mlx-metal".into(),
                    device: "mlx".into(),
                    dtype: "fp16-q8".into(),
                    detail: "runtime MLX absent dans /Users/alice/private".into(),
                },
            ],
        }
    }

    #[test]
    fn builds_a_share_safe_allowlisted_support_diagnostic() {
        let document = build_support_diagnostic(&support_test_probe()).unwrap();
        let serialized = serde_json::to_string_pretty(&document).unwrap();

        assert_eq!(document.schema_version, 1);
        assert_eq!(document.document_type, "support-diagnostic");
        assert_eq!(
            document.application.runtime_source_class,
            "configured-environment"
        );
        assert_eq!(document.runtime.status, "degraded");
        assert_eq!(
            document.runtime.engines[1].reason_code,
            Some("optional-runtime-missing")
        );
        assert_eq!(document.privacy.status, "verified");
        assert_eq!(document.diagnostic_id.len(), 64);
        assert!(!serialized.contains("/Users/alice"));
        assert!(!serialized.contains("top-secret"));
        assert!(!serialized.contains("interpreter"));
        assert!(!serialized.contains("\"detail\":"));
    }

    #[test]
    fn fails_closed_when_an_allowlisted_support_value_is_unsafe() {
        let mut probe = support_test_probe();
        probe.engines[0].engine_id = "/Users/alice/private".into();

        assert!(
            build_support_diagnostic(&probe)
                .unwrap_err()
                .contains("non partageable")
        );
    }

    #[test]
    fn exports_a_coded_diagnostic_when_the_core_runtime_is_unavailable() {
        let probe = RuntimeProbe {
            available: false,
            version: None,
            interpreter: None,
            source: None,
            total_memory_bytes: Some(16 * 1024 * 1024 * 1024),
            detail: "interpréteur configuré introuvable : /Users/alice/private".into(),
            controller: DesktopControllerProbe::unavailable(),
            engines: Vec::new(),
        };

        let document = build_support_diagnostic(&probe).unwrap();
        let serialized = serde_json::to_string(&document).unwrap();

        assert!(!document.runtime.core_available);
        assert_eq!(document.runtime.status, "unavailable");
        assert_eq!(
            document.runtime.core_reason_code,
            Some("configured-runtime-missing")
        );
        assert!(document.runtime.engines.is_empty());
        assert!(!serialized.contains("/Users/alice"));
    }

    #[test]
    #[cfg(unix)]
    fn writes_support_diagnostics_atomically_with_private_permissions() {
        use std::os::unix::fs::{PermissionsExt, symlink};

        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-support-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let destination = root.join("diagnostic.json");

        let exported = write_support_diagnostic(&destination, &support_test_probe()).unwrap();
        let payload: serde_json::Value =
            serde_json::from_slice(&fs::read(&destination).unwrap()).unwrap();

        assert_eq!(exported.file_name, "diagnostic.json");
        assert_eq!(payload["diagnostic_id"], exported.diagnostic_id);
        assert_eq!(payload["privacy"]["status"], "verified");
        assert_eq!(
            fs::metadata(&destination).unwrap().permissions().mode() & 0o777,
            0o600
        );
        assert!(fs::read_dir(&root).unwrap().all(|entry| {
            !entry
                .unwrap()
                .file_name()
                .to_string_lossy()
                .ends_with(".tmp")
        }));

        fs::remove_file(&destination).unwrap();
        let target = root.join("target.json");
        fs::write(&target, b"{}").unwrap();
        symlink(&target, &destination).unwrap();
        assert!(
            write_support_diagnostic(&destination, &support_test_probe())
                .unwrap_err()
                .contains("lien symbolique")
        );
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn accepts_only_supported_image_extensions() {
        assert_eq!(image_extension(Path::new("photo.JPEG")).unwrap(), "jpeg");
        assert!(image_extension(Path::new("notes.txt")).is_err());
        assert_eq!(validated_output_format("WebP").unwrap(), "webp");
        assert!(validated_output_format("gif").is_err());
    }

    #[test]
    fn names_only_recipe_contracts_supported_by_the_macos_app() {
        assert_eq!(
            suggested_recipe_name("lanczos-faithful", "archive").unwrap(),
            "raster-upscale-archive-lanczos-faithful.recipe.json"
        );
        assert!(suggested_recipe_name("seedvr2-balanced", "archive").is_err());
        assert!(suggested_recipe_name("unknown", "photo").is_err());
    }

    #[test]
    fn accepts_only_exact_macos_treatment_profiles() {
        let (model, intent, parameters) =
            recipe_execution_contract("lanczos-crisp", "archive").unwrap();
        assert_eq!(model, LANCZOS_ENGINE_ID);
        assert_eq!(intent, "restore");
        assert_eq!(parameters, ["reducing_gap=3.0", "sharpening=0.65"]);
        assert!(recipe_execution_contract("seedvr2-balanced", "archive").is_err());

        let exact = serde_json::from_value(serde_json::json!({
            "reducing_gap": 3.0,
            "sharpening": 0.65
        }))
        .unwrap();
        assert_eq!(
            treatment_profile_from_recipe(LANCZOS_ENGINE_ID, "restore", &exact).unwrap(),
            "lanczos-crisp"
        );
        let altered = serde_json::from_value(serde_json::json!({
            "reducing_gap": 3.0,
            "sharpening": 0.5
        }))
        .unwrap();
        assert!(treatment_profile_from_recipe(LANCZOS_ENGINE_ID, "restore", &altered).is_err());
    }

    #[test]
    fn exposes_a_bounded_model_catalog_without_protocol_fixtures() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }

        let catalog = list_model_catalog_blocking(&DesktopController::default()).unwrap();
        let ids = catalog
            .models
            .iter()
            .map(|item| item.id.as_str())
            .collect::<HashSet<_>>();
        let lanczos = catalog
            .models
            .iter()
            .find(|item| item.id == LANCZOS_ENGINE_ID)
            .unwrap();

        assert_eq!(catalog.count, catalog.models.len());
        assert!(catalog.count >= 2);
        assert!(catalog.cache_size_bytes > 0);
        assert!(catalog.free_space_bytes > 0);
        assert!(!ids.contains("worker-reference"));
        assert!(!ids.contains("worker-reference-persistent"));
        assert!(lanczos.app_supported);
        assert!(lanczos.readiness.runtime_ready);
        assert_eq!(lanczos.display_name, "Lanczos reference");
        assert!(catalog.models.iter().all(|item| {
            item.model_contract.family != "protocol-fixture"
                && item.readiness.model_id == item.id
                && valid_catalog_id(&item.id)
        }));
    }

    #[test]
    fn reports_an_unmanaged_reference_model_without_claiming_integrity() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }

        let verification = verify_model_assets_blocking(LANCZOS_ENGINE_ID).unwrap();

        assert_eq!(verification.model_id, LANCZOS_ENGINE_ID);
        assert!(!verification.valid);
        assert_eq!(verification.statuses.len(), 1);
        assert_eq!(verification.statuses[0].state, "unmanaged");
        assert!(verification.statuses[0].asset_id.is_none());
    }

    #[test]
    fn accepts_only_a_hash_verified_local_model_installation() {
        let expected_hash = "a".repeat(64);
        let result = ModelAssetInstallationSnapshot {
            model_id: MFLUX_ENGINE_ID.into(),
            asset_id: "seedvr2-transformer".into(),
            status: ModelVerificationAssetStatus {
                model_id: MFLUX_ENGINE_ID.into(),
                asset_id: Some("seedvr2-transformer".into()),
                state: "valid".into(),
                expected_sha256: Some(expected_hash.clone()),
                actual_sha256: Some(expected_hash),
                expected_size_bytes: Some(42),
                actual_size_bytes: Some(42),
                reason: None,
            },
        };

        assert!(checked_model_installation(result, MFLUX_ENGINE_ID, "seedvr2-transformer").is_ok());
    }

    #[test]
    fn builds_only_the_allowlisted_macos_model_download_contract() {
        let arguments = model_asset_download_arguments(
            MFLUX_ENGINE_ID,
            "seedvr2-transformer",
            "Apache-2.0",
            true,
        )
        .unwrap();

        assert_eq!(
            arguments,
            [
                "models",
                "fetch-asset",
                MFLUX_ENGINE_ID,
                "seedvr2-transformer",
                "--accept-license",
                "Apache-2.0",
                "--force",
                "--json",
                "--progress",
                "jsonl",
            ]
        );
        assert!(
            model_asset_download_arguments("realplksr-x4", "weights", "Apache-2.0", false,)
                .is_err()
        );
        assert!(
            model_asset_download_arguments(MFLUX_ENGINE_ID, "seedvr2-vae", "MIT", false,).is_err()
        );
    }

    #[test]
    fn accepts_only_a_matching_local_model_removal() {
        let removal = ModelRemovalSnapshot {
            model_id: MFLUX_ENGINE_ID.into(),
            removed: true,
        };

        assert!(checked_model_removal(removal, MFLUX_ENGINE_ID).is_ok());
        assert!(
            checked_model_removal(
                ModelRemovalSnapshot {
                    model_id: "another-model".into(),
                    removed: false,
                },
                MFLUX_ENGINE_ID,
            )
            .is_err()
        );
    }

    #[test]
    fn validates_and_writes_only_bounded_png_comparison_exports() {
        assert_eq!(
            validated_comparison_export_name("affiche-comparaison.png").unwrap(),
            "affiche-comparaison.png"
        );
        assert!(validated_comparison_export_name("../ailleurs.png").is_err());
        assert!(validated_comparison_export_name("capture.jpg").is_err());

        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-export-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let destination = root.join("comparaison.png");
        let bytes = PNG_SIGNATURE
            .iter()
            .copied()
            .chain([0, 0, 0, 0])
            .collect::<Vec<_>>();
        assert_eq!(
            write_comparison_png(&destination, &bytes).unwrap(),
            destination.canonicalize().unwrap()
        );
        assert_eq!(fs::read(&destination).unwrap(), bytes);
        assert!(write_comparison_png(&root.join("fausse.png"), b"not-png").is_err());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn evicts_old_comparison_previews_without_removing_active_files() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-preview-prune-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let first = root.join("a.png");
        let second = root.join("b.png");
        let active = root.join("c.png");
        fs::write(&first, [1_u8; 4]).unwrap();
        fs::write(&second, [2_u8; 4]).unwrap();
        fs::write(&active, [3_u8; 4]).unwrap();

        prune_comparison_preview_cache(&root, &HashSet::from([active.clone()]), 8, 2).unwrap();

        assert!(!first.exists());
        assert!(second.exists());
        assert!(active.exists());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    #[cfg(target_os = "macos")]
    fn creates_and_reuses_a_real_bounded_macos_comparison_preview() {
        let _runtime_guard = crate::local_runtime_test_guard();
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-preview-real-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let source = root.join("large.png");
        let fixture = Path::new(env!("CARGO_MANIFEST_DIR")).join(
            "../public/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png",
        );
        let output = Command::new("/usr/bin/sips")
            .args(["--resampleHeightWidth", "3000", "4000"])
            .arg(&fixture)
            .arg("--out")
            .arg(&source)
            .output()
            .unwrap();
        assert!(output.status.success(), "{}", bounded_text(&output.stderr));
        let cache = comparison_preview_cache_directory(&root).unwrap();

        let created = prepare_comparison_preview_at(&source, &cache).unwrap();
        let reused = prepare_comparison_preview_at(&source, &cache).unwrap();

        assert!(created.optimized);
        assert!(!created.cache_hit);
        assert_eq!(
            (created.preview_width, created.preview_height),
            (3072, 2304)
        );
        assert_eq!(created.preview_path, reused.preview_path);
        assert!(reused.cache_hit);
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn keeps_source_and_output_in_the_batch_preview_scope() {
        assert_eq!(
            batch_preview_paths("/images/source.png", Some("/results/output.png"))
                .collect::<Vec<_>>(),
            vec!["/images/source.png", "/results/output.png"]
        );
        assert_eq!(
            batch_preview_paths("/images/pending.png", None).collect::<Vec<_>>(),
            vec!["/images/pending.png"]
        );
    }

    #[test]
    fn exposes_only_finite_top_level_quality_axes() {
        let metrics = BTreeMap::from([
            ("psnr".into(), serde_json::json!(31.25)),
            ("roi_metrics".into(), serde_json::json!({ "centre": 0.9 })),
            ("missing".into(), serde_json::Value::Null),
        ]);

        assert_eq!(
            scalar_quality_metrics(&metrics),
            BTreeMap::from([("psnr".into(), 31.25)])
        );
    }

    #[cfg(unix)]
    fn machine_stdout(stdout: &str, code: i32) -> Output {
        Output {
            status: exit_status(code),
            stdout: stdout.as_bytes().to_vec(),
            stderr: Vec::new(),
        }
    }

    #[cfg(unix)]
    fn parse_batch_envelope(
        stdout: &str,
        code: i32,
    ) -> Result<MachineEnvelope<BatchRunResult>, String> {
        parse_machine_envelope(&machine_stdout(stdout, code))
    }

    #[cfg(unix)]
    fn machine_ui_error(envelope: &MachineEnvelope<BatchRunResult>) -> String {
        envelope.error.as_ref().map_or_else(
            || "le traitement local a échoué sans détail".into(),
            |error| format!("{} : {}", error.code, error.message),
        )
    }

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
    fn reports_a_rejected_python_preflight_without_demanding_success_fields() {
        let _runtime_guard = crate::local_runtime_test_guard();
        let python = repo_root().join(".venv/bin/python");
        if !python.is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-preflight-envelope-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let source = write_named_bytes(&root, "input.png", TINY_PNG);
        let proofs = root.join("proofs");
        let outputs = root.join("outputs");
        let output = Command::new(&python)
            .args([
                "-m",
                "raster_upscale",
                "batch",
                "run",
                source.to_str().unwrap(),
                "--model",
                "lanczos",
                "--device",
                "cuda",
                "--dtype",
                "uint8",
                "--scale",
                "2",
                "--output-root",
                proofs.to_str().unwrap(),
                "--output-dir",
                outputs.to_str().unwrap(),
                "--json",
                "--progress",
                "off",
            ])
            .current_dir(&root)
            .output()
            .unwrap();
        assert_eq!(
            output.status.code(),
            Some(2),
            "{}",
            bounded_text(&output.stderr)
        );
        let envelope: MachineEnvelope<BatchRunResult> = parse_machine_envelope(&output).unwrap();
        assert_eq!(envelope.status, "failed");
        assert!(envelope.result.is_none());
        let message = machine_ui_error(&envelope);
        assert!(message.starts_with("preflight.failed : "));
        assert!(!message.contains("missing field"));
        assert!(!proofs.exists());
        assert!(!outputs.exists());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    #[cfg(unix)]
    fn maps_batch_inventory_to_camel_case_without_raising_the_item_cap() {
        let stdout = br#"{"status":"partial","result":{"items":[{"path":"/photos/a/keep.png","relative_source":"a/keep.png"}],"rejections":[{"path":"/photos/alias.png","code":"symlink","message":"Batch input cannot be a symbolic link: /photos/alias.png"}],"truncated":false,"recursive":true,"limit":200,"visited":2},"error":null}"#;
        let output = Output {
            status: exit_status(0),
            stdout: stdout.to_vec(),
            stderr: Vec::new(),
        };
        let envelope: MachineEnvelope<BatchInventoryMachineResult> =
            parse_machine_envelope(&output).unwrap();
        let inventory = checked_batch_folder_inventory(envelope.result.unwrap()).unwrap();
        let json = serde_json::to_value(&inventory).unwrap();
        assert_eq!(json["items"][0]["relativeSource"], "a/keep.png");
        assert_eq!(json["rejections"][0]["code"], "symlink");
        assert_eq!(inventory.items.len(), 1);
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

    #[test]
    fn remembers_cancellation_requested_before_process_spawn() {
        let tasks = UpscaleTasks::default();
        let guard = tasks.reserve("operation").unwrap();

        assert!(matches!(
            tasks.request_cancel("operation").unwrap(),
            CancelRequest::PendingSpawn
        ));
        assert!(tasks.attach_pid("operation", 42).unwrap());
        drop(guard);
        assert!(matches!(
            tasks.request_cancel("operation").unwrap(),
            CancelRequest::Missing
        ));
    }

    #[test]
    fn delays_a_pause_requested_before_spawn_until_python_is_ready() {
        let tasks = UpscaleTasks::default();
        let guard = tasks.reserve("operation").unwrap();

        assert!(matches!(
            tasks.request_pause("operation").unwrap(),
            PauseRequest::PendingReady
        ));
        assert!(!tasks.attach_pid("operation", 42).unwrap());
        assert!(matches!(
            tasks.mark_control_ready("operation").unwrap(),
            ReadyControl::Pause(42)
        ));
        assert!(matches!(
            tasks.mark_control_ready("operation").unwrap(),
            ReadyControl::None
        ));
        drop(guard);
        assert!(matches!(
            tasks.request_pause("operation").unwrap(),
            PauseRequest::Missing
        ));
    }

    #[test]
    fn cancellation_wins_over_a_pending_pause() {
        let tasks = UpscaleTasks::default();
        let _guard = tasks.reserve("operation").unwrap();

        assert!(matches!(
            tasks.request_pause("operation").unwrap(),
            PauseRequest::PendingReady
        ));
        assert!(matches!(
            tasks.request_cancel("operation").unwrap(),
            CancelRequest::PendingSpawn
        ));
        assert!(!matches!(
            tasks.mark_control_ready("operation").unwrap(),
            ReadyControl::Pause(_)
        ));
    }

    #[test]
    fn accepts_only_a_verified_single_root_for_mflux_assets() {
        let readiness = ModelReadiness {
            installed: true,
            verified: true,
            runtime_ready: true,
            runtime_detail: "ready".into(),
            assets: vec![
                ModelAssetReadiness {
                    required: true,
                    state: "verified".into(),
                    path: Some("/tmp/seedvr2/transformer.safetensors".into()),
                },
                ModelAssetReadiness {
                    required: true,
                    state: "verified".into(),
                    path: Some("/tmp/seedvr2/vae.safetensors".into()),
                },
            ],
        };
        assert_eq!(
            verified_mflux_model_root(&readiness).unwrap(),
            PathBuf::from("/tmp/seedvr2")
        );

        let mut split_assets = readiness;
        split_assets.assets[1].path = Some("/tmp/other/vae.safetensors".into());
        assert!(verified_mflux_model_root(&split_assets).is_err());
    }

    #[test]
    fn forces_the_mflux_parent_process_offline() {
        let interpreter = Interpreter {
            program: OsString::from("/tmp/mflux/bin/python"),
            label: "fixture".into(),
            source: "fixture".into(),
        };
        let environment = mflux_parent_environment(&interpreter)
            .into_iter()
            .collect::<BTreeMap<_, _>>();
        assert_eq!(
            environment.get(&OsString::from("HF_HUB_OFFLINE")),
            Some(&OsString::from("1"))
        );
        assert_eq!(
            environment.get(&OsString::from("TRANSFORMERS_OFFLINE")),
            Some(&OsString::from("1"))
        );
        assert_eq!(
            environment.get(&OsString::from("RASTER_UPSCALE_MFLUX_PYTHON")),
            Some(&OsString::from("/tmp/mflux/bin/python"))
        );
    }

    #[test]
    #[cfg(unix)]
    fn interrupts_a_running_local_process_with_sigint() {
        use std::os::unix::process::ExitStatusExt;

        let mut child = Command::new("sleep").arg("10").spawn().unwrap();
        interrupt_process(child.id()).unwrap();
        let status = child.wait().unwrap();

        assert!(!status.success());
        assert_eq!(status.signal(), Some(libc::SIGINT));
    }

    #[test]
    fn executes_the_real_local_lanczos_lane_when_the_project_runtime_exists() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let output_root = env::temp_dir().join(format!("raster-upscale-ui-{nonce}"));
        fs::create_dir_all(&output_root).unwrap();
        let canonical_output_root = output_root.canonicalize().unwrap();
        let input_path = repo_root().join(
            "app/public/fixtures/evidence-root/benchmarks/macos-fixture/runs/\
             macos-text-01/artifacts/output-preview.png",
        );
        let tasks = UpscaleTasks::default();
        let task_guard = tasks.reserve("test-operation").unwrap();
        let response = run_upscale_blocking(
            UpscaleRequest {
                name_template: None,
                input_path: input_path.display().to_string(),
                output_root: output_root.display().to_string(),
                scale: Some(2),
                geometry: None,
                expected_plan_hash: None,
                output_format: "png".into(),
                engine_id: LANCZOS_ENGINE_ID.into(),
                domain: "illustration-screen".into(),
                treatment_profile: "lanczos-faithful".into(),
            },
            "test-operation".into(),
            Channel::new(|_| Ok(())),
            tasks,
            DesktopController::default(),
            task_guard,
        )
        .unwrap();

        assert_eq!(response.status, "succeeded");
        assert_eq!(response.scale, Some(2));
        assert!(Path::new(&response.output_path).is_file());
        assert!(Path::new(&response.job_journal).is_file());
        assert_eq!(response.runtime.device.as_deref(), Some("cpu"));
        assert_eq!(response.output_format, "png");
        assert_eq!(response.engine_id, LANCZOS_ENGINE_ID);
        assert_eq!(response.intent.as_deref(), Some("faithful"));
        assert_eq!(response.domain.as_deref(), Some("illustration-screen"));
        assert_eq!((response.output_width, response.output_height), (320, 240));
        assert!(
            response
                .output_path
                .ends_with("output-preview-upscaled-2x.png")
        );
        assert!(
            response
                .delivery_verification_status
                .starts_with("verified")
        );
        assert!(
            Path::new(&response.run_directory)
                .starts_with(canonical_output_root.join(".raster-upscale-evidence"))
        );

        let inspected = build_upscale_inspection(&response.run_directory).unwrap();
        assert_eq!(inspected.result.run_id, response.run_id);
        assert_eq!(inspected.result.output_path, response.output_path);
        assert_eq!(inspected.source.path, input_path.display().to_string());
        assert_eq!(
            inspected.output_root,
            canonical_output_root.display().to_string()
        );
        assert!(inspected.result.duration_ms > 0);
        assert_eq!(response.duration_ms, inspected.result.duration_ms);

        let registry_root = canonical_output_root.join("app-local-data");
        write_latest_upscale_run_pointer(&registry_root, Path::new(&response.run_directory))
            .unwrap();
        let pointer = read_latest_upscale_run_pointer(&registry_root)
            .unwrap()
            .unwrap();
        assert_eq!(pointer.schema_version, 1);
        assert_eq!(pointer.run_directory, response.run_directory);
        let discovered = discover_latest_upscale_run_at(&registry_root, None)
            .unwrap()
            .unwrap();
        assert_eq!(discovered.result.run_id, response.run_id);
        assert_eq!(discovered.result.output_path, response.output_path);
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            assert_eq!(
                fs::metadata(registry_root.join(LATEST_UPSCALE_RUN_POINTER_FILE))
                    .unwrap()
                    .permissions()
                    .mode()
                    & 0o777,
                0o600
            );
        }
        assert!(fs::read_dir(&registry_root).unwrap().all(|entry| {
            !entry
                .unwrap()
                .file_name()
                .to_string_lossy()
                .ends_with(".tmp")
        }));
        assert!(forget_latest_upscale_run_at(&registry_root).unwrap());
        assert!(!forget_latest_upscale_run_at(&registry_root).unwrap());
        let migrated =
            discover_latest_upscale_run_at(&registry_root, Some(&response.run_directory))
                .unwrap()
                .unwrap();
        assert_eq!(migrated.result.run_id, response.run_id);
        assert!(
            registry_root
                .join(LATEST_UPSCALE_RUN_POINTER_FILE)
                .is_file()
        );

        let faithful_sha256 =
            sha256_file(Path::new(&response.output_path), "sortie fidèle").unwrap();
        let tasks = UpscaleTasks::default();
        let task_guard = tasks.reserve("test-restore-operation").unwrap();
        let restored = run_upscale_blocking(
            UpscaleRequest {
                name_template: None,
                input_path: input_path.display().to_string(),
                output_root: output_root.display().to_string(),
                scale: Some(2),
                geometry: None,
                expected_plan_hash: None,
                output_format: "png".into(),
                engine_id: LANCZOS_ENGINE_ID.into(),
                domain: "illustration-screen".into(),
                treatment_profile: "lanczos-crisp".into(),
            },
            "test-restore-operation".into(),
            Channel::new(|_| Ok(())),
            tasks,
            DesktopController::default(),
            task_guard,
        )
        .unwrap();
        assert_eq!(restored.intent.as_deref(), Some("restore"));
        assert_ne!(
            sha256_file(Path::new(&restored.output_path), "sortie restaurée").unwrap(),
            faithful_sha256
        );

        fs::write(&response.output_path, b"sortie modifiee").unwrap();
        assert!(
            build_upscale_inspection(&response.run_directory)
                .unwrap_err()
                .contains("empreinte de preuve")
        );
        assert!(
            discover_latest_upscale_run_at(&registry_root, None)
                .unwrap_err()
                .contains("empreinte de preuve")
        );

        fs::remove_dir_all(output_root).unwrap();
    }

    fn write_tiny_native16_tiff(path: &Path) {
        let python = repo_root().join(".venv/bin/python");
        let script = format!(
            "from pathlib import Path\n\
             import numpy as np\n\
             from raster_upscale.image.native import Native16Image\n\
             from raster_upscale.image.tiff16 import write_tiff16\n\
             pixels = np.zeros((6, 8, 3), dtype=np.uint16)\n\
             pixels[..., 0] = 257\n\
             pixels[..., 1] = 32768\n\
             pixels[..., 2] = 65534\n\
             write_tiff16(Path({path:?}), Native16Image(pixels, None))\n"
        );
        let status = Command::new(python)
            .current_dir(repo_root())
            .arg("-c")
            .arg(script)
            .status()
            .expect("python native16 writer");
        assert!(status.success(), "failed to write native16 TIFF fixture");
    }

    fn native16_request(
        input_path: &Path,
        output_root: &Path,
        output_format: &str,
        engine_id: &str,
        treatment_profile: &str,
    ) -> UpscaleRequest {
        UpscaleRequest {
            name_template: None,
            input_path: input_path.display().to_string(),
            output_root: output_root.display().to_string(),
            scale: Some(2),
            geometry: None,
            expected_plan_hash: None,
            output_format: output_format.into(),
            engine_id: engine_id.into(),
            domain: "photo".into(),
            treatment_profile: treatment_profile.into(),
        }
    }

    #[test]
    fn refuses_native16_capacity_without_gpu_or_weight_load() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let output_root = env::temp_dir().join(format!("raster-upscale-ui-native16-admit-{nonce}"));
        fs::create_dir_all(&output_root).unwrap();
        let input_path = output_root.join("chart16.tif");
        write_tiny_native16_tiff(&input_path);
        let source = crate::image_header::inspect_source_precision(&input_path, "tif").unwrap();
        assert_eq!(source.bit_depth, 16);
        assert!(source.native16_admissible);

        let jpeg = build_single_upscale_execution(&native16_request(
            &input_path,
            &output_root,
            "jpeg",
            LANCZOS_ENGINE_ID,
            "lanczos-faithful",
        ));
        assert!(
            match jpeg {
                Err(message) => message.contains("PNG et TIFF"),
                Ok(_) => false,
            },
            "native16 JPEG should be refused"
        );

        let webp = build_single_upscale_execution(&native16_request(
            &input_path,
            &output_root,
            "webp",
            LANCZOS_ENGINE_ID,
            "lanczos-faithful",
        ));
        assert!(
            match webp {
                Err(message) => message.contains("PNG et TIFF"),
                Ok(_) => false,
            },
            "native16 WebP should be refused"
        );

        let seedvr = build_single_upscale_execution(&native16_request(
            &input_path,
            &output_root,
            "tiff",
            MFLUX_ENGINE_ID,
            "seedvr2-balanced",
        ));
        let seedvr_detail = match &seedvr {
            Err(message) => message.as_str(),
            Ok(_) => "Ok(admitted)",
        };
        assert!(
            match &seedvr {
                Err(message) => message.contains("SeedVR2 refuse"),
                Ok(_) => false,
            },
            "native16 SeedVR2 should be refused without Metal, got {seedvr_detail}"
        );
        assert!(
            !seedvr_detail.contains("Metal"),
            "native16 SeedVR2 refusal must not depend on a GPU probe, got {seedvr_detail}"
        );

        fs::remove_dir_all(output_root).unwrap();
    }

    #[test]
    fn executes_the_real_lanczos_native16_lane_from_a_tiff16_source() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let output_root = env::temp_dir().join(format!("raster-upscale-ui-native16-{nonce}"));
        fs::create_dir_all(&output_root).unwrap();
        let input_path = output_root.join("chart16.tif");
        write_tiny_native16_tiff(&input_path);
        let source = crate::image_header::inspect_source_precision(&input_path, "tif").unwrap();
        assert_eq!(source.bit_depth, 16);
        assert!(source.native16_admissible);

        let tasks = UpscaleTasks::default();
        let task_guard = tasks.reserve("test-native16-operation").unwrap();
        let response = run_upscale_blocking(
            native16_request(
                &input_path,
                &output_root,
                "tiff",
                LANCZOS_ENGINE_ID,
                "lanczos-faithful",
            ),
            "test-native16-operation".into(),
            Channel::new(|_| Ok(())),
            tasks,
            DesktopController::default(),
            task_guard,
        )
        .unwrap();

        assert_eq!(response.status, "succeeded");
        assert_eq!(response.output_bit_depth, 16);
        assert_eq!(response.output_format, "tiff");
        assert_eq!((response.output_width, response.output_height), (16, 12));
        assert!(
            response
                .delivery_verification_status
                .starts_with("verified")
        );
        let delivered =
            crate::image_header::inspect_source_precision(Path::new(&response.output_path), "tif")
                .unwrap();
        assert_eq!(delivered.bit_depth, 16);
        assert!(delivered.native16_admissible);
        let inspected = build_upscale_inspection(&response.run_directory).unwrap();
        assert_eq!(inspected.source.bit_depth, Some(16));
        assert!(inspected.source.native16_admissible);
        assert_eq!(inspected.result.output_bit_depth, 16);

        fs::remove_dir_all(output_root).unwrap();
    }

    #[test]
    fn previews_renders_and_restores_custom_geometry_on_the_real_macos_bridge() {
        let _runtime_guard = crate::local_runtime_test_guard();
        use crate::output_geometry::OutputGeometry;
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-sizing-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let source = repo_root().join("app/public/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png");
        let cases = [
            (
                OutputGeometry::Dimensions {
                    width: Some(6),
                    height: None,
                },
                (6, 4),
            ),
            (
                OutputGeometry::Dimensions {
                    width: None,
                    height: Some(9),
                },
                (12, 9),
            ),
            (
                OutputGeometry::Dimensions {
                    width: Some(11),
                    height: Some(11),
                },
                (11, 11),
            ),
            (OutputGeometry::LongEdge { long_edge: 10 }, (10, 8)),
            (
                OutputGeometry::Megapixels {
                    megapixels: 0.000192,
                },
                (16, 12),
            ),
            (
                OutputGeometry::Physical {
                    physical_width: Some(2.54),
                    physical_height: None,
                    physical_unit: "cm".into(),
                    ppi: 10.0,
                },
                (10, 8),
            ),
            (OutputGeometry::Restore1x, (160, 120)),
            (OutputGeometry::Scale { scale: 4 }, (640, 480)),
        ];
        for (index, (geometry, expected)) in cases.into_iter().enumerate() {
            let destination = root.join(index.to_string());
            fs::create_dir(&destination).unwrap();
            let request = |hash| UpscaleRequest {
                name_template: Some("{index}-{name}-{width}x{height}".into()),
                input_path: source.display().to_string(),
                output_root: destination.display().to_string(),
                scale: None,
                geometry: Some(geometry.clone()),
                expected_plan_hash: hash,
                output_format: "png".into(),
                engine_id: LANCZOS_ENGINE_ID.into(),
                domain: "illustration-screen".into(),
                treatment_profile: "lanczos-faithful".into(),
            };
            let plan = preview_upscale_blocking(request(None), None).unwrap();
            assert!(plan.can_execute);
            assert_eq!(
                (plan.geometry.target_width, plan.geometry.target_height),
                expected
            );
            assert_eq!(fs::read_dir(&destination).unwrap().count(), 0);
            assert!(plan.output_path.ends_with(&format!(
                "0001-output-preview-{}x{}.png",
                expected.0, expected.1
            )));
            let tasks = UpscaleTasks::default();
            let guard = tasks.reserve("sizing-test").unwrap();
            let result = run_upscale_blocking(
                request(Some(plan.plan_hash)),
                "sizing-test".into(),
                Channel::new(|_| Ok(())),
                tasks,
                DesktopController::default(),
                guard,
            )
            .unwrap();
            assert_eq!(result.geometry, geometry);
            assert_eq!(result.scale, geometry.scale());
            assert_eq!((result.output_width, result.output_height), expected);
            assert_eq!(
                sips_image_dimensions(Path::new(&result.output_path)).unwrap(),
                expected
            );
            let restored = build_upscale_inspection(&result.run_directory).unwrap();
            assert_eq!(restored.result.geometry, geometry);
            assert_eq!(restored.result.scale, geometry.scale());
            assert_eq!(restored.result.name_template, result.name_template);
            assert_eq!(restored.result.output_path, plan.output_path);
        }
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn refuses_a_custom_render_if_the_preview_destination_became_occupied() {
        let _runtime_guard = crate::local_runtime_test_guard();
        use crate::output_geometry::OutputGeometry;
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-stale-sizing-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let request = |hash| {
            UpscaleRequest {
                name_template: None,
            input_path: repo_root().join("app/public/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png").display().to_string(),
            output_root: root.display().to_string(), scale: None,
            geometry: Some(OutputGeometry::LongEdge { long_edge: 200 }), expected_plan_hash: hash,
            output_format: "png".into(), engine_id: LANCZOS_ENGINE_ID.into(),
            domain: "photo".into(), treatment_profile: "lanczos-faithful".into(),
        }
        };
        let plan = preview_upscale_blocking(request(None), None).unwrap();
        fs::write(&plan.output_path, b"user-owned file").unwrap();
        let tasks = UpscaleTasks::default();
        let guard = tasks.reserve("stale-sizing").unwrap();
        let error = run_upscale_blocking(
            request(Some(plan.plan_hash)),
            "stale-sizing".into(),
            Channel::new(|_| Ok(())),
            tasks,
            DesktopController::default(),
            guard,
        )
        .unwrap_err();
        assert!(error.contains("changed since preview"));
        assert_eq!(fs::read(&plan.output_path).unwrap(), b"user-owned file");
        assert!(!root.join(".raster-upscale-evidence").exists());
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn exports_and_reimports_a_canonical_local_recipe() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-recipe-ui-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let recipe_path = root.join("archive.recipe.json");

        let exported = export_recipe_to_path(
            &recipe_path,
            LANCZOS_ENGINE_ID,
            "archive",
            "lanczos-faithful",
        )
        .unwrap();
        let imported = import_recipe_from_path(&recipe_path).unwrap();

        assert_eq!(exported, imported);
        assert_eq!(imported.domain, "archive");
        assert_eq!(imported.intent, "faithful");
        assert_eq!(imported.model_id, LANCZOS_ENGINE_ID);
        assert!(recipe_path.is_file());

        let tampered = fs::read_to_string(&recipe_path).unwrap().replacen(
            "\"domain\": \"archive\"",
            "\"domain\": \"photo\"",
            1,
        );
        fs::write(&recipe_path, tampered).unwrap();
        assert!(import_recipe_from_path(&recipe_path).is_err());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn exports_a_portable_eight_case_commercial_challenge() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-challenge-ui-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let corpus = repo_root().join(COMMERCIAL_CHALLENGE_RESOURCE);

        let exported = export_commercial_challenge_to_parent(&corpus, &root).unwrap();
        let renamed = export_commercial_challenge_to_parent(&corpus, &root).unwrap();
        let payload = fs::read_to_string(&exported.manifest_path).unwrap();

        assert_eq!(exported.case_count, COMMERCIAL_CHALLENGE_CASE_IDS.len());
        assert_eq!(exported.folder_name, COMMERCIAL_CHALLENGE_DIRECTORY);
        assert_eq!(exported.conflict_action, "use");
        assert_eq!(renamed.conflict_action, "rename");
        assert_ne!(renamed.path, exported.path);
        assert!(Path::new(&exported.path).join("inputs").is_dir());
        assert!(Path::new(&exported.path).join("outputs").is_dir());
        assert!(
            Path::new(&exported.path)
                .join("protocol/corpus.json")
                .is_file()
        );
        assert!(!payload.contains(&repo_root().display().to_string()));
        assert!(payload.contains("\"performance_equity_claimed\": false"));

        let challenge_root = Path::new(&exported.path);
        let portable_corpus: serde_json::Value = serde_json::from_str(
            &fs::read_to_string(challenge_root.join("protocol/corpus.json")).unwrap(),
        )
        .unwrap();
        for case in portable_corpus["cases"].as_array().unwrap() {
            let case_id = case["id"].as_str().unwrap();
            let reference_path = case["reference_path"].as_str().unwrap();
            fs::copy(
                challenge_root.join("protocol").join(reference_path),
                challenge_root
                    .join("outputs")
                    .join(format!("{case_id}.png")),
            )
            .unwrap();
        }
        let imported = import_commercial_challenge_from_directory(
            challenge_root,
            &root.join("imports"),
            CommercialImportMetadataDocument {
                application: "Topaz Gigapixel".into(),
                application_version: "9.0.1".into(),
                model_name: "Standard".into(),
                preset: "Recover v2 · détail 12".into(),
                execution_mode: "local".into(),
                output_color_space: "sRGB IEC61966-2.1".into(),
            },
        )
        .unwrap();
        assert_eq!(imported.case_count, COMMERCIAL_CHALLENGE_CASE_IDS.len());
        assert_eq!(imported.application, "Topaz Gigapixel");
        assert_eq!(imported.execution_mode, "local");
        assert!(Path::new(&imported.receipt_path).is_file());

        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn executes_and_reloads_a_real_two_image_lanczos_queue() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let output_root = env::temp_dir().join(format!("raster-upscale-batch-ui-{nonce}"));
        let input_root = output_root.join("inputs");
        fs::create_dir_all(&input_root).unwrap();
        let fixture = repo_root().join(
            "app/public/fixtures/evidence-root/benchmarks/macos-fixture/runs/\
             macos-text-01/artifacts/output-preview.png",
        );
        let first = input_root.join("premiere.png");
        let second = input_root.join("seconde.png");
        fs::copy(&fixture, &first).unwrap();
        fs::copy(&fixture, &second).unwrap();

        let tasks = UpscaleTasks::default();
        let task_guard = tasks.reserve("test-batch-operation").unwrap();
        let response = run_upscale_batch_blocking(
            UpscaleBatchRequest {
                input_paths: vec![first.display().to_string(), second.display().to_string()],
                output_root: Some(output_root.display().to_string()),
                scale: Some(2),
                output_format: Some("png".into()),
                engine_id: Some(LANCZOS_ENGINE_ID.into()),
                domain: Some("document-text".into()),
                treatment_profile: Some("lanczos-faithful".into()),
                resume_batch: None,
                rerun_item_ids: Vec::new(),
                item_parameter_overlays: vec!["item-000002:sharpening=0.65".into()],
                item_geometry_overlays: Vec::new(),
                item_format_overlays: Vec::new(),
                item_model_overlays: Vec::new(),
                item_order: Vec::new(),
            },
            "test-batch-operation".into(),
            Channel::new(|_| Ok(())),
            tasks,
            DesktopController::default(),
            task_guard,
        )
        .unwrap();

        assert_eq!(response.status, "succeeded");
        assert_eq!(
            (response.succeeded, response.failed, response.skipped),
            (2, 0, 0)
        );
        assert_eq!(response.items.len(), 2);
        assert_eq!(response.intent.as_deref(), Some("faithful"));
        assert_eq!(response.domain.as_deref(), Some("document-text"));
        assert!(response.items.iter().all(|item| {
            item.status == "succeeded"
                && item.attempt_count == 1
                && item
                    .output_path
                    .as_deref()
                    .is_some_and(|path| Path::new(path).is_file())
        }));
        let inspected =
            build_batch_response(Path::new(&response.batch_directory), None, 0).unwrap();
        assert_eq!(inspected.batch_id, response.batch_id);
        assert_eq!(inspected.status, "succeeded");
        assert_eq!(inspected.items.len(), 2);
        assert!(
            build_upscale_inspection(&response.batch_directory)
                .unwrap_err()
                .contains("exactement une image")
        );

        fs::remove_dir_all(output_root).unwrap();
    }

    #[test]
    fn executes_and_reloads_a_real_mixed_png_jpeg_lanczos_queue() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let output_root = env::temp_dir().join(format!("raster-upscale-batch-mixed-{nonce}"));
        let input_root = output_root.join("inputs");
        fs::create_dir_all(&input_root).unwrap();
        let fixture = repo_root().join(
            "app/public/fixtures/evidence-root/benchmarks/macos-fixture/runs/\
             macos-text-01/artifacts/output-preview.png",
        );
        let first = input_root.join("premiere.png");
        let second = input_root.join("seconde.png");
        fs::copy(&fixture, &first).unwrap();
        fs::copy(&fixture, &second).unwrap();

        let tasks = UpscaleTasks::default();
        let task_guard = tasks.reserve("test-batch-mixed-format").unwrap();
        let response = run_upscale_batch_blocking(
            lanczos_batch_request(
                vec![first.display().to_string(), second.display().to_string()],
                &output_root,
                Vec::new(),
                Vec::new(),
                vec!["item-000002:format=jpeg".into()],
                Vec::new(),
            ),
            "test-batch-mixed-format".into(),
            Channel::new(|_| Ok(())),
            tasks,
            DesktopController::default(),
            task_guard,
        )
        .unwrap();

        assert_eq!(response.status, "succeeded");
        assert_eq!(
            (response.succeeded, response.failed, response.skipped),
            (2, 0, 0)
        );
        let png = response
            .items
            .iter()
            .find(|item| item.file_name == "premiere.png")
            .unwrap();
        let jpeg = response
            .items
            .iter()
            .find(|item| item.file_name == "seconde.png")
            .unwrap();
        assert_eq!(png.output_format, "png");
        assert_eq!(png.delivery_source, "inherit");
        assert!(
            png.output_path
                .as_deref()
                .is_some_and(|path| path.ends_with(".png") && Path::new(path).is_file())
        );
        assert_eq!(jpeg.output_format, "jpeg");
        assert_eq!(jpeg.delivery_source, "override");
        assert!(
            jpeg.output_path
                .as_deref()
                .is_some_and(|path| path.ends_with(".jpg") && Path::new(path).is_file())
        );

        let inspected =
            build_batch_response(Path::new(&response.batch_directory), None, 0).unwrap();
        assert_eq!(inspected.batch_id, response.batch_id);
        assert_eq!(inspected.items[0].output_format, png.output_format);
        assert_eq!(
            inspected
                .items
                .iter()
                .find(|item| item.file_name == "seconde.png")
                .map(|item| item.output_format.as_str()),
            Some("jpeg")
        );

        fs::remove_dir_all(output_root).unwrap();
    }

    fn lanczos_audition_request(source: &Path) -> AuditionRequest {
        AuditionRequest {
            input_path: source.display().to_string(),
            scale: 2,
            roi: AuditionPixelRect {
                x: 0,
                y: 0,
                width: 32,
                height: 32,
            },
            context_pixels: Some(16),
            candidates: vec![
                AuditionCandidateRequest {
                    label: "Fidèle".into(),
                    profile: "lanczos-faithful".into(),
                    domain: "document-text".into(),
                },
                AuditionCandidateRequest {
                    label: "Net".into(),
                    profile: "lanczos-crisp".into(),
                    domain: "document-text".into(),
                },
            ],
        }
    }

    #[test]
    #[cfg(target_os = "macos")]
    fn executes_and_reuses_a_real_two_profile_local_audition() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-upscale-audition-ui-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let source = root.join("source.png");
        fs::copy(
            repo_root().join(
                "app/public/fixtures/evidence-root/benchmarks/macos-fixture/runs/\
                 macos-text-01/artifacts/output-preview.png",
            ),
            &source,
        )
        .unwrap();
        let cache = audition_cache_directory(&root).unwrap();

        let tasks = UpscaleTasks::default();
        let guard = tasks.reserve("test-audition-one").unwrap();
        let first = run_audition_blocking(
            lanczos_audition_request(&source),
            cache.clone(),
            "test-audition-one".into(),
            Channel::new(|_| Ok(())),
            tasks,
            DesktopController::default(),
            guard,
        )
        .unwrap();
        assert_eq!(first.status, "succeeded");
        assert_eq!(first.candidates.len(), 2);
        assert!(first.candidates.iter().all(|candidate| {
            candidate.status == "succeeded"
                && !candidate.cache_hit
                && candidate
                    .output_path
                    .as_ref()
                    .is_some_and(|path| Path::new(path).is_file())
        }));
        assert_ne!(
            first.candidates[0].output_sha256,
            first.candidates[1].output_sha256
        );

        let tasks = UpscaleTasks::default();
        let guard = tasks.reserve("test-audition-two").unwrap();
        let second = run_audition_blocking(
            lanczos_audition_request(&source),
            cache,
            "test-audition-two".into(),
            Channel::new(|_| Ok(())),
            tasks,
            DesktopController::default(),
            guard,
        )
        .unwrap();
        assert_eq!(second.audition_id, first.audition_id);
        assert!(second.crop_cache_hit);
        assert!(
            second
                .candidates
                .iter()
                .all(|candidate| candidate.cache_hit)
        );

        let oriented = root.join("oriented.jpg");
        let status = Command::new(repo_root().join(".venv/bin/python"))
            .arg("-c")
            .arg(
                "from PIL import Image, ImageDraw; import sys; image = Image.new('RGB', (60, 80), (20, 30, 40)); draw = ImageDraw.Draw(image); draw.line((0, 79, 59, 0), fill=(240, 220, 190), width=3); exif = Image.Exif(); exif[274] = 6; image.save(sys.argv[1], exif=exif)",
            )
            .arg(&oriented)
            .status()
            .unwrap();
        assert!(status.success());
        let mut oriented_request = lanczos_audition_request(&oriented);
        oriented_request.roi.x = 40;
        oriented_request.roi.y = 10;
        let tasks = UpscaleTasks::default();
        let guard = tasks.reserve("test-audition-oriented").unwrap();
        let oriented_result = run_audition_blocking(
            oriented_request,
            audition_cache_directory(&root).unwrap(),
            "test-audition-oriented".into(),
            Channel::new(|_| Ok(())),
            tasks,
            DesktopController::default(),
            guard,
        )
        .unwrap();
        assert_eq!(
            (
                oriented_result.plan.source_width,
                oriented_result.plan.source_height
            ),
            (80, 60)
        );
        assert_eq!(
            (oriented_result.plan.roi.x, oriented_result.plan.roi.y),
            (40, 10)
        );

        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    #[cfg(unix)]
    fn pauses_and_resumes_through_the_real_local_process_bridge() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let output_root = env::temp_dir().join(format!("raster-upscale-pause-ui-{nonce}"));
        let input_root = output_root.join("inputs");
        fs::create_dir_all(&input_root).unwrap();
        let fixture = repo_root().join(
            "app/public/fixtures/evidence-root/benchmarks/macos-fixture/runs/\
             macos-text-01/artifacts/output-preview.png",
        );
        let input = input_root.join("pause.png");
        fs::copy(fixture, &input).unwrap();

        let tasks = UpscaleTasks::default();
        let task_guard = tasks.reserve("test-pause-operation").unwrap();
        assert!(matches!(
            tasks.request_pause("test-pause-operation").unwrap(),
            PauseRequest::PendingReady
        ));
        let paused = run_upscale_batch_blocking(
            UpscaleBatchRequest {
                input_paths: vec![input.display().to_string()],
                output_root: Some(output_root.display().to_string()),
                scale: Some(2),
                output_format: Some("png".into()),
                engine_id: Some(LANCZOS_ENGINE_ID.into()),
                domain: Some("document-text".into()),
                treatment_profile: Some("lanczos-faithful".into()),
                resume_batch: None,
                rerun_item_ids: Vec::new(),
                item_parameter_overlays: Vec::new(),
                item_geometry_overlays: Vec::new(),
                item_format_overlays: Vec::new(),
                item_model_overlays: Vec::new(),
                item_order: Vec::new(),
            },
            "test-pause-operation".into(),
            Channel::new(|_| Ok(())),
            tasks,
            DesktopController::default(),
            task_guard,
        )
        .unwrap();

        assert_eq!(paused.status, "paused");
        assert_eq!((paused.succeeded, paused.failed, paused.skipped), (0, 0, 0));
        assert_eq!(paused.items[0].status, "pending");
        let inspected = build_batch_response(Path::new(&paused.batch_directory), None, 0).unwrap();
        assert_eq!(inspected.status, "paused");

        let tasks = UpscaleTasks::default();
        let task_guard = tasks.reserve("test-resume-operation").unwrap();
        let resumed = run_upscale_batch_blocking(
            UpscaleBatchRequest {
                input_paths: Vec::new(),
                output_root: None,
                scale: None,
                output_format: None,
                engine_id: None,
                domain: None,
                treatment_profile: None,
                resume_batch: Some(paused.batch_directory),
                rerun_item_ids: Vec::new(),
                item_parameter_overlays: Vec::new(),
                item_geometry_overlays: Vec::new(),
                item_format_overlays: Vec::new(),
                item_model_overlays: Vec::new(),
                item_order: Vec::new(),
            },
            "test-resume-operation".into(),
            Channel::new(|_| Ok(())),
            tasks,
            DesktopController::default(),
            task_guard,
        )
        .unwrap();

        assert_eq!(resumed.status, "succeeded");
        assert_eq!(resumed.succeeded, 1);
        assert_eq!(resumed.items[0].status, "succeeded");
        fs::remove_dir_all(output_root).unwrap();
    }

    fn creative_intermediate_evidence(sha256: &str, width: u32, height: u32) -> RunEvidence {
        RunEvidence {
            run_id: "run-1".into(),
            timings: RunTimings::default(),
            quality_metrics: BTreeMap::new(),
            artifacts: BTreeMap::from([(
                "faithful_intermediate".into(),
                serde_json::Value::String(FAITHFUL_INTERMEDIATE_RELATIVE.into()),
            )]),
            adapter_metrics: BTreeMap::new(),
            context: serde_json::json!({
                "recipe": {
                    "recipe_hash": "c".repeat(64),
                    "passes": [
                        { "invention_allowed": false },
                        { "invention_allowed": true }
                    ],
                    "faithful_intermediate": {
                        "artifact": FAITHFUL_INTERMEDIATE_RELATIVE,
                        "sha256": sha256,
                        "width": width,
                        "height": height,
                    }
                }
            }),
        }
    }

    fn isolated_intermediate_run() -> (PathBuf, PathBuf, PathBuf, String) {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-hy01-{nonce}"));
        let run_dir = root.join("inner-run");
        fs::create_dir_all(run_dir.join("artifacts")).unwrap();
        let run_dir = run_dir.canonicalize().unwrap();
        let intermediate = write_named_bytes(
            &run_dir.join("artifacts"),
            "faithful-intermediate.png",
            TINY_PNG,
        );
        let output = write_named_bytes(&root, "delivery.png", TINY_PNG);
        let sha256 = sha256_file(&intermediate, "intermédiaire de test").unwrap();
        (root, run_dir, output, sha256)
    }

    #[test]
    fn exposes_creative_faithful_intermediate_when_hash_and_geometry_match() {
        let (root, run_dir, output, sha256) = isolated_intermediate_run();
        let evidence = creative_intermediate_evidence(&sha256, 1, 1);
        let found = verified_faithful_intermediate(
            Some(CREATIVE_EXPERIMENTAL_INTENT),
            &run_dir,
            &output,
            1,
            1,
            &evidence,
        )
        .expect("intermédiaire vérifié");
        assert_eq!(found.width, 1);
        assert_eq!(found.height, 1);
        assert_eq!(found.sha256, sha256);
        assert!(found.path.ends_with("artifacts/faithful-intermediate.png"));
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn omits_faithful_intermediate_when_hash_diverges() {
        let (root, run_dir, output, _sha256) = isolated_intermediate_run();
        let evidence = creative_intermediate_evidence(&"b".repeat(64), 1, 1);
        assert!(
            verified_faithful_intermediate(
                Some(CREATIVE_EXPERIMENTAL_INTENT),
                &run_dir,
                &output,
                1,
                1,
                &evidence,
            )
            .is_none()
        );
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn omits_faithful_intermediate_for_faithful_intent() {
        let (root, run_dir, output, sha256) = isolated_intermediate_run();
        let evidence = creative_intermediate_evidence(&sha256, 1, 1);
        assert!(
            verified_faithful_intermediate(Some("faithful"), &run_dir, &output, 1, 1, &evidence)
                .is_none()
        );
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn omits_faithful_intermediate_when_geometry_does_not_match_delivery() {
        let (root, run_dir, output, sha256) = isolated_intermediate_run();
        let evidence = creative_intermediate_evidence(&sha256, 1, 1);
        assert!(
            verified_faithful_intermediate(
                Some(CREATIVE_EXPERIMENTAL_INTENT),
                &run_dir,
                &output,
                320,
                240,
                &evidence,
            )
            .is_none()
        );
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn reads_recipe_hash_and_invention_from_creative_evidence() {
        let evidence = creative_intermediate_evidence(&"a".repeat(64), 1, 1);
        assert_eq!(recipe_hash_from_evidence(&evidence), Some("c".repeat(64)));
        assert!(invention_allowed_from_evidence(
            Some(CREATIVE_EXPERIMENTAL_INTENT),
            &evidence
        ));
        assert!(invention_allowed_from_evidence(Some("restore"), &evidence));
    }

    #[test]
    fn omits_malformed_recipe_hash_and_denies_invention_without_pass_or_intent() {
        let mut evidence = creative_intermediate_evidence(&"a".repeat(64), 1, 1);
        evidence.context["recipe"]["recipe_hash"] = serde_json::Value::String("nope".into());
        evidence.context["recipe"]["passes"] = serde_json::json!([{ "invention_allowed": false }]);
        assert!(recipe_hash_from_evidence(&evidence).is_none());
        assert!(!invention_allowed_from_evidence(
            Some("faithful"),
            &evidence
        ));
        assert_eq!(verified_sha256(&"d".repeat(64)), Some("d".repeat(64)));
        assert!(verified_sha256("not-a-hash").is_none());
    }

    fn write_audition_lab_fixture(
        cache: &Path,
        inner_run: &Path,
        source_sha: &str,
        plan_sha: &str,
    ) {
        let workspace = cache.join("auditions-v1").join(plan_sha);
        fs::create_dir_all(&workspace).unwrap();
        let recipe_a = "b".repeat(64);
        let recipe_b = "c".repeat(64);
        let treatment_a = "d".repeat(64);
        let treatment_b = "e".repeat(64);
        let crop_sha = "1".repeat(64);
        let source_roi_sha = "2".repeat(64);
        let plan = serde_json::json!({
            "schema_version": 1,
            "document_type": "audition-roi-plan",
            "source_sha256": source_sha,
            "source_width": 160,
            "source_height": 120,
            "scale": 2,
            "roi": { "x": 8, "y": 12, "width": 32, "height": 32 },
            "context_pixels": 16,
            "crop": { "x": 0, "y": 0, "width": 48, "height": 48 },
            "output_roi": { "x": 16, "y": 24, "width": 64, "height": 64 },
            "candidates": [
                {
                    "candidate_id": "candidate-1",
                    "label": "Fidèle",
                    "model_id": "lanczos",
                    "seed": 42,
                    "recipe_sha256": recipe_a,
                    "treatment_sha256": treatment_a
                },
                {
                    "candidate_id": "candidate-2",
                    "label": "Net",
                    "model_id": "lanczos",
                    "seed": 42,
                    "recipe_sha256": recipe_b,
                    "treatment_sha256": treatment_b
                }
            ],
            "plan_sha256": plan_sha
        });
        fs::write(workspace.join("plan.json"), plan.to_string()).unwrap();
        let audition = serde_json::json!({
            "schema_version": 1,
            "document_type": "audition-roi-result",
            "audition_id": format!("audition-{}", &plan_sha[..16]),
            "audition_directory": workspace.display().to_string(),
            "status": "succeeded",
            "plan": plan,
            "crop": {
                "path": workspace.join("crop.png").display().to_string(),
                "source_roi_path": workspace.join("source-roi.png").display().to_string(),
                "source_sha256": source_sha,
                "plan_sha256": plan_sha,
                "crop_sha256": crop_sha,
                "source_roi_sha256": source_roi_sha,
                "width": 48,
                "height": 48,
                "has_alpha": false,
                "icc_profile_sha256": null,
                "orientation_applied": true,
                "metadata_policy": "icc-only-exif-stripped"
            },
            "crop_cache_hit": true,
            "candidates": [
                {
                    "candidate_id": "candidate-1",
                    "label": "Fidèle",
                    "model_id": "lanczos",
                    "recipe_sha256": recipe_a,
                    "treatment_sha256": treatment_a,
                    "plan_sha256": plan_sha,
                    "status": "succeeded",
                    "cache_hit": true,
                    "cache_key": "3".repeat(64),
                    "output_path": workspace.join("out-1.png").display().to_string(),
                    "output_sha256": "4".repeat(64),
                    "output_width": 64,
                    "output_height": 64,
                    "run_directory": workspace.join("run-1").display().to_string(),
                    "runtime": {
                        "runtime_id": "pillow-lanczos",
                        "provider": "pillow-cpu",
                        "device": "cpu",
                        "dtype": "uint8",
                        "fingerprint_sha256": "5".repeat(64)
                    },
                    "reproducibility_status": "unqualified",
                    "duration_ms": 12,
                    "error": null
                },
                {
                    "candidate_id": "candidate-2",
                    "label": "Net",
                    "model_id": "lanczos",
                    "recipe_sha256": recipe_b,
                    "treatment_sha256": treatment_b,
                    "plan_sha256": plan_sha,
                    "status": "succeeded",
                    "cache_hit": false,
                    "cache_key": "6".repeat(64),
                    "output_path": workspace.join("out-2.png").display().to_string(),
                    "output_sha256": "7".repeat(64),
                    "output_width": 64,
                    "output_height": 64,
                    "run_directory": workspace.join("run-2").display().to_string(),
                    "runtime": {
                        "runtime_id": "pillow-lanczos",
                        "provider": "pillow-cpu",
                        "device": "cpu",
                        "dtype": "uint8",
                        "fingerprint_sha256": "8".repeat(64)
                    },
                    "reproducibility_status": "unqualified",
                    "duration_ms": 18,
                    "error": null
                }
            ],
            "duration_ms": 40,
            "warnings": []
        });
        fs::write(workspace.join("audition.json"), audition.to_string()).unwrap();
        fs::create_dir_all(inner_run).unwrap();
        let found = latest_audition_for_source(cache, source_sha, Some(2)).expect("audition cache");
        persist_audition_lab_evidence(inner_run, &found).unwrap();
    }

    #[test]
    fn copies_hashed_audition_geometry_into_run_evidence_without_scores() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-hy06-{nonce}"));
        let cache = audition_cache_directory(&root).unwrap();
        let inner = root.join("inner-run");
        let source_sha = "a".repeat(64);
        let plan_sha = "f".repeat(64);
        write_audition_lab_fixture(&cache, &inner, &source_sha, &plan_sha);
        let evidence = verified_audition_lab_evidence(&inner).expect("lab evidence");
        assert_eq!(evidence.plan_sha256, plan_sha);
        assert_eq!(
            evidence.roi,
            AuditionPixelRect {
                x: 8,
                y: 12,
                width: 32,
                height: 32
            }
        );
        assert!(evidence.crop_cache_hit);
        assert!(evidence.candidates[0].cache_hit);
        assert!(!evidence.candidates[1].cache_hit);
        assert_eq!(
            evidence.candidates[0].runtime_id.as_deref(),
            Some("pillow-lanczos")
        );
        let payload = fs::read_to_string(inner.join(AUDITION_LAB_SUMMARY_RELATIVE)).unwrap();
        assert!(!payload.contains("psnr"));
        assert!(!payload.contains("lpips"));
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn omits_audition_lab_when_plan_hash_diverges() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-hy06-bad-{nonce}"));
        let cache = audition_cache_directory(&root).unwrap();
        let inner = root.join("inner-run");
        write_audition_lab_fixture(&cache, &inner, &"a".repeat(64), &"f".repeat(64));
        let mut summary: serde_json::Value = serde_json::from_str(
            &fs::read_to_string(inner.join(AUDITION_LAB_SUMMARY_RELATIVE)).unwrap(),
        )
        .unwrap();
        summary["plan_sha256"] = serde_json::Value::String("0".repeat(64));
        fs::write(
            inner.join(AUDITION_LAB_SUMMARY_RELATIVE),
            summary.to_string(),
        )
        .unwrap();
        assert!(verified_audition_lab_evidence(&inner).is_none());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn master_crop_rect_keeps_a_high_frequency_center_inside_the_extract() {
        let rect = master_crop_rect(8_000, 6_000, 0.5, 0.5, 2_344, 1_800).unwrap();
        assert_eq!(
            rect,
            MasterCropRect {
                x: 3_488,
                y: 2_488,
                width: 1_024,
                height: 1_024,
            }
        );
        assert!(rect.x <= 4_000 && 4_000 < rect.x + rect.width);
        assert!(rect.y <= 3_000 && 3_000 < rect.y + rect.height);
        assert!(master_crop_rect(64, 48, -0.1, 0.5, 32, 32).is_err());
        assert!(master_crop_rect(64, 48, 0.5, f64::NAN, 32, 32).is_err());
        let edge = master_crop_rect(64, 48, 1.0, 0.0, 32, 32).unwrap();
        assert_eq!(edge.x, 32);
        assert_eq!(edge.y, 0);
        assert_eq!(edge.width, 32);
        assert_eq!(edge.height, 32);
    }

    #[test]
    fn master_crop_keys_change_with_geometry_not_with_scores() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-hy07-key-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let path = write_named_bytes(&root, "master.png", TINY_PNG);
        let metadata = fs::metadata(&path).unwrap();
        let left = master_crop_key(
            &path,
            &metadata,
            MasterCropRect {
                x: 8,
                y: 12,
                width: 32,
                height: 32,
            },
        )
        .unwrap();
        let shifted = master_crop_key(
            &path,
            &metadata,
            MasterCropRect {
                x: 9,
                y: 12,
                width: 32,
                height: 32,
            },
        )
        .unwrap();
        assert_ne!(left, shifted);
        fs::remove_dir_all(root).unwrap();
    }

    #[cfg(target_os = "macos")]
    #[test]
    fn extracts_distinct_master_crops_from_coordinates_without_scores() {
        let _runtime_guard = crate::local_runtime_test_guard();
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-hy07-crop-{nonce}"));
        let cache = master_crop_cache_directory(&root).unwrap();
        let source = root.join("portrait.png");
        fs::create_dir_all(&root).unwrap();
        fs::copy(
            PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("icons/128x128.png"),
            &source,
        )
        .unwrap();
        let first = prepare_master_crop_at(&source, "png", &cache, 0.25, 0.25, 32, 32).unwrap();
        let cached = prepare_master_crop_at(&source, "png", &cache, 0.25, 0.25, 32, 32).unwrap();
        let shifted = prepare_master_crop_at(&source, "png", &cache, 0.75, 0.75, 32, 32).unwrap();
        assert_eq!(first.crop_width, 32);
        assert_eq!(first.crop_height, 32);
        assert_eq!(first.master_width, 128);
        assert_eq!(first.master_bit_depth, 8);
        assert_eq!(first.preview_bit_depth, 8);
        assert!(!first.cache_hit);
        assert!(cached.cache_hit);
        assert_eq!(cached.crop_path, first.crop_path);
        assert_ne!(shifted.crop_path, first.crop_path);
        assert_ne!(
            fs::read(&first.crop_path).unwrap(),
            fs::read(&shifted.crop_path).unwrap()
        );
        fs::remove_dir_all(root).unwrap();
    }

    fn isolated_difficulty_run() -> (PathBuf, PathBuf) {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-hy08-{nonce}"));
        let inner = root.join("inner-run");
        fs::create_dir_all(inner.join("artifacts")).unwrap();
        (root, inner.canonicalize().unwrap())
    }

    fn write_postprocess_sidecar(inner: &Path, payload: &str) -> String {
        let path = inner.join(POSTPROCESS_DIAGNOSTICS_RELATIVE);
        fs::write(&path, payload).unwrap();
        sha256_file(&path, "postprocess de test").unwrap()
    }

    #[test]
    fn reads_existing_clipping_redgrad_and_roi_without_inventing_a_score() {
        let (root, inner) = isolated_difficulty_run();
        let sidecar = serde_json::json!({
            "document_type": "postprocess-diagnostics",
            "schema_version": 1,
            "run_id": "run-1",
            "created_at": "2026-09-16T00:00:00Z",
            "input_sha256": "a".repeat(64),
            "output_sha256": "b".repeat(64),
            "signals": [
                {
                    "signal_id": "clipping_total_delta_from_input",
                    "category": "clipping",
                    "label": "Clipping fraction delta from input",
                    "value": 0.02,
                    "unit": "fraction",
                    "protocol": "encoded-rgb-clipping-reference-free-v1",
                    "calibration": "uncalibrated",
                    "availability": "observed",
                    "limitation": "Encoded-RGB extrema can be intentional."
                },
                {
                    "signal_id": "redgrad_input_mae_rgb",
                    "category": "redgradation",
                    "label": "Redgradation MAE",
                    "value": 10.3,
                    "unit": "code-value",
                    "protocol": "redgradation-cycle-v1",
                    "calibration": "uncalibrated",
                    "availability": "observed",
                    "limitation": "Cycle consistency is not a calibrated score."
                },
                {
                    "signal_id": "geometry_dimensions",
                    "category": "geometry",
                    "label": "Output geometry",
                    "value": "640×480",
                    "unit": "pixels",
                    "protocol": "exact-target-geometry-v1",
                    "calibration": "descriptive",
                    "availability": "observed",
                    "limitation": "Transport fact."
                }
            ]
        });
        let hash = write_postprocess_sidecar(&inner, &sidecar.to_string());
        let mut evidence = creative_intermediate_evidence(&"c".repeat(64), 1, 1);
        evidence.adapter_metrics.insert(
            "postprocess_diagnostics_sha256".into(),
            serde_json::Value::String(hash),
        );
        evidence
            .quality_metrics
            .insert("face_art_residual_hf".into(), serde_json::json!(0.42));
        evidence
            .quality_metrics
            .insert("reference_psnr_db".into(), serde_json::json!(31.2));
        evidence.quality_metrics.insert(
            "roi_metrics".into(),
            serde_json::json!({
                "lashes": {
                    "label": "Cils",
                    "box": { "x": 48, "y": 12, "width": 64, "height": 48 },
                    "face_art_residual_hf": 0.51,
                    "reference_psnr_db": 28.1
                }
            }),
        );
        let map = verified_difficulty_map(&inner, &evidence).expect("difficulty map");
        let ids: Vec<_> = map
            .signals
            .iter()
            .map(|signal| signal.signal_id.as_str())
            .collect();
        assert!(ids.contains(&"clipping_total_delta_from_input"));
        assert!(ids.contains(&"redgrad_input_mae_rgb"));
        assert!(ids.contains(&"face_art_residual_hf"));
        assert!(!ids.contains(&"geometry_dimensions"));
        assert!(!ids.iter().any(|id| id.contains("psnr")));
        assert_eq!(map.rois.len(), 1);
        assert_eq!(map.rois[0].label, "Cils");
        assert_eq!(map.rois[0].x, 48);
        assert_eq!(map.rois[0].readings.len(), 1);
        assert_eq!(map.rois[0].readings[0].signal_id, "face_art_residual_hf");
        let encoded = serde_json::to_value(&map).unwrap();
        assert!(encoded.get("score").is_none());
        assert!(encoded.get("recommend").is_none());
        let blob = encoded.to_string();
        assert!(!blob.contains("recommend"));
        assert!(!blob.contains("advisor"));
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn reads_quality_face_art_when_sidecar_is_absent() {
        let (root, inner) = isolated_difficulty_run();
        let mut evidence = creative_intermediate_evidence(&"c".repeat(64), 1, 1);
        evidence
            .quality_metrics
            .insert("face_art_residual_hf".into(), serde_json::json!(0.42));
        let map = verified_difficulty_map(&inner, &evidence).expect("quality fallback");
        assert_eq!(map.signals.len(), 1);
        assert_eq!(map.signals[0].signal_id, "face_art_residual_hf");
        assert_eq!(map.signals[0].calibration, "uncalibrated");
        assert!(map.rois.is_empty());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn omits_difficulty_map_when_postprocess_hash_diverges() {
        let (root, inner) = isolated_difficulty_run();
        let sidecar = serde_json::json!({
            "document_type": "postprocess-diagnostics",
            "signals": [{
                "signal_id": "clipping_total_delta_from_input",
                "category": "clipping",
                "label": "Clipping",
                "value": 0.02,
                "unit": "fraction",
                "protocol": "encoded-rgb-clipping-reference-free-v1",
                "calibration": "uncalibrated",
                "availability": "observed",
                "limitation": "Uncalibrated."
            }]
        });
        write_postprocess_sidecar(&inner, &sidecar.to_string());
        let mut evidence = creative_intermediate_evidence(&"c".repeat(64), 1, 1);
        evidence.adapter_metrics.insert(
            "postprocess_diagnostics_sha256".into(),
            serde_json::Value::String("0".repeat(64)),
        );
        assert!(verified_difficulty_map(&inner, &evidence).is_none());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn reads_recorded_tile_boundaries_without_inventing_a_seam_score() {
        let mut evidence = creative_intermediate_evidence(&"c".repeat(64), 640, 480);
        evidence.adapter_metrics.insert(
            "tile_vertical_boundaries_px".into(),
            serde_json::json!([320, 160]),
        );
        evidence.adapter_metrics.insert(
            "tile_horizontal_boundaries_px".into(),
            serde_json::json!([240]),
        );
        evidence
            .adapter_metrics
            .insert("tile_count".into(), serde_json::json!(6));
        let seams = verified_tile_seams(&evidence, 640, 480).expect("tile seams");
        assert_eq!(seams.vertical_px, vec![160, 320]);
        assert_eq!(seams.horizontal_px, vec![240]);
        assert_eq!(seams.tile_count, Some(6));
        let encoded = serde_json::to_value(&seams).unwrap();
        assert!(encoded.get("score").is_none());
        let blob = encoded.to_string().to_lowercase();
        assert!(!blob.contains("recommend"));
        assert!(!blob.contains("advisor"));
        assert!(!blob.contains("38k"));
    }

    #[test]
    fn omits_tile_seams_for_full_frame_and_malformed_boundaries() {
        let empty = creative_intermediate_evidence(&"c".repeat(64), 640, 480);
        assert!(verified_tile_seams(&empty, 640, 480).is_none());

        let mut lanczos = empty.clone();
        lanczos
            .adapter_metrics
            .insert("tile_size".into(), serde_json::json!(0));
        lanczos
            .adapter_metrics
            .insert("tile_count".into(), serde_json::json!(1));
        assert!(verified_tile_seams(&lanczos, 640, 480).is_none());

        let mut out_of_range = empty.clone();
        out_of_range.adapter_metrics.insert(
            "tile_vertical_boundaries_px".into(),
            serde_json::json!([640]),
        );
        assert!(verified_tile_seams(&out_of_range, 640, 480).is_none());
    }
}
