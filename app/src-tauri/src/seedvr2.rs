//! Résolution et commandes bornées du runtime SeedVR2, distinct des poids.

use super::*;
#[cfg(test)]
use std::time::{SystemTime, UNIX_EPOCH};

const RUNTIME_ID: &str = "seedvr2-mflux-0.18.0-py312-macos-arm64";
static MANAGED_ROOT: OnceLock<PathBuf> = OnceLock::new();

fn compatible_host(system: &str, arch: &str, version: Option<&str>) -> Result<(), String> {
    let major = version
        .and_then(|v| v.split('.').next())
        .and_then(|v| v.parse::<u32>().ok());
    if system != "macos" || !matches!(arch, "aarch64" | "arm64") || major.is_none_or(|v| v < 14) {
        return Err(
            "SeedVR2 demande macOS 14 ou plus récent, en arm64 natif ; Intel et Rosetta refusés"
                .into(),
        );
    }
    Ok(())
}

pub fn configure_root(root: PathBuf) -> Result<(), String> {
    if !root.is_absolute() {
        return Err("la racine SeedVR2 doit être absolue".into());
    }
    MANAGED_ROOT
        .set(root)
        .map_err(|_| "racine SeedVR2 déjà configurée".into())
}

fn managed_root() -> Result<&'static Path, String> {
    MANAGED_ROOT
        .get()
        .map(PathBuf::as_path)
        .ok_or_else(|| "dossier de données SeedVR2 non configuré ; relancer l’app".into())
}

fn bounded_object(path: &Path, limit: u64) -> Result<serde_json::Value, String> {
    let metadata = fs::symlink_metadata(path)
        .map_err(|error| format!("document runtime inaccessible : {error}"))?;
    if !metadata.is_file() || metadata.len() > limit {
        return Err("document runtime absent, trop volumineux ou lié symboliquement".into());
    }
    let payload = fs::read(path).map_err(|error| format!("lecture runtime : {error}"))?;
    let value: serde_json::Value = serde_json::from_slice(&payload)
        .map_err(|_| "document runtime JSON invalide".to_string())?;
    if !value.is_object() {
        return Err("objet JSON runtime requis".into());
    }
    Ok(value)
}

fn string_field<'a>(value: &'a serde_json::Value, name: &str) -> Result<&'a str, String> {
    value[name]
        .as_str()
        .ok_or_else(|| format!("champ runtime manquant : {name}"))
}

fn verify_files(instance: &Path, expected: &str) -> Result<(), String> {
    let inventory_path = instance.join("integrity.json");
    let inventory = bounded_object(&inventory_path, 8 * 1024 * 1024)?;
    if sha256_file(&inventory_path, "inventaire runtime")? != expected {
        return Err("inventaire d’intégrité du runtime modifié".into());
    }
    let map = inventory.as_object().unwrap();
    let mut directories = vec![instance.join("python")];
    let canonical_instance = instance.canonicalize().map_err(|error| error.to_string())?;
    let mut count = 0;
    let mut bytes = 0_u64;
    while let Some(directory) = directories.pop() {
        for entry in fs::read_dir(directory).map_err(|error| error.to_string())? {
            let entry = entry.map_err(|error| error.to_string())?;
            let path = entry.path();
            let name = entry.file_name();
            if name == "__pycache__"
                || name == ".DS_Store"
                || matches!(
                    path.extension().and_then(|s| s.to_str()),
                    Some("pyc" | "pyo")
                )
            {
                continue;
            }
            let kind = entry.file_type().map_err(|error| error.to_string())?;
            if kind.is_dir() {
                directories.push(path);
                if directories.len() > 50_000 {
                    return Err("trop de répertoires runtime".into());
                }
                continue;
            }
            let canonical = path.canonicalize().map_err(|error| error.to_string())?;
            let metadata = fs::metadata(&canonical).map_err(|error| error.to_string())?;
            if !canonical.starts_with(&canonical_instance) || !metadata.is_file() {
                return Err("lien ou fichier runtime hors contrat".into());
            }
            count += 1;
            bytes = bytes.saturating_add(metadata.len());
            if count > 50_000 || bytes > 4 * 1024 * 1024 * 1024 {
                return Err("contenu runtime trop volumineux".into());
            }
            let relative = path
                .strip_prefix(instance)
                .map_err(|error| error.to_string())?
                .to_str()
                .ok_or_else(|| "chemin runtime non UTF-8".to_string())?;
            let hash = map
                .get(relative)
                .and_then(serde_json::Value::as_str)
                .ok_or_else(|| "fichier runtime non inventorié".to_string())?;
            if !valid_optional_sha256(Some(hash)) || sha256_file(&path, "fichier runtime")? != hash
            {
                return Err("fichiers installés du runtime modifiés ou incomplets".into());
            }
        }
    }
    if count != map.len() {
        return Err("fichier runtime manquant".into());
    }
    Ok(())
}

