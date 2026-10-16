use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::BTreeMap;
use std::env;
use std::ffi::{OsStr, OsString};
use std::fs::{self, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
#[cfg(unix)]
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
#[cfg(unix)]
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex, mpsc};
use std::thread;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

const CONTROLLER_PROTOCOL: &str = "raster-upscale-desktop-controller";
const CONTROLLER_SCHEMA_VERSION: u8 = 1;
const MAX_CONTROLLER_LINE_BYTES: usize = 64 * 1024;
const MAX_EXECUTION_REQUEST_BYTES: usize = 1024 * 1024;
const MAX_EXECUTION_RESPONSE_BYTES: usize = 8 * 1024 * 1024;
const CONTROLLER_HANDSHAKE_TIMEOUT: Duration = Duration::from_secs(10);
const CONTROLLER_RESPONSE_TIMEOUT: Duration = Duration::from_secs(3);
const CONTROLLER_SHUTDOWN_TIMEOUT: Duration = Duration::from_millis(500);
static TEMP_CONTROLLER_COUNTER: AtomicU64 = AtomicU64::new(0);

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DesktopControllerProbe {
    available: bool,
    protocol_version: u8,
    core_version: Option<String>,
    generation: u64,
    restart_count: u64,
    recovered: bool,
}

impl DesktopControllerProbe {
    pub fn unavailable() -> Self {
        Self {
            available: false,
            protocol_version: CONTROLLER_SCHEMA_VERSION,
            core_version: None,
            generation: 0,
            restart_count: 0,
            recovered: false,
        }
    }

    pub fn core_version(&self) -> Option<&str> {
        self.core_version.as_deref()
    }
}

#[derive(Clone)]
pub struct DesktopController {
    registry: Arc<Mutex<ControllerRegistry>>,
    state_root: Arc<PathBuf>,
}

impl Default for DesktopController {
    fn default() -> Self {
        let counter = TEMP_CONTROLLER_COUNTER.fetch_add(1, Ordering::Relaxed);
        Self::new(env::temp_dir().join(format!(
            "raster-upscale-controller-{}-{counter}",
            std::process::id()
        )))
    }
}

#[derive(Default)]
struct ControllerRegistry {
    process: Option<ControllerProcess>,
    generation: u64,
    restart_count: u64,
    request_counter: u64,
}

struct ControllerProcess {
    child: Child,
    stdin: ChildStdin,
    output: mpsc::Receiver<ControllerOutput>,
    controller_id: String,
    core_version: String,
    program: OsString,
}

enum ControllerOutput {
    Line(Vec<u8>),
    Closed,
    Oversized,
    Unreadable,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ControllerHello {
    schema_version: u8,
    protocol: String,
    event: String,
    controller_id: String,
    process_id: u32,
    core_version: String,
    capabilities: Vec<String>,
    max_request_bytes: usize,
    max_execution_request_bytes: usize,
    max_execution_response_bytes: usize,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ControllerPong {
    schema_version: u8,
    protocol: String,
    event: String,
    controller_id: String,
    request_id: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ControllerStopped {
    schema_version: u8,
    protocol: String,
    event: String,
    controller_id: String,
    request_id: String,
}

#[derive(Serialize)]
struct ControllerCommand<'a> {
    schema_version: u8,
    command: &'a str,
    request_id: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    operation_id: Option<&'a str>,
}

#[derive(Serialize)]
struct ControllerExecutionRequest<'a> {
    schema_version: u8,
    operation_id: &'a str,
    command: &'a str,
    arguments: &'a [String],
    environment: BTreeMap<String, String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ControllerExecutionResponse {
    schema_version: u8,
    operation_id: String,
    status: String,
    exit_code: i32,
    stdout: String,
    stderr: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ControllerExecutionEvent {
    schema_version: u8,
    protocol: String,
    event: String,
    controller_id: String,
    request_id: String,
    operation_id: Option<String>,
    process_id: Option<u32>,
    exit_code: Option<i32>,
    progress: Option<Value>,
    code: Option<String>,
    retryable: Option<bool>,
}

pub struct DesktopControllerOutput {
    pub exit_code: i32,
    pub stdout: Vec<u8>,
    pub stderr: Vec<u8>,
}

pub enum DesktopControllerExecutionEvent {
    Accepted(u32),
    Progress(Value),
}

struct ControllerExecutionFiles {
    request: PathBuf,
    response: PathBuf,
}

impl Drop for ControllerExecutionFiles {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.request);
        let _ = fs::remove_file(&self.response);
    }
}

impl DesktopController {
    pub fn new(state_root: PathBuf) -> Self {
        Self {
            registry: Arc::new(Mutex::new(ControllerRegistry::default())),
            state_root: Arc::new(state_root),
        }
    }

