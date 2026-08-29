use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::env;
use std::ffi::OsString;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};
use std::time::Instant;
use tauri::Manager;

const SUPPORTED_IMAGE_EXTENSIONS: &[&str] = &["bmp", "jpeg", "jpg", "png", "tif", "tiff", "webp"];
const MAX_ERROR_CHARS: usize = 4_096;

#[derive(Debug, Clone)]
struct Interpreter {
    program: OsString,
    label: String,
    source: String,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct UpscaleRequest {
    input_path: String,
    output_root: String,
    scale: u8,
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
struct RunResult {
    run_id: String,
    run_directory: String,
    output: String,
    job_journal: String,
    status: String,
    reproducibility_status: String,
    #[serde(default)]
    quality_metrics: BTreeMap<String, f64>,
    runtime: RunRuntime,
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
    let stdout = bounded_text(&output.stdout);
    serde_json::from_str(&stdout).map_err(|error| {
        let stderr = bounded_text(&output.stderr);
        let detail = if stderr.is_empty() { stdout } else { stderr };
        format!("réponse JSON locale invalide ({error}) : {detail}")
    })
}

fn run_python(interpreter: &Interpreter, arguments: &[&str]) -> Result<Output, String> {
    Command::new(&interpreter.program)
        .args(["-m", "raster_upscale"])
        .args(arguments)
        .env("PYTHONUTF8", "1")
        .output()
        .map_err(|error| format!("impossible de lancer {} : {error}", interpreter.label))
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
    let resolved = tauri::async_runtime::spawn_blocking(resolve_runtime)
        .await
        .map_err(|error| format!("vérification locale interrompue : {error}"))?;
    Ok(match resolved {
        Ok((interpreter, version)) => RuntimeProbe {
            available: true,
            version: Some(version),
            interpreter: Some(interpreter.label),
            source: Some(interpreter.source),
            detail: "Lanczos CPU prêt, traitement entièrement local".into(),
        },
        Err(error) => RuntimeProbe {
            available: false,
            version: None,
            interpreter: None,
            source: None,
            detail: error,
        },
    })
}

fn run_upscale_blocking(request: UpscaleRequest) -> Result<UpscaleResponse, String> {
    if !matches!(request.scale, 2 | 4) {
        return Err("le facteur d’agrandissement doit être 2× ou 4×".into());
    }
    let (input_path, _, _) = canonical_image(&request.input_path)?;
    let output_root = canonical_output_root(&request.output_root)?;
    let (interpreter, _) = resolve_runtime()?;
    let input = input_path
        .to_str()
        .ok_or_else(|| "chemin source non UTF-8".to_string())?;
    let destination = output_root
        .to_str()
        .ok_or_else(|| "chemin de destination non UTF-8".to_string())?;
    let scale = request.scale.to_string();
    let started = Instant::now();
    let output = run_python(
        &interpreter,
        &[
            "run",
            "--model",
            "lanczos",
            "--input",
            input,
            "--output-root",
            destination,
            "--scale",
            &scale,
            "--device",
            "cpu",
            "--dtype",
            "uint8",
            "--json",
            "--progress",
            "off",
            "--no-report",
        ],
    )?;
    let envelope: MachineEnvelope<RunResult> = parse_machine_envelope(&output)?;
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
    let resolved = result.runtime.resolved;
    let runtime = UpscaleRuntime {
        status: result.runtime.status,
        runtime_id: resolved.as_ref().and_then(|value| value.runtime_id.clone()),
        framework: resolved.as_ref().and_then(|value| value.framework.clone()),
        provider: resolved.as_ref().and_then(|value| value.provider.clone()),
        device: resolved.as_ref().and_then(|value| value.device.clone()),
        dtype: resolved.as_ref().and_then(|value| value.dtype.clone()),
    };
    let output_path = Path::new(&result.output)
        .canonicalize()
        .map_err(|error| format!("sortie annoncée mais inaccessible : {error}"))?;
    image_extension(&output_path)?;
    Ok(UpscaleResponse {
        run_id: result.run_id,
        run_directory: result.run_directory,
        output_path: output_path.display().to_string(),
        job_journal: result.job_journal,
        status: result.status,
        scale: request.scale,
        duration_ms: started.elapsed().as_millis(),
        reproducibility_status: result.reproducibility_status,
        quality_metrics: result.quality_metrics,
        runtime,
    })
}

#[tauri::command]
pub async fn run_upscale(
    request: UpscaleRequest,
    app: tauri::AppHandle,
) -> Result<UpscaleResponse, String> {
    let response = tauri::async_runtime::spawn_blocking(move || run_upscale_blocking(request))
        .await
        .map_err(|error| format!("traitement local interrompu : {error}"))??;
    app.asset_protocol_scope()
        .allow_file(&response.output_path)
        .map_err(|error| format!("sortie créée mais aperçu non autorisé : {error}"))?;
    Ok(response)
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
    }

    #[test]
    #[cfg(unix)]
    fn parses_the_typed_run_envelope() {
        let stdout = br#"{"status":"succeeded","result":{"run_id":"run-1","run_directory":"/tmp/run-1","output":"/tmp/run-1/output.png","job_journal":"/tmp/run-1/job.json","status":"succeeded","reproducibility_status":"qualified","quality_metrics":{"mae":1.25},"runtime":{"status":"verified","resolved":{"runtime_id":"pillow-lanczos","framework":"pillow","provider":"pillow-cpu","device":"cpu","dtype":"uint8"}}},"error":null}"#;
        let output = Output {
            status: exit_status(0),
            stdout: stdout.to_vec(),
            stderr: Vec::new(),
        };
        let envelope: MachineEnvelope<RunResult> = parse_machine_envelope(&output).unwrap();
        let result = envelope.result.unwrap();
        assert_eq!(result.run_id, "run-1");
        assert_eq!(result.quality_metrics["mae"], 1.25);
        assert_eq!(
            result.runtime.resolved.unwrap().device.as_deref(),
            Some("cpu")
        );
    }

    #[test]
    fn bounds_process_errors_before_they_cross_ipc() {
        let text = bounded_text("é".repeat(MAX_ERROR_CHARS + 10).as_bytes());
        assert_eq!(text.chars().count(), MAX_ERROR_CHARS + 1);
        assert!(text.ends_with('…'));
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
        let input_path = repo_root().join(
            "app/public/fixtures/evidence-root/benchmarks/macos-fixture/runs/\
             macos-text-01/artifacts/output-preview.png",
        );
        let response = run_upscale_blocking(UpscaleRequest {
            input_path: input_path.display().to_string(),
            output_root: output_root.display().to_string(),
            scale: 2,
        })
        .unwrap();

        assert_eq!(response.status, "succeeded");
        assert_eq!(response.scale, 2);
        assert!(Path::new(&response.output_path).is_file());
        assert!(Path::new(&response.job_journal).is_file());
        assert_eq!(response.runtime.device.as_deref(), Some("cpu"));

        fs::remove_dir_all(output_root).unwrap();
    }
}