fn checked_managed_python(root: &Path) -> Result<PathBuf, String> {
    if !root.is_absolute()
        || fs::symlink_metadata(root).map_or(true, |m| m.file_type().is_symlink())
    {
        return Err("racine du runtime géré invalide".into());
    }
    let active = bounded_object(&root.join("active.json"), 16 * 1024)?;
    let instance_id = string_field(&active, "instance_id")?;
    if active["schema_version"] != 1
        || active["runtime_id"] != RUNTIME_ID
        || active["state"] != "verified"
        || instance_id.len() != 40
        || !instance_id.starts_with("seedvr2-")
        || !instance_id[8..]
            .bytes()
            .all(|byte| byte.is_ascii_digit() || matches!(byte, b'a'..=b'f'))
        || active["python_relative"] != "python/bin/python3.12"
    {
        return Err("identité du runtime géré invalide ; réparer depuis Modèles".into());
    }
    for name in [
        "recipe_sha256",
        "license_set_sha256",
        "receipt_sha256",
        "python_sha256",
        "integrity_sha256",
    ] {
        if !valid_optional_sha256(Some(string_field(&active, name)?)) {
            return Err("empreinte du runtime géré invalide".into());
        }
    }
    let instances = root.join("instances");
    let instance = instances.join(instance_id);
    for directory in [&instances, &instance] {
        if fs::symlink_metadata(directory)
            .map_or(true, |m| !m.is_dir() || m.file_type().is_symlink())
        {
            return Err("instance SeedVR2 absente ou liée symboliquement".into());
        }
    }
    let receipt_path = instance.join("installation.json");
    let receipt = bounded_object(&receipt_path, 2 * 1024 * 1024)?;
    if sha256_file(&receipt_path, "reçu SeedVR2")? != string_field(&active, "receipt_sha256")? {
        return Err("reçu du runtime géré modifié".into());
    }
    for key in [
        "schema_version",
        "runtime_id",
        "instance_id",
        "state",
        "recipe_sha256",
        "license_set_sha256",
        "python_relative",
        "python_sha256",
        "integrity_sha256",
    ] {
        if receipt[key] != active[key] {
            return Err("reçu et pointeur du runtime différents".into());
        }
    }
    let python = instance.join("python/bin/python3.12");
    let canonical = python
        .canonicalize()
        .map_err(|_| "Python autonome absent".to_string())?;
    let canonical_instance = instance.canonicalize().map_err(|error| error.to_string())?;
    let metadata = fs::metadata(&canonical).map_err(|error| error.to_string())?;
    if !canonical.starts_with(canonical_instance)
        || !metadata.is_file()
        || metadata.len() > 128 * 1024 * 1024
        || sha256_file(&python, "Python autonome")? != string_field(&active, "python_sha256")?
    {
        return Err("Python autonome modifié ou hors du runtime géré".into());
    }
    verify_files(&instance, string_field(&active, "integrity_sha256")?)?;
    Ok(python)
}