    pub fn probe(
        &self,
        program: &OsStr,
        current_dir: &Path,
    ) -> Result<DesktopControllerProbe, String> {
        let mut registry = self
            .registry
            .lock()
            .map_err(|_| "registre du contrôleur local indisponible".to_string())?;
        let needs_start = match registry.process.as_mut() {
            Some(process) if process.program != program => true,
            Some(process) => process
                .child
                .try_wait()
                .map_err(|error| format!("état du contrôleur local illisible : {error}"))?
                .is_some(),
            None => true,
        };
        let mut recovered = needs_start && registry.generation > 0;
        if needs_start {
            stop_process(registry.process.take());
            recovered |=
                start_process_with_recovery(&mut registry, program, current_dir, &self.state_root)?;
        }

        registry.request_counter += 1;
        let request_id = format!("probe-{}-{}", registry.generation, registry.request_counter);
        let ping_result = registry
            .process
            .as_mut()
            .ok_or_else(|| "contrôleur local absent après démarrage".to_string())?
            .ping(&request_id);
        let recovered = if ping_result.is_err() {
            stop_process(registry.process.take());
            start_process(&mut registry, program, current_dir, &self.state_root)?;
            registry.request_counter += 1;
            let retry_id = format!("probe-{}-{}", registry.generation, registry.request_counter);
            registry
                .process
                .as_mut()
                .ok_or_else(|| "contrôleur local absent après récupération".to_string())?
                .ping(&retry_id)?;
            true
        } else {
            recovered
        };

        let process = registry
            .process
            .as_ref()
            .ok_or_else(|| "contrôleur local non disponible".to_string())?;
        Ok(DesktopControllerProbe {
            available: true,
            protocol_version: CONTROLLER_SCHEMA_VERSION,
            core_version: Some(process.core_version.clone()),
            generation: registry.generation,
            restart_count: registry.restart_count,
            recovered,
        })
    }

    pub fn repair(
        &self,
        program: &OsStr,
        current_dir: &Path,
    ) -> Result<DesktopControllerProbe, String> {
        let mut registry = self
            .registry
            .lock()
            .map_err(|_| "registre du contrôleur local indisponible".to_string())?;
        stop_process(registry.process.take());
        start_process_with_recovery(&mut registry, program, current_dir, &self.state_root)?;

        registry.request_counter += 1;
        let request_id = format!(
            "repair-{}-{}",
            registry.generation, registry.request_counter
        );
        let ping_result = registry
            .process
            .as_mut()
            .ok_or_else(|| "contrôleur local absent après réparation".to_string())?
            .ping(&request_id);
        if ping_result.is_err() {
            stop_process(registry.process.take());
            start_process_with_recovery(&mut registry, program, current_dir, &self.state_root)?;
            registry.request_counter += 1;
            let retry_id = format!(
                "repair-{}-{}",
                registry.generation, registry.request_counter
            );
            registry
                .process
                .as_mut()
                .ok_or_else(|| "contrôleur local absent après seconde réparation".to_string())?
                .ping(&retry_id)?;
        }

        let process = registry
            .process
            .as_ref()
            .ok_or_else(|| "contrôleur local non disponible après réparation".to_string())?;
        Ok(DesktopControllerProbe {
            available: true,
            protocol_version: CONTROLLER_SCHEMA_VERSION,
            core_version: Some(process.core_version.clone()),
            generation: registry.generation,
            restart_count: registry.restart_count,
            recovered: true,
        })
    }

