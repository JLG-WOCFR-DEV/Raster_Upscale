//! Processus, résolution du cœur et registre unique des opérations natives.

use super::RUNTIME_PROBE_TIMEOUT;
use super::contracts::{
    MachineEnvelope, UpscaleProgressEvent, VersionResult, parse_machine_envelope,
    progress_event_from_line,
};
use super::repo_root;
use crate::controller::{DesktopController, DesktopControllerExecutionEvent};
use std::collections::HashMap;
use std::env;
use std::ffi::{OsStr, OsString};
use std::fs;
use std::io::{BufReader, Read};
#[cfg(unix)]
use std::os::unix::process::ExitStatusExt;
#[cfg(windows)]
use std::os::windows::process::ExitStatusExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};
use std::sync::{Arc, Mutex, OnceLock};
use std::thread;
use std::time::{Duration, Instant};
use tauri::{State, ipc::Channel};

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

pub(super) struct UpscaleTaskGuard {
    operation_id: String,
    tasks: UpscaleTasks,
}

#[derive(Debug, Clone)]
pub(super) struct Interpreter {
    pub(super) program: OsString,
    pub(super) label: String,
    pub(super) source: String,
}

impl Drop for UpscaleTaskGuard {
    fn drop(&mut self) {
        self.tasks.remove(&self.operation_id);
    }
}

pub(super) enum CancelRequest {
    Missing,
    PendingSpawn,
    Running(u32),
}

pub(super) enum PauseRequest {
    Missing,
    PendingReady,
    Running(u32),
}

pub(super) enum ReadyControl {
    None,
    Pause(u32),
}

impl UpscaleTasks {
    pub(super) fn is_cancel_requested(&self, operation_id: &str) -> bool {
        self.active.lock().map_or(true, |active| {
            active
                .get(operation_id)
                .is_none_or(|task| task.cancel_requested)
        })
    }

    pub(super) fn reserve(&self, operation_id: &str) -> Result<UpscaleTaskGuard, String> {
        self.reserve_kind(operation_id, true)
    }

    pub(super) fn reserve_nonpausable(
        &self,
        operation_id: &str,
    ) -> Result<UpscaleTaskGuard, String> {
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

    pub(super) fn attach_pid(&self, operation_id: &str, pid: u32) -> Result<bool, String> {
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

    pub(super) fn request_cancel(&self, operation_id: &str) -> Result<CancelRequest, String> {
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

    pub(super) fn request_pause(&self, operation_id: &str) -> Result<PauseRequest, String> {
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

    pub(super) fn mark_control_ready(&self, operation_id: &str) -> Result<ReadyControl, String> {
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

pub(super) fn interpreter_working_directory(interpreter: &Interpreter) -> PathBuf {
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

pub(super) fn interpreter_candidates() -> Result<Vec<Interpreter>, String> {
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

pub(super) fn run_python_with_environment(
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

pub(super) fn run_python(interpreter: &Interpreter, arguments: &[&str]) -> Result<Output, String> {
    run_python_with_environment(interpreter, arguments, &[])
}

pub(super) fn run_command_with_timeout(
    command: &mut Command,
    timeout: Duration,
    label: &str,
) -> Result<Output, String> {
    run_command_with_timeout_and_cancel(command, timeout, label, None)
}

pub(super) fn run_command_with_timeout_and_cancel(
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

#[cfg(unix)]
pub(super) fn interrupt_process(pid: u32) -> Result<(), String> {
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
pub(super) fn interrupt_process(_pid: u32) -> Result<(), String> {
    Err("l’annulation coopérative est disponible sur macOS et Unix".into())
}

#[cfg(unix)]
pub(super) fn pause_process(pid: u32) -> Result<(), String> {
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
pub(super) fn pause_process(_pid: u32) -> Result<(), String> {
    Err("la pause coopérative est disponible sur macOS et Unix".into())
}

pub(super) fn run_python_streaming(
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
pub(super) fn exit_status_from_code(exit_code: i32) -> std::process::ExitStatus {
    let raw = if exit_code >= 0 {
        (exit_code & 0xff) << 8
    } else {
        (-exit_code) & 0x7f
    };
    std::process::ExitStatus::from_raw(raw)
}

#[cfg(windows)]
pub(super) fn exit_status_from_code(exit_code: i32) -> std::process::ExitStatus {
    std::process::ExitStatus::from_raw(exit_code as u32)
}

pub(super) fn probe_interpreter(interpreter: &Interpreter) -> Result<String, String> {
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

pub(super) fn resolve_runtime() -> Result<(Interpreter, String), String> {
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

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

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
    #[cfg(unix)]
    fn interrupts_a_running_local_process_with_sigint() {
        use std::os::unix::process::ExitStatusExt;

        let mut child = Command::new("sleep").arg("10").spawn().unwrap();
        interrupt_process(child.id()).unwrap();
        let status = child.wait().unwrap();

        assert!(!status.success());
        assert_eq!(status.signal(), Some(libc::SIGINT));
    }
}