fn resolve_candidate(
    root: Option<&Path>,
    configured: Option<&std::ffi::OsStr>,
    project: &Path,
    development: bool,
) -> Result<Interpreter, String> {
    if let Some(configured) = configured {
        let path = PathBuf::from(configured);
        if !path.is_absolute() || !path.is_file() {
            return Err("RASTER_UPSCALE_MFLUX_PYTHON doit désigner un interpréteur existant par chemin absolu".into());
        }
        return Ok(Interpreter {
            program: path.as_os_str().to_owned(),
            label: path.display().to_string(),
            source: "environment".into(),
        });
    }
    if let Some(root) = root {
        let active = root.join("active.json");
        if active.exists() || fs::symlink_metadata(&active).is_ok() {
            let python = checked_managed_python(root)?;
            return Ok(Interpreter {
                program: python.as_os_str().to_owned(),
                label: python.display().to_string(),
                source: "managed".into(),
            });
        }
    }
    if development {
        let python = project.join(".venvs/mflux-seedvr2/bin/python");
        if python.is_file() {
            return Ok(Interpreter {
                program: python.as_os_str().to_owned(),
                label: python.display().to_string(),
                source: "development".into(),
            });
        }
    }
    Err("runtime SeedVR2 absent ; ouvrir Modèles pour préparer et installer le runtime".into())
}

pub(super) fn resolve_interpreter() -> Result<Interpreter, String> {
    resolve_candidate(
        MANAGED_ROOT.get().map(PathBuf::as_path),
        env::var_os("RASTER_UPSCALE_MFLUX_PYTHON").as_deref(),
        &repo_root(),
        cfg!(debug_assertions),
    )
}

fn arguments(
    action: &str,
    accepted_license_set: Option<&str>,
    remove_downloads: bool,
    progress: bool,
) -> Result<Vec<String>, String> {
    if matches!(action, "plan" | "prepare" | "install") {
        compatible_host(
            env::consts::OS,
            env::consts::ARCH,
            support_os_version().as_deref(),
        )?;
    }
    let root = managed_root()?
        .to_str()
        .ok_or_else(|| "racine SeedVR2 non UTF-8".to_string())?;
    let mut values = vec![
        "runtime".into(),
        "seedvr2".into(),
        action.into(),
        "--root".into(),
        root.into(),
    ];
    if action == "install" {
        let hash =
            accepted_license_set.ok_or_else(|| "acceptation des licences requise".to_string())?;
        if !valid_optional_sha256(Some(hash)) {
            return Err("empreinte d’acceptation des licences invalide".into());
        }
        values.extend(["--accept-license-set".into(), hash.into()]);
    }
    if remove_downloads {
        values.push("--remove-downloads".into());
    }
    values.push("--json".into());
    if progress {
        values.extend(["--progress".into(), "jsonl".into()]);
    }
    Ok(values)
}

fn result(output: Output) -> Result<serde_json::Value, String> {
    let envelope: MachineEnvelope<serde_json::Value> = parse_machine_envelope(&output)?;
    if envelope.status != "succeeded" || !output.status.success() {
        return Err(envelope.error.map_or_else(
            || "opération runtime SeedVR2 échouée".into(),
            |error| format!("{} : {}", error.code, error.message),
        ));
    }
    envelope
        .result
        .ok_or_else(|| "résultat runtime absent".into())
}

fn inspect(action: &str, remove_downloads: bool) -> Result<serde_json::Value, String> {
    let (interpreter, _) = resolve_runtime()?;
    let values = arguments(action, None, remove_downloads, false)?;
    let refs: Vec<&str> = values.iter().map(String::as_str).collect();
    result(run_python(&interpreter, &refs)?)
}