    pub fn execute(
        &self,
        program: &OsStr,
        current_dir: &Path,
        command: &str,
        arguments: &[String],
        environment: &[(OsString, OsString)],
        operation_id: &str,
        mut on_event: impl FnMut(DesktopControllerExecutionEvent),
    ) -> Result<DesktopControllerOutput, String> {
        if !matches!(
            command,
            "audition.run"
                | "batch.run"
                | "models.fetch-asset"
                | "export.deliveries"
                | "runtime.seedvr2.prepare"
                | "runtime.seedvr2.install"
        ) {
            return Err("commande d’exécution locale non autorisée".into());
        }
        self.probe(program, current_dir)?;
        ensure_state_root(&self.state_root)?;
        let mut registry = self
            .registry
            .lock()
            .map_err(|_| "registre du contrôleur local indisponible".to_string())?;
        registry.request_counter += 1;
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|value| value.as_nanos())
            .unwrap_or(registry.request_counter as u128);
        let request_id = format!(
            "execute-{}-{}-{nonce}",
            std::process::id(),
            registry.request_counter
        );
        let request_path = self.state_root.join(format!("{request_id}.request.json"));
        let response_path = self.state_root.join(format!("{request_id}.response.json"));
        let _files = ControllerExecutionFiles {
            request: request_path.clone(),
            response: response_path.clone(),
        };
        let payload = serde_json::to_vec(&ControllerExecutionRequest {
            schema_version: CONTROLLER_SCHEMA_VERSION,
            operation_id,
            command,
            arguments,
            environment: execution_environment(environment)?,
        })
        .map_err(|error| format!("requête d’exécution locale invalide : {error}"))?;
        if payload.len() > MAX_EXECUTION_REQUEST_BYTES {
            return Err("requête d’exécution locale trop volumineuse".into());
        }
        write_private_file(&request_path, &payload)?;
        let process = registry
            .process
            .as_mut()
            .ok_or_else(|| "contrôleur local absent avant l’exécution".to_string())?;
        process.send_execute(&request_id, operation_id)?;

        let exit_code = loop {
            let line = match process.receive_without_timeout() {
                Ok(line) => line,
                Err(error) => return Err(error),
            };
            let event: ControllerExecutionEvent = serde_json::from_slice(&line)
                .map_err(|_| "événement d’exécution du contrôleur local invalide".to_string())?;
            if event.schema_version != CONTROLLER_SCHEMA_VERSION
                || event.protocol != CONTROLLER_PROTOCOL
                || event.controller_id != process.controller_id
                || event.request_id != request_id
                || event.operation_id.as_deref() != Some(operation_id)
            {
                return Err("événement d’exécution du contrôleur local incompatible".into());
            }
            match event.event.as_str() {
                "accepted" => {
                    let pid = event.process_id.ok_or_else(|| {
                        "PID absent de l’acceptation du contrôleur local".to_string()
                    })?;
                    on_event(DesktopControllerExecutionEvent::Accepted(pid));
                }
                "progress" => {
                    let progress = event.progress.ok_or_else(|| {
                        "progression absente de l’événement du contrôleur local".to_string()
                    })?;
                    on_event(DesktopControllerExecutionEvent::Progress(progress));
                }
                "completed" => {
                    break event
                        .exit_code
                        .ok_or_else(|| "code de sortie absent du contrôleur local".to_string())?;
                }
                "signalled" => {}
                "error" => {
                    let code = event
                        .code
                        .unwrap_or_else(|| "controller.unknown".to_string());
                    let retryable = event.retryable.unwrap_or(false);
                    return Err(format!(
                        "le contrôleur local a refusé l’exécution ({code}, retryable={retryable})"
                    ));
                }
                _ => return Err("événement d’exécution du contrôleur local inconnu".into()),
            }
        };

        let response_payload = read_bounded_regular_file(
            &response_path,
            MAX_EXECUTION_RESPONSE_BYTES,
            "réponse d’exécution locale",
        )?;
        let _ = fs::remove_file(&response_path);
        let response: ControllerExecutionResponse = serde_json::from_slice(&response_payload)
            .map_err(|_| "réponse d’exécution locale invalide".to_string())?;
        if response.schema_version != CONTROLLER_SCHEMA_VERSION
            || response.operation_id != operation_id
            || response.status != "completed"
            || response.exit_code != exit_code
        {
            return Err("réponse d’exécution locale incompatible".into());
        }
        Ok(DesktopControllerOutput {
            exit_code,
            stdout: response.stdout.into_bytes(),
            stderr: response.stderr.into_bytes(),
        })
    }

