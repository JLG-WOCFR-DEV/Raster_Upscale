use serde::{Deserialize, Serialize};
use std::env;
use std::ffi::{OsStr, OsString};
use std::io::{BufRead, BufReader, Read, Write};
use std::path::Path;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::{Arc, Mutex, mpsc};
use std::thread;
use std::time::Duration;

const CONTROLLER_PROTOCOL: &str = "raster-upscale-desktop-controller";
const CONTROLLER_SCHEMA_VERSION: u8 = 1;
const MAX_CONTROLLER_LINE_BYTES: usize = 64 * 1024;
const CONTROLLER_RESPONSE_TIMEOUT: Duration = Duration::from_secs(3);
const CONTROLLER_SHUTDOWN_TIMEOUT: Duration = Duration::from_millis(500);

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

#[derive(Clone, Default)]
pub struct DesktopController {
    registry: Arc<Mutex<ControllerRegistry>>,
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
}

impl DesktopController {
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
        let recovered = needs_start && registry.generation > 0;
        if needs_start {
            stop_process(registry.process.take());
            start_process(&mut registry, program, current_dir)?;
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
            start_process(&mut registry, program, current_dir)?;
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
        if self.child.try_wait().ok().flatten().is_none() {
            let _ = self.shutdown("shutdown-drop");
            let started = std::time::Instant::now();
            while started.elapsed() < CONTROLLER_SHUTDOWN_TIMEOUT {
                if self.child.try_wait().ok().flatten().is_some() {
                    return;
                }
                thread::sleep(Duration::from_millis(10));
            }
            let _ = self.child.kill();
            let _ = self.child.wait();
        }
    }
}

impl ControllerProcess {
    fn ping(&mut self, request_id: &str) -> Result<(), String> {
        self.send("ping", request_id)?;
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
        self.send("shutdown", request_id)?;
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

    fn send(&mut self, command: &str, request_id: &str) -> Result<(), String> {
        let mut payload = serde_json::to_vec(&ControllerCommand {
            schema_version: CONTROLLER_SCHEMA_VERSION,
            command,
            request_id,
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

fn start_process(
    registry: &mut ControllerRegistry,
    program: &OsStr,
    current_dir: &Path,
) -> Result<(), String> {
    let mut command = Command::new(program);
    command
        .args(["-m", "raster_upscale.desktop.controller"])
        .current_dir(current_dir)
        .env_clear()
        .env("PYTHONUTF8", "1")
        .env("PYTHONUNBUFFERED", "1")
        .env("PYTHONDONTWRITEBYTECODE", "1")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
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
    let hello_line = match receiver.recv_timeout(CONTROLLER_RESPONSE_TIMEOUT) {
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
            return Err("handshake du contrôleur local absent après 3 secondes".into());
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
    let expected_capabilities = ["ping", "shutdown"];
    if hello.schema_version != CONTROLLER_SCHEMA_VERSION
        || hello.protocol != CONTROLLER_PROTOCOL
        || hello.event != "hello"
        || hello.process_id != child.id()
        || !valid_version(&hello.core_version)
        || !valid_controller_id(&hello.controller_id)
        || hello.capabilities != expected_capabilities
        || hello.max_request_bytes != MAX_CONTROLLER_LINE_BYTES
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
    fn handshakes_and_recovers_after_an_unexpected_controller_exit() {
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
    fn rejects_controller_ids_outside_the_exact_handshake_shape() {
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
                "capabilities": ["ping", "shutdown"],
                "max_request_bytes": MAX_CONTROLLER_LINE_BYTES,
                "unexpected": true
            }))
            .is_err()
        );
    }
}