fn native_managed_status(root: &Path) -> Result<Option<serde_json::Value>, String> {
    let active = root.join("active.json");
    if !active.exists() && fs::symlink_metadata(&active).is_err() {
        return Ok(None);
    }
    for name in ["cache", "instances"] {
        if fs::symlink_metadata(root.join(name))
            .is_ok_and(|metadata| metadata.file_type().is_symlink())
        {
            return Err("sous-dossier runtime remplacé par un lien symbolique".into());
        }
    }
    // The resolver already verifies the complete seal. Reuse that result for
    // both status and selection instead of hashing every file again in Python.
    let python = checked_managed_python(root)?;
    let instance_id = python
        .ancestors()
        .nth(3)
        .and_then(Path::file_name)
        .and_then(OsStr::to_str)
        .ok_or_else(|| "identité du runtime géré invalide".to_string())?;
    let journal = root.join("last-operation.json");
    let last_operation = if fs::symlink_metadata(&journal).is_ok() {
        bounded_object(&journal, 16 * 1024)?
    } else {
        serde_json::Value::Null
    };
    let python = python
        .to_str()
        .ok_or_else(|| "chemin Python géré non UTF-8".to_string())?;
    Ok(Some(serde_json::json!({
        "schema_version": 1, "state": "verified", "runtime_ready": true,
        "source": "managed", "python": python, "instance_id": instance_id,
        "last_operation": last_operation
    })))
}

#[tauri::command]
pub async fn seedvr2_runtime_plan() -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(|| inspect("plan", false))
        .await
        .map_err(|error| error.to_string())?
}

#[tauri::command]
pub async fn seedvr2_runtime_status() -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(|| -> Result<serde_json::Value, String> {
        let managed = match native_managed_status(managed_root()?)? {
            Some(status) => status,
            None => inspect("status", false)?,
        };
        let selected = if env::var_os("RASTER_UPSCALE_MFLUX_PYTHON").is_none()
            && managed["runtime_ready"] == true
        {
            serde_json::json!({"source": "managed", "python": managed["python"]})
        } else {
            match resolve_interpreter() {
                Ok(interpreter) => {
                    serde_json::json!({"source": interpreter.source, "python": interpreter.label})
                }
                Err(error) => serde_json::json!({"source": null, "error": error}),
            }
        };
        Ok(serde_json::json!({"schema_version": 1, "managed": managed, "selection": selected}))
    })
    .await
    .map_err(|error| error.to_string())?
}

#[tauri::command]
pub async fn remove_seedvr2_runtime(remove_downloads: bool) -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(move || inspect("remove", remove_downloads))
        .await
        .map_err(|error| error.to_string())?
}

async fn execute(
    action: &'static str,
    accepted_license_set: Option<String>,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: UpscaleTasks,
    controller: DesktopController,
) -> Result<serde_json::Value, String> {
    let guard = tasks.reserve_nonpausable(&operation_id)?;
    tauri::async_runtime::spawn_blocking(move || {
        let _guard = guard;
        let values = arguments(action, accepted_license_set.as_deref(), false, true)?;
        let (interpreter, _) = resolve_runtime()?;
        result(run_python_streaming(
            &controller,
            &interpreter,
            &format!("runtime.seedvr2.{action}"),
            &values,
            &[],
            &operation_id,
            on_event,
            &tasks,
        )?)
    })
    .await
    .map_err(|error| format!("opération runtime interrompue : {error}"))?
}

#[tauri::command]
pub async fn prepare_seedvr2_runtime(
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: State<'_, UpscaleTasks>,
    controller: State<'_, DesktopController>,
) -> Result<serde_json::Value, String> {
    execute(
        "prepare",
        None,
        operation_id,
        on_event,
        tasks.inner().clone(),
        controller.inner().clone(),
    )
    .await
}