    #[cfg(test)]
    fn terminate_for_test(&self) {
        if let Ok(mut registry) = self.registry.lock()
            && let Some(process) = registry.process.as_mut()
        {
            let _ = process.child.kill();
            let _ = process.child.wait();
        }
    }

    #[cfg(test)]
    fn shutdown_for_test(&self) -> Result<(), String> {
        let mut registry = self
            .registry
            .lock()
            .map_err(|_| "registre du contrôleur local indisponible".to_string())?;
        registry.request_counter += 1;
        let request_id = format!(
            "shutdown-{}-{}",
            registry.generation, registry.request_counter
        );
        if let Some(process) = registry.process.as_mut() {
            process.shutdown(&request_id)?;
            process
                .child
                .wait()
                .map_err(|error| format!("arrêt du contrôleur local interrompu : {error}"))?;
        }
        registry.process = None;
        Ok(())
    }
}

impl Drop for ControllerProcess {
    fn drop(&mut self) {
        let process_group_id = self.child.id();
        if self.child.try_wait().ok().flatten().is_some() {
            kill_process_group(process_group_id);
            return;
        }
        let _ = self.shutdown("shutdown-drop");
        let started = std::time::Instant::now();
        while started.elapsed() < CONTROLLER_SHUTDOWN_TIMEOUT {
            if self.child.try_wait().ok().flatten().is_some() {
                return;
            }
            thread::sleep(Duration::from_millis(10));
        }
        kill_process_group(process_group_id);
        let _ = self.child.wait();
    }
}

impl ControllerProcess {
    fn ping(&mut self, request_id: &str) -> Result<(), String> {
        self.send("ping", request_id, None)?;
        let line = self.receive()?;
        let pong: ControllerPong = serde_json::from_slice(&line)
            .map_err(|_| "réponse ping du contrôleur local invalide".to_string())?;
        if pong.schema_version != CONTROLLER_SCHEMA_VERSION
            || pong.protocol != CONTROLLER_PROTOCOL
            || pong.event != "pong"
            || pong.controller_id != self.controller_id
            || pong.request_id != request_id
        {
            return Err("réponse ping du contrôleur local incompatible".into());
        }
        Ok(())
    }

    fn shutdown(&mut self, request_id: &str) -> Result<(), String> {
        self.send("shutdown", request_id, None)?;
        let line = self.receive_with_timeout(CONTROLLER_SHUTDOWN_TIMEOUT)?;
        let stopped: ControllerStopped = serde_json::from_slice(&line)
            .map_err(|_| "réponse d’arrêt du contrôleur local invalide".to_string())?;
        if stopped.schema_version != CONTROLLER_SCHEMA_VERSION
            || stopped.protocol != CONTROLLER_PROTOCOL
            || stopped.event != "stopped"
            || stopped.controller_id != self.controller_id
            || stopped.request_id != request_id
        {
            return Err("réponse d’arrêt du contrôleur local incompatible".into());
        }
        Ok(())
    }

    fn send_execute(&mut self, request_id: &str, operation_id: &str) -> Result<(), String> {
        self.send("execute", request_id, Some(operation_id))
    }

    fn send(
        &mut self,
        command: &str,
        request_id: &str,
        operation_id: Option<&str>,
    ) -> Result<(), String> {
        let mut payload = serde_json::to_vec(&ControllerCommand {
            schema_version: CONTROLLER_SCHEMA_VERSION,
            command,
            request_id,
            operation_id,
        })
        .map_err(|error| format!("commande du contrôleur local invalide : {error}"))?;
        payload.push(b'\n');
        if payload.len() > MAX_CONTROLLER_LINE_BYTES {
            return Err("commande du contrôleur local trop volumineuse".into());
        }
        self.stdin
            .write_all(&payload)
            .and_then(|_| self.stdin.flush())
            .map_err(|error| format!("commande du contrôleur local interrompue : {error}"))
    }

    fn receive(&self) -> Result<Vec<u8>, String> {
        self.receive_with_timeout(CONTROLLER_RESPONSE_TIMEOUT)
    }

