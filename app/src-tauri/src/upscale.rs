use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, HashMap};
use std::env;
use std::ffi::OsString;
use std::fs;
use std::io::{BufRead, BufReader, Read};
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Instant;
use tauri::{Manager, State, ipc::Channel};

const SUPPORTED_IMAGE_EXTENSIONS: &[&str] = &["bmp", "jpeg", "jpg", "png", "tif", "tiff", "webp"];
const SUPPORTED_OUTPUT_FORMATS: &[&str] = &["jpeg", "png", "tiff", "webp"];
const MAX_ERROR_CHARS: usize = 4_096;
const LANCZOS_ENGINE_ID: &str = "lanczos";
const MFLUX_ENGINE_ID: &str = "mflux-seedvr2-3b";

#[derive(Debug, Default)]
struct ActiveUpscale {
    pid: Option<u32>,
    cancel_requested: bool,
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

impl UpscaleTasks {
    fn reserve(&self, operation_id: &str) -> Result<UpscaleTaskGuard, String> {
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
        active.insert(operation_id.to_string(), ActiveUpscale::default());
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
        Ok(match task.pid {
            Some(pid) => CancelRequest::Running(pid),
            None => CancelRequest::PendingSpawn,
        })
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
    input_path: String,
    output_root: String,
    scale: u8,
    output_format: String,
    engine_id: String,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PreparedImage {
    path: String,
    file_name: String,
    extension: String,
    size_bytes: u64,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct RuntimeProbe {
    available: bool,
    version: Option<String>,
    interpreter: Option<String>,
    source: Option<String>,
    detail: String,
    engines: Vec<UpscaleEngineProbe>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleEngineProbe {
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

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleResponse {
    run_id: String,
    run_directory: String,
    output_path: String,
    job_journal: String,
    status: String,
    scale: u8,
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
struct MachineError {
    code: String,
    message: String,
}

#[derive(Debug, Deserialize)]
struct VersionResult {
    version: String,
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
    batch_id: String,
    batch_directory: String,
    job_journal: String,
    succeeded: u32,
    failed: u32,
    outputs: Vec<String>,
    delivery_spec: BatchDeliverySpec,
}

#[derive(Debug, Deserialize)]
struct BatchDeliverySpec {
    format: String,
}

#[derive(Debug, Deserialize)]
struct BatchRecord {
    model_session: BatchModelSession,
    items: Vec<BatchItemRecord>,
}

#[derive(Debug, Deserialize)]
struct BatchModelSession {
    reproducibility_status: String,
    runtime: RunRuntime,
}

#[derive(Debug, Deserialize)]
struct BatchItemRecord {
    input: BatchInputRecord,
    run_id: Option<String>,
    run_directory: Option<String>,
    delivered_output: Option<String>,
    delivery: Option<BatchDelivery>,
}

#[derive(Debug, Deserialize)]
struct BatchInputRecord {
    conflict_action: String,
}

#[derive(Debug, Deserialize)]
struct BatchDelivery {
    path: String,
    format: String,
    width: u32,
    height: u32,
    verification_status: String,
}

#[derive(Debug, Deserialize)]
struct RunEvidence {
    #[serde(default)]
    quality_metrics: BTreeMap<String, f64>,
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

fn repo_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .and_then(Path::parent)
        .expect("src-tauri must live under app/")
        .to_path_buf()
}

fn interpreter_candidates() -> Result<Vec<Interpreter>, String> {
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

fn parse_machine_envelope<T: for<'de> Deserialize<'de>>(
    output: &Output,
) -> Result<MachineEnvelope<T>, String> {
    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|error| {
        let stderr = bounded_text(&output.stderr);
        let detail = if stderr.is_empty() {
            bounded_text(&output.stdout)
        } else {
            stderr
        };
        format!("réponse JSON locale invalide ({error}) : {detail}")
    })
}

fn run_python_with_environment(
    interpreter: &Interpreter,
    arguments: &[&str],
    environment: &[(OsString, OsString)],
) -> Result<Output, String> {
    Command::new(&interpreter.program)
        .args(["-m", "raster_upscale"])
        .args(arguments)
        .env("PYTHONUTF8", "1")
        .envs(environment.iter().cloned())
        .output()
        .map_err(|error| format!("impossible de lancer {} : {error}", interpreter.label))
}

fn run_python(interpreter: &Interpreter, arguments: &[&str]) -> Result<Output, String> {
    run_python_with_environment(interpreter, arguments, &[])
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

fn collect_process_stderr(
    stderr: std::process::ChildStderr,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
) -> Vec<u8> {
    let mut diagnostics = Vec::new();
    for line in BufReader::new(stderr).lines() {
        match line {
            Ok(line) => {
                if let Some(event) = progress_event_from_line(&line, &operation_id) {
                    let _ = on_event.send(event);
                } else {
                    diagnostics.extend_from_slice(line.as_bytes());
                    diagnostics.push(b'\n');
                }
            }
            Err(error) => {
                diagnostics.extend_from_slice(
                    format!("lecture de la progression interrompue : {error}\n").as_bytes(),
                );
                break;
            }
        }
    }
    diagnostics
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

fn run_python_streaming(
    interpreter: &Interpreter,
    arguments: &[&str],
    environment: &[(OsString, OsString)],
    operation_id: &str,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: &UpscaleTasks,
) -> Result<Output, String> {
    let mut child = Command::new(&interpreter.program)
        .args(["-m", "raster_upscale"])
        .args(arguments)
        .env("PYTHONUTF8", "1")
        .envs(environment.iter().cloned())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|error| format!("impossible de lancer {} : {error}", interpreter.label))?;
    let pid = child.id();
    if tasks.attach_pid(operation_id, pid)? {
        interrupt_process(pid)?;
    }
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "sortie du runtime local indisponible".to_string())?;
    let stderr = child
        .stderr
        .take()
        .ok_or_else(|| "progression du runtime local indisponible".to_string())?;
    let stderr_operation_id = operation_id.to_string();
    let stderr_thread =
        thread::spawn(move || collect_process_stderr(stderr, stderr_operation_id, on_event));
    let mut stdout_bytes = Vec::new();
    BufReader::new(stdout)
        .read_to_end(&mut stdout_bytes)
        .map_err(|error| format!("lecture du résultat local interrompue : {error}"))?;
    let status = child
        .wait()
        .map_err(|error| format!("attente du traitement local interrompue : {error}"))?;
    let stderr_bytes = stderr_thread
        .join()
        .map_err(|_| "lecture de la progression locale interrompue".to_string())?;
    Ok(Output {
        status,
        stdout: stdout_bytes,
        stderr: stderr_bytes,
    })
}

fn mflux_interpreter_candidate() -> Result<Interpreter, String> {
    if let Some(configured) = env::var_os("RASTER_UPSCALE_MFLUX_PYTHON") {
        let path = PathBuf::from(configured);
        if !path.is_absolute() {
            return Err("RASTER_UPSCALE_MFLUX_PYTHON doit être un chemin absolu".into());
        }
        if !path.is_file() {
            return Err(format!(
                "runtime MLX configuré introuvable : {}",
                path.display()
            ));
        }
        return Ok(Interpreter {
            program: path.as_os_str().to_owned(),
            label: path.display().to_string(),
            source: "RASTER_UPSCALE_MFLUX_PYTHON".into(),
        });
    }

    let project_python = repo_root().join(".venvs/mflux-seedvr2/bin/python");
    if !project_python.is_file() {
        return Err("runtime MLX absent ; exécute ./scripts/mflux/setup.sh".into());
    }
    Ok(Interpreter {
        program: project_python.as_os_str().to_owned(),
        label: project_python.display().to_string(),
        source: "environnement MLX du projet".into(),
    })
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

    let probe_path = repo_root().join("scripts/mflux/probe.py");
    let probe_output = Command::new(&interpreter.program)
        .arg(&probe_path)
        .env("PYTHONUTF8", "1")
        .envs(environment.iter().cloned())
        .output()
        .map_err(|error| format!("impossible de sonder MLX/Metal : {error}"))?;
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

fn read_json_file<T: for<'de> Deserialize<'de>>(path: &Path, label: &str) -> Result<T, String> {
    let payload =
        fs::read_to_string(path).map_err(|error| format!("{label} inaccessible : {error}"))?;
    serde_json::from_str(&payload).map_err(|error| format!("{label} invalide : {error}"))
}

fn require_path_below(path: &Path, root: &Path, label: &str) -> Result<(), String> {
    if path.starts_with(root) {
        Ok(())
    } else {
        Err(format!("{label} sort du dossier autorisé"))
    }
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
    Ok(PreparedImage {
        path: canonical.display().to_string(),
        file_name,
        extension,
        size_bytes: metadata.len(),
    })
}

#[tauri::command]
pub async fn probe_upscale_runtime() -> Result<RuntimeProbe, String> {
    let resolved = tauri::async_runtime::spawn_blocking(|| {
        let (interpreter, version) = resolve_runtime()?;
        let mflux = probe_mflux_runtime(&interpreter);
        Ok::<_, String>((interpreter, version, mflux))
    })
    .await
    .map_err(|error| format!("vérification locale interrompue : {error}"))?;
    Ok(match resolved {
        Ok((interpreter, version, mflux)) => {
            let mut engines = vec![UpscaleEngineProbe {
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
            let (mflux_available, mflux_detail) = match mflux {
                Ok(runtime) => (
                    true,
                    format!(
                        "MFLUX {} · poids SeedVR2 3B vérifiés · exécution hors ligne",
                        runtime.version
                    ),
                ),
                Err(error) => (false, error),
            };
            engines.push(UpscaleEngineProbe {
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
                detail: if mflux_available {
                    "Lanczos CPU et SeedVR2/MLX prêts, entièrement locaux".into()
                } else {
                    "Lanczos CPU prêt ; SeedVR2/MLX reste optionnel".into()
                },
                engines,
            }
        }
        Err(error) => RuntimeProbe {
            available: false,
            version: None,
            interpreter: None,
            source: None,
            detail: error,
            engines: Vec::new(),
        },
    })
}

fn run_upscale_blocking(
    request: UpscaleRequest,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: UpscaleTasks,
    _task_guard: UpscaleTaskGuard,
) -> Result<UpscaleResponse, String> {
    if !matches!(request.scale, 2 | 4) {
        return Err("le facteur d’agrandissement doit être 2× ou 4×".into());
    }
    let (input_path, _, _) = canonical_image(&request.input_path)?;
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
    let scale = request.scale.to_string();
    let name_suffix = format!("--name-suffix=-upscaled-{}x", request.scale);
    let (model, intent, device, dtype, parameters, environment) = match request.engine_id.as_str() {
        LANCZOS_ENGINE_ID => (
            LANCZOS_ENGINE_ID,
            "faithful",
            "cpu",
            "uint8",
            Vec::<String>::new(),
            Vec::<(OsString, OsString)>::new(),
        ),
        MFLUX_ENGINE_ID => {
            let runtime = probe_mflux_runtime(&interpreter)?;
            let mut environment = mflux_parent_environment(&runtime.interpreter);
            environment.push((
                OsString::from("RASTER_UPSCALE_MFLUX_MODEL_PATH"),
                runtime.model_root.as_os_str().to_owned(),
            ));
            (
                MFLUX_ENGINE_ID,
                "creative-experimental",
                "mlx",
                "fp16",
                vec![
                    "quantize_bits=8".into(),
                    "softness=0.0".into(),
                    "mlx_cache_limit_gb=0".into(),
                ],
                environment,
            )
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
        "photo".to_string(),
        "--output-root".to_string(),
        evidence.to_string(),
        "--output-dir".to_string(),
        destination.to_string(),
        "--scale".to_string(),
        scale,
        "--device".to_string(),
        device.to_string(),
        "--dtype".to_string(),
        dtype.to_string(),
    ];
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
    let argument_refs = arguments.iter().map(String::as_str).collect::<Vec<_>>();
    let started = Instant::now();
    let output = run_python_streaming(
        &interpreter,
        &argument_refs,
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

    let resolved = batch.model_session.runtime.resolved;
    let runtime = UpscaleRuntime {
        status: batch.model_session.runtime.status,
        runtime_id: resolved.as_ref().and_then(|value| value.runtime_id.clone()),
        framework: resolved.as_ref().and_then(|value| value.framework.clone()),
        provider: resolved.as_ref().and_then(|value| value.provider.clone()),
        device: resolved.as_ref().and_then(|value| value.device.clone()),
        dtype: resolved.as_ref().and_then(|value| value.dtype.clone()),
    };
    let output_size_bytes = fs::metadata(&output_path)
        .map_err(|error| format!("taille de sortie inaccessible : {error}"))?
        .len();
    Ok(UpscaleResponse {
        run_id: item
            .run_id
            .ok_or_else(|| "identifiant du run absent de la preuve".to_string())?,
        run_directory: batch_directory.display().to_string(),
        output_path: output_path.display().to_string(),
        job_journal: job_journal.display().to_string(),
        status: "succeeded".into(),
        scale: request.scale,
        duration_ms: started.elapsed().as_millis(),
        reproducibility_status: batch.model_session.reproducibility_status,
        quality_metrics: run_evidence.quality_metrics,
        runtime,
        output_format,
        output_width: delivery.width,
        output_height: delivery.height,
        output_size_bytes,
        conflict_action: item.input.conflict_action,
        delivery_verification_status: delivery.verification_status,
    })
}

#[tauri::command]
pub async fn run_upscale(
    request: UpscaleRequest,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: State<'_, UpscaleTasks>,
    app: tauri::AppHandle,
) -> Result<UpscaleResponse, String> {
    let tasks = tasks.inner().clone();
    let task_guard = tasks.reserve(&operation_id)?;
    let response = tauri::async_runtime::spawn_blocking(move || {
        run_upscale_blocking(request, operation_id, on_event, tasks, task_guard)
    })
    .await
    .map_err(|error| format!("traitement local interrompu : {error}"))??;
    app.asset_protocol_scope()
        .allow_file(&response.output_path)
        .map_err(|error| format!("sortie créée mais aperçu non autorisé : {error}"))?;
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

#[cfg(test)]
mod tests {
    use super::*;
    use std::process::ExitStatus;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[cfg(unix)]
    fn exit_status(code: i32) -> ExitStatus {
        use std::os::unix::process::ExitStatusExt;
        ExitStatus::from_raw(code << 8)
    }

    #[test]
    fn accepts_only_supported_image_extensions() {
        assert_eq!(image_extension(Path::new("photo.JPEG")).unwrap(), "jpeg");
        assert!(image_extension(Path::new("notes.txt")).is_err());
        assert_eq!(validated_output_format("WebP").unwrap(), "webp");
        assert!(validated_output_format("gif").is_err());
    }

    #[test]
    #[cfg(unix)]
    fn parses_the_typed_batch_envelope() {
        let stdout = br#"{"status":"succeeded","result":{"batch_id":"batch-1","batch_directory":"/tmp/batch-1","job_journal":"/tmp/batch-1/job.json","succeeded":1,"failed":0,"outputs":["/tmp/photo-upscaled-2x.png"],"delivery_spec":{"format":"png"}},"error":null}"#;
        let output = Output {
            status: exit_status(0),
            stdout: stdout.to_vec(),
            stderr: Vec::new(),
        };
        let envelope: MachineEnvelope<BatchRunResult> = parse_machine_envelope(&output).unwrap();
        let result = envelope.result.unwrap();
        assert_eq!(result.batch_id, "batch-1");
        assert_eq!(result.outputs, vec!["/tmp/photo-upscaled-2x.png"]);
        assert_eq!(result.delivery_spec.format, "png");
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
                input_path: input_path.display().to_string(),
                output_root: output_root.display().to_string(),
                scale: 2,
                output_format: "png".into(),
                engine_id: LANCZOS_ENGINE_ID.into(),
            },
            "test-operation".into(),
            Channel::new(|_| Ok(())),
            tasks,
            task_guard,
        )
        .unwrap();

        assert_eq!(response.status, "succeeded");
        assert_eq!(response.scale, 2);
        assert!(Path::new(&response.output_path).is_file());
        assert!(Path::new(&response.job_journal).is_file());
        assert_eq!(response.runtime.device.as_deref(), Some("cpu"));
        assert_eq!(response.output_format, "png");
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

        fs::remove_dir_all(output_root).unwrap();
    }
}