#[tauri::command]
pub async fn install_seedvr2_runtime(
    accepted_license_set: String,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: State<'_, UpscaleTasks>,
    controller: State<'_, DesktopController>,
) -> Result<serde_json::Value, String> {
    execute(
        "install",
        Some(accepted_license_set),
        operation_id,
        on_event,
        tasks.inner().clone(),
        controller.inner().clone(),
    )
    .await
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Fixture(PathBuf);
    impl Fixture {
        fn new() -> Self {
            static SEQUENCE: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
            let sequence = SEQUENCE.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            let unique = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos();
            let path = env::temp_dir().join(format!(
                "raster-seedvr2-{}-{unique}-{sequence}",
                std::process::id()
            ));
            fs::create_dir_all(&path).unwrap();
            Self(path)
        }
        fn file(&self, name: &str) -> PathBuf {
            let path = self.0.join(name);
            fs::create_dir_all(path.parent().unwrap()).unwrap();
            fs::write(&path, "fixture interpreter, never executed").unwrap();
            path
        }
        fn managed(&self) -> PathBuf {
            let id = "seedvr2-0123456789abcdef0123456789abcdef";
            let python = self.file(&format!("managed/instances/{id}/python/bin/python3.12"));
            let root = self.0.join("managed");
            let integrity_path = root.join("instances").join(id).join("integrity.json");
            fs::write(&integrity_path, serde_json::to_vec(&serde_json::json!({"python/bin/python3.12": sha256_file(&python, "fixture").unwrap()})).unwrap()).unwrap();
            let mut receipt = serde_json::json!({
                "schema_version": 1, "runtime_id": RUNTIME_ID, "instance_id": id,
                "state": "verified", "recipe_sha256": "a".repeat(64),
                "license_set_sha256": "b".repeat(64), "python_relative": "python/bin/python3.12",
                "python_sha256": sha256_file(&python, "fixture").unwrap(),
                "integrity_sha256": sha256_file(&integrity_path, "fixture").unwrap()
            });
            let path = root.join("instances").join(id).join("installation.json");
            fs::write(&path, serde_json::to_vec(&receipt).unwrap()).unwrap();
            receipt["receipt_sha256"] = sha256_file(&path, "fixture").unwrap().into();
            fs::write(
                root.join("active.json"),
                serde_json::to_vec(&receipt).unwrap(),
            )
            .unwrap();
            root
        }
    }
    impl Drop for Fixture {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn explicit_absolute_environment_has_priority() {
        let f = Fixture::new();
        let external = f.file("external/python");
        let managed = f.managed();
        let selected =
            resolve_candidate(Some(&managed), Some(external.as_os_str()), &f.0, false).unwrap();
        assert_eq!(selected.source, "environment");
        assert_eq!(selected.program, external.as_os_str());
    }

    #[test]
    fn invalid_explicit_environment_does_not_fall_back() {
        let f = Fixture::new();
        let managed = f.managed();
        for path in [
            Path::new("relative/python"),
            Path::new("/nonexistent/raster-seedvr2-python"),
        ] {
            assert!(
                resolve_candidate(Some(&managed), Some(path.as_os_str()), &f.0, true)
                    .unwrap_err()
                    .contains("chemin absolu")
            );
        }
    }

    #[test]
    fn managed_runtime_resolves_in_release_without_the_repository() {
        let f = Fixture::new();
        let managed = f.managed();
        let selected = resolve_candidate(
            Some(&managed),
            None,
            Path::new("/missing-development-repository"),
            false,
        )
        .unwrap();
        assert_eq!(selected.source, "managed");
        assert!(Path::new(&selected.program).starts_with(managed));
    }

    #[test]
    fn project_interpreter_is_development_only() {
        let f = Fixture::new();
        f.file(".venvs/mflux-seedvr2/bin/python");
        assert_eq!(
            resolve_candidate(None, None, &f.0, true).unwrap().source,
            "development"
        );
        assert!(
            resolve_candidate(None, None, &f.0, false)
                .unwrap_err()
                .contains("ouvrir Modèles")
        );
    }

    #[test]
    fn corrupt_managed_receipt_or_interpreter_never_selects_development() {
        for corrupt_receipt in [true, false] {
            let f = Fixture::new();
            let managed = f.managed();
            f.file(".venvs/mflux-seedvr2/bin/python");
            let path = if corrupt_receipt {
                managed.join("instances/seedvr2-0123456789abcdef0123456789abcdef/installation.json")
            } else {
                managed.join(
                    "instances/seedvr2-0123456789abcdef0123456789abcdef/python/bin/python3.12",
                )
            };
            fs::write(path, "modified").unwrap();
            assert!(resolve_candidate(Some(&managed), None, &f.0, true).is_err());
        }
    }

    #[test]
    fn active_pointer_cannot_escape_the_managed_root() {
        let f = Fixture::new();
        let managed = f.managed();
        let pointer = managed.join("active.json");
        let mut active = bounded_object(&pointer, 16 * 1024).unwrap();
        active["instance_id"] = "../../external".into();
        fs::write(&pointer, serde_json::to_vec(&active).unwrap()).unwrap();
        assert!(resolve_candidate(Some(&managed), None, &f.0, false).is_err());
    }

    #[cfg(unix)]
    #[test]
    fn managed_interpreter_symlink_cannot_escape_its_instance() {
        let f = Fixture::new();
        let managed = f.managed();
        let external = f.file("external/python");
        let python = managed
            .join("instances/seedvr2-0123456789abcdef0123456789abcdef/python/bin/python3.12");
        fs::remove_file(&python).unwrap();
        std::os::unix::fs::symlink(external, python).unwrap();
        assert!(resolve_candidate(Some(&managed), None, &f.0, false).is_err());
    }

    #[test]
    fn runtime_operations_can_cancel_but_cannot_pause() {
        let tasks = UpscaleTasks::default();
        let _guard = tasks.reserve_nonpausable("runtime-operation").unwrap();
        assert!(tasks.request_pause("runtime-operation").is_err());
        assert!(matches!(
            tasks.request_cancel("runtime-operation"),
            Ok(CancelRequest::PendingSpawn)
        ));
    }

    #[test]
    fn native_status_preserves_the_journal_and_refuses_modified_files() {
        let f = Fixture::new();
        assert!(
            native_managed_status(&f.0.join("missing"))
                .unwrap()
                .is_none()
        );
        let managed = f.managed();
        fs::write(
            managed.join("last-operation.json"),
            br#"{"state":"interrupted","instance_id":"previous-attempt"}"#,
        )
        .unwrap();
        let status = native_managed_status(&managed).unwrap().unwrap();
        assert_eq!(status["runtime_ready"], true);
        assert_eq!(status["source"], "managed");
        assert_eq!(
            status["instance_id"],
            "seedvr2-0123456789abcdef0123456789abcdef"
        );
        assert_eq!(status["last_operation"]["state"], "interrupted");
        assert!(
            status["python"]
                .as_str()
                .unwrap()
                .starts_with(managed.to_str().unwrap())
        );
        fs::write(
            managed.join("instances/seedvr2-0123456789abcdef0123456789abcdef/python/extra.py"),
            "unexpected",
        )
        .unwrap();
        assert!(native_managed_status(&managed).is_err());
    }

    #[cfg(unix)]
    #[test]
    fn native_status_refuses_a_replaced_cache_directory() {
        let f = Fixture::new();
        let managed = f.managed();
        let foreign = f.0.join("foreign-cache");
        fs::create_dir(&foreign).unwrap();
        std::os::unix::fs::symlink(&foreign, managed.join("cache")).unwrap();
        assert!(
            native_managed_status(&managed)
                .unwrap_err()
                .contains("symbolique")
        );
        assert!(foreign.is_dir());
    }

    #[test]
    fn managed_installation_refuses_incompatible_hosts_before_launch() {
        assert!(compatible_host("macos", "aarch64", Some("14.0.0")).is_ok());
        for (system, arch, version) in [
            ("macos", "x86_64", Some("27.0")),
            ("linux", "aarch64", Some("14.0")),
            ("macos", "aarch64", Some("13.6")),
            ("macos", "aarch64", None),
        ] {
            assert!(
                compatible_host(system, arch, version)
                    .unwrap_err()
                    .contains("arm64 natif")
            );
        }
    }
}