    fn receive_without_timeout(&self) -> Result<Vec<u8>, String> {
        match self.output.recv() {
            Ok(ControllerOutput::Line(line)) => Ok(line),
            Ok(ControllerOutput::Oversized) => {
                Err("réponse du contrôleur local trop volumineuse".into())
            }
            Ok(ControllerOutput::Unreadable) => Err("réponse du contrôleur local illisible".into()),
            Ok(ControllerOutput::Closed) => Err("contrôleur local arrêté sans réponse".into()),
            Err(_) => Err("transport du contrôleur local fermé".into()),
        }
    }

    fn receive_with_timeout(&self, timeout: Duration) -> Result<Vec<u8>, String> {
        match self.output.recv_timeout(timeout) {
            Ok(ControllerOutput::Line(line)) => Ok(line),
            Ok(ControllerOutput::Oversized) => {
                Err("réponse du contrôleur local trop volumineuse".into())
            }
            Ok(ControllerOutput::Unreadable) => Err("réponse du contrôleur local illisible".into()),
            Ok(ControllerOutput::Closed) => Err("contrôleur local arrêté sans réponse".into()),
            Err(mpsc::RecvTimeoutError::Timeout) => {
                Err("le contrôleur local n’a pas répondu dans le délai borné".into())
            }
            Err(mpsc::RecvTimeoutError::Disconnected) => {
                Err("transport du contrôleur local fermé".into())
            }
        }
    }
}

fn ensure_state_root(path: &Path) -> Result<(), String> {
    if !path.is_absolute() {
        return Err("dossier privé du contrôleur local non absolu".into());
    }
    if let Ok(metadata) = fs::symlink_metadata(path) {
        if metadata.file_type().is_symlink() || !metadata.is_dir() {
            return Err("dossier privé du contrôleur local invalide".into());
        }
    } else {
        fs::create_dir_all(path)
            .map_err(|error| format!("création du dossier privé local impossible : {error}"))?;
    }
    #[cfg(unix)]
    fs::set_permissions(path, fs::Permissions::from_mode(0o700))
        .map_err(|error| format!("permissions du dossier privé local invalides : {error}"))?;
    Ok(())
}

fn execution_environment(
    environment: &[(OsString, OsString)],
) -> Result<BTreeMap<String, String>, String> {
    const ALLOWED_KEYS: &[&str] = &[
        "RASTER_UPSCALE_MFLUX_PYTHON",
        "RASTER_UPSCALE_MFLUX_MODEL_PATH",
        "HF_HUB_OFFLINE",
        "TRANSFORMERS_OFFLINE",
        "HF_HUB_DISABLE_TELEMETRY",
    ];
    let mut result = BTreeMap::new();
    for (key, value) in environment {
        let key = key
            .to_str()
            .ok_or_else(|| "nom d’environnement local non UTF-8".to_string())?;
        if !ALLOWED_KEYS.contains(&key) {
            return Err(format!("variable locale non autorisée : {key}"));
        }
        let value = value
            .to_str()
            .ok_or_else(|| format!("valeur locale non UTF-8 : {key}"))?;
        if result.insert(key.to_string(), value.to_string()).is_some() {
            return Err(format!("variable locale répétée : {key}"));
        }
    }
    Ok(result)
}

fn write_private_file(path: &Path, payload: &[u8]) -> Result<(), String> {
    let mut options = OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)]
    options.mode(0o600);
    let mut file = options
        .open(path)
        .map_err(|error| format!("requête privée locale inaccessible : {error}"))?;
    file.write_all(payload)
        .and_then(|_| file.sync_all())
        .map_err(|error| format!("écriture de la requête privée interrompue : {error}"))
}

fn read_bounded_regular_file(path: &Path, limit: usize, label: &str) -> Result<Vec<u8>, String> {
    let metadata =
        fs::symlink_metadata(path).map_err(|error| format!("{label} inaccessible : {error}"))?;
    if metadata.file_type().is_symlink() || !metadata.is_file() || metadata.len() > limit as u64 {
        return Err(format!("{label} hors limites"));
    }
    let file = fs::File::open(path).map_err(|error| format!("{label} illisible : {error}"))?;
    let mut payload = Vec::new();
    file.take((limit + 1) as u64)
        .read_to_end(&mut payload)
        .map_err(|error| format!("lecture de {label} interrompue : {error}"))?;
    if payload.len() > limit {
        return Err(format!("{label} trop volumineuse"));
    }
    Ok(payload)
}

fn start_process(
    registry: &mut ControllerRegistry,
    program: &OsStr,
    current_dir: &Path,
    state_root: &Path,
) -> Result<(), String> {
    ensure_state_root(state_root)?;
    let mut command = Command::new(program);
    command
        .args(["-m", "raster_upscale.desktop.controller", "--state-root"])
        .arg(state_root)
        .current_dir(current_dir)
        .env_clear()
        .env("PYTHONUTF8", "1")
        .env("PYTHONUNBUFFERED", "1")
        .env("PYTHONDONTWRITEBYTECODE", "1")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    #[cfg(unix)]
    command.process_group(0);
    if let Some(path) = env::var_os("PATH") {
        command.env("PATH", path);
    }
    let mut child = command
        .spawn()
        .map_err(|error| format!("impossible de lancer le contrôleur local : {error}"))?;
    let Some(stdin) = child.stdin.take() else {
        let _ = child.kill();
        let _ = child.wait();
        return Err("entrée du contrôleur local indisponible".into());
    };
    let Some(stdout) = child.stdout.take() else {
        let _ = child.kill();
        let _ = child.wait();
        return Err("sortie du contrôleur local indisponible".into());
    };
    let (sender, receiver) = mpsc::sync_channel(8);
    thread::spawn(move || read_controller_output(stdout, sender));
    let hello_line = match receiver.recv_timeout(CONTROLLER_HANDSHAKE_TIMEOUT) {
        Ok(ControllerOutput::Line(line)) => line,
        Ok(ControllerOutput::Oversized) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err("handshake du contrôleur local trop volumineux".into());
        }
        Ok(ControllerOutput::Unreadable) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err("handshake du contrôleur local illisible".into());
        }
        Ok(ControllerOutput::Closed) => {
            let _ = child.wait();
            return Err("contrôleur local arrêté avant son handshake".into());
        }
        Err(mpsc::RecvTimeoutError::Timeout) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err(format!(
                "handshake du contrôleur local absent après {} secondes",
                CONTROLLER_HANDSHAKE_TIMEOUT.as_secs()
            ));
        }
        Err(mpsc::RecvTimeoutError::Disconnected) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err("transport du contrôleur local fermé avant son handshake".into());
        }
    };
    let hello: ControllerHello = match serde_json::from_slice(&hello_line) {
        Ok(hello) => hello,
        Err(_) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err("handshake JSON du contrôleur local invalide".into());
        }
    };
    let expected_capabilities = ["ping", "execute", "pause", "cancel", "shutdown"];
    if hello.schema_version != CONTROLLER_SCHEMA_VERSION
        || hello.protocol != CONTROLLER_PROTOCOL
        || hello.event != "hello"
        || !controller_process_matches(hello.process_id, child.id())
        || !valid_version(&hello.core_version)
        || !valid_controller_id(&hello.controller_id)
        || hello.capabilities != expected_capabilities
        || hello.max_request_bytes != MAX_CONTROLLER_LINE_BYTES
        || hello.max_execution_request_bytes != MAX_EXECUTION_REQUEST_BYTES
        || hello.max_execution_response_bytes != MAX_EXECUTION_RESPONSE_BYTES
    {
        let _ = child.kill();
        let _ = child.wait();
        return Err("handshake du contrôleur local incompatible".into());
    }
    if registry.generation > 0 {
        registry.restart_count += 1;
    }
    registry.generation += 1;
    registry.process = Some(ControllerProcess {
        child,
        stdin,
        output: receiver,
        controller_id: hello.controller_id,
        core_version: hello.core_version,
        program: program.to_os_string(),
    });
    Ok(())
}

fn start_process_with_recovery(
    registry: &mut ControllerRegistry,
    program: &OsStr,
    current_dir: &Path,
    state_root: &Path,
) -> Result<bool, String> {
    match start_process(registry, program, current_dir, state_root) {
        Ok(()) => Ok(false),
        Err(first_error) => {
            stop_process(registry.process.take());
            start_process(registry, program, current_dir, state_root).map_err(|second_error| {
                if second_error == first_error {
                    format!(
                        "le contrôleur local n’a pas démarré après deux tentatives : {second_error}"
                    )
                } else {
                    format!(
                        "réparation automatique du contrôleur local impossible : {second_error} (première tentative : {first_error})"
                    )
                }
            })?;
            Ok(true)
        }
    }
}

#[cfg(unix)]
fn controller_process_matches(reported_process_id: u32, launched_process_id: u32) -> bool {
    if reported_process_id == launched_process_id {
        return true;
    }
    let (Ok(reported_process_id), Ok(launched_process_group)) = (
        i32::try_from(reported_process_id),
        i32::try_from(launched_process_id),
    ) else {
        return false;
    };
    // SAFETY: getpgid only observes process-group membership. The launched
    // controller is the leader of its dedicated group, and PyInstaller may
    // report the PID of the Python child that inherits that group.
    unsafe { libc::getpgid(reported_process_id) == launched_process_group }
}

#[cfg(not(unix))]
fn controller_process_matches(reported_process_id: u32, launched_process_id: u32) -> bool {
    reported_process_id == launched_process_id
}

#[cfg(unix)]
fn kill_process_group(process_group_id: u32) {
    let Ok(process_group_id) = i32::try_from(process_group_id) else {
        return;
    };
    // SAFETY: the controller is spawned as leader of this dedicated process group.
    unsafe {
        libc::kill(-process_group_id, libc::SIGKILL);
    }
}

#[cfg(not(unix))]
fn kill_process_group(_process_group_id: u32) {}

fn stop_process(process: Option<ControllerProcess>) {
    drop(process);
}

fn valid_controller_id(value: &str) -> bool {
    value.len() == 32
        && value
            .bytes()
            .all(|byte| byte.is_ascii_digit() || matches!(byte, b'a'..=b'f'))
}

fn valid_version(value: &str) -> bool {
    !value.is_empty()
        && value.len() <= 80
        && value.bytes().enumerate().all(|(index, byte)| {
            byte.is_ascii_alphanumeric()
                || (index > 0 && matches!(byte, b'.' | b'_' | b'+' | b'(' | b')' | b'-'))
        })
}

fn read_controller_output(
    stdout: std::process::ChildStdout,
    sender: mpsc::SyncSender<ControllerOutput>,
) {
    let mut reader = BufReader::new(stdout);
    loop {
        let mut line = Vec::new();
        let read = (&mut reader)
            .take((MAX_CONTROLLER_LINE_BYTES + 1) as u64)
            .read_until(b'\n', &mut line);
        match read {
            Ok(0) => {
                let _ = sender.send(ControllerOutput::Closed);
                return;
            }
            Ok(_) if line.len() > MAX_CONTROLLER_LINE_BYTES || !line.ends_with(b"\n") => {
                let _ = sender.send(ControllerOutput::Oversized);
                return;
            }
            Ok(_) => {
                line.pop();
                if line.ends_with(b"\r") {
                    line.pop();
                }
                if sender.send(ControllerOutput::Line(line)).is_err() {
                    return;
                }
            }
            Err(_) => {
                let _ = sender.send(ControllerOutput::Unreadable);
                return;
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    fn project_runtime() -> Option<(PathBuf, PathBuf)> {
        let root = Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()?
            .parent()?
            .to_path_buf();
        let python = root.join(".venv/bin/python");
        python.is_file().then_some((python, root))
    }

    #[test]
    fn runtime_controller_starts_without_repair() {
        let _runtime_guard = crate::local_runtime_test_guard();
        let (program, working_directory) = match env::var_os("RASTER_TEST_SIDECAR") {
            Some(value) => {
                let program = PathBuf::from(value);
                assert!(program.is_absolute() && program.is_file());
                let working_directory = program.parent().unwrap().to_path_buf();
                (program, working_directory)
            }
            None => {
                let Some(runtime) = project_runtime() else {
                    return;
                };
                runtime
            }
        };
        for attempt in 1..=3 {
            let controller = DesktopController::default();
            let state_root = controller.state_root.as_ref().clone();
            let started = std::time::Instant::now();
            let result = controller.probe(program.as_os_str(), &working_directory);
            let elapsed = started.elapsed();
            eprintln!("startup {attempt}: {elapsed:?}, {result:?}");
            let shutdown = controller.shutdown_for_test();
            drop(controller);
            if state_root.exists() {
                fs::remove_dir_all(state_root).unwrap();
            }
            let probe = result.expect("controller must start without manual repair");
            assert!(probe.available);
            assert!(!probe.recovered, "first launch must not require a retry");
            assert_eq!(probe.generation, 1);
            assert_eq!(probe.restart_count, 0);
            shutdown.unwrap();
            // Release gate: leave headroom below the owner's unchanged 10 s
            // handshake limit, and catch extraction regressions even when warm.
            assert!(
                elapsed < Duration::from_secs(5),
                "startup exceeded the local 5 s release budget"
            );
        }
    }

    #[test]
    fn handshakes_and_recovers_after_an_unexpected_controller_exit() {
        let _runtime_guard = crate::local_runtime_test_guard();
        let Some((python, root)) = project_runtime() else {
            return;
        };
        let controller = DesktopController::default();
        let first = controller.probe(python.as_os_str(), &root).unwrap();
        assert!(first.available);
        assert_eq!(first.protocol_version, 1);
        assert_eq!(first.generation, 1);
        assert_eq!(first.restart_count, 0);
        assert!(!first.recovered);

        controller.terminate_for_test();
        let recovered = controller.probe(python.as_os_str(), &root).unwrap();
        assert!(recovered.available);
        assert_eq!(recovered.generation, 2);
        assert_eq!(recovered.restart_count, 1);
        assert!(recovered.recovered);
        assert_eq!(recovered.core_version(), Some("0.5.0"));
        controller.shutdown_for_test().unwrap();
    }

    #[test]
    fn force_repairs_a_running_controller_generation() {
        let _runtime_guard = crate::local_runtime_test_guard();
        let Some((python, root)) = project_runtime() else {
            return;
        };
        let controller = DesktopController::default();
        let first = controller.probe(python.as_os_str(), &root).unwrap();
        let repaired = controller.repair(python.as_os_str(), &root).unwrap();

        assert!(repaired.available);
        assert!(repaired.recovered);
        assert_eq!(repaired.generation, first.generation + 1);
        assert_eq!(repaired.restart_count, first.restart_count + 1);
        assert_eq!(repaired.core_version(), Some("0.5.0"));
        controller.shutdown_for_test().unwrap();
    }

    #[cfg(unix)]
    #[test]
    fn accepts_a_reported_child_from_the_launched_process_group() {
        let mut command = Command::new("sh");
        command
            .args(["-c", "sleep 5 & echo $!; wait"])
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .process_group(0);
        let mut child = command.spawn().unwrap();
        let launched_process_id = child.id();
        let mut reported_line = String::new();
        BufReader::new(child.stdout.take().unwrap())
            .read_line(&mut reported_line)
            .unwrap();
        let reported_process_id = reported_line.trim().parse::<u32>().unwrap();

        assert_ne!(reported_process_id, launched_process_id);
        assert!(controller_process_matches(
            reported_process_id,
            launched_process_id
        ));

        kill_process_group(launched_process_id);
        child.wait().unwrap();
    }

    #[test]
    fn rejects_controller_ids_outside_the_exact_handshake_shape() {
        assert!(controller_process_matches(42, 42));
        assert!(valid_controller_id("0123456789abcdef0123456789abcdef"));
        assert!(!valid_controller_id("0123456789abcdef"));
        assert!(!valid_controller_id("zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz"));
        assert!(valid_version("0.5.0"));
        assert!(!valid_version("/Users/alice/private"));
        assert!(
            serde_json::from_value::<ControllerHello>(serde_json::json!({
                "schema_version": 1,
                "protocol": CONTROLLER_PROTOCOL,
                "event": "hello",
                "controller_id": "0123456789abcdef0123456789abcdef",
                "process_id": 42,
                "core_version": "0.5.0",
                "capabilities": ["ping", "execute", "pause", "cancel", "shutdown"],
                "max_request_bytes": MAX_CONTROLLER_LINE_BYTES,
                "max_execution_request_bytes": MAX_EXECUTION_REQUEST_BYTES,
                "max_execution_response_bytes": MAX_EXECUTION_RESPONSE_BYTES,
                "unexpected": true
            }))
            .is_err()
        );
    }
}
