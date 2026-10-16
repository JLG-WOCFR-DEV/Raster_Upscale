use super::*;
use crate::output_geometry::OutputGeometry;
use serde_json::{Value, json};

const REQUEST_BYTES: usize = 128 * 1024;

#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct DeliveryTarget {
    id: String,
    format: String,
    geometry: OutputGeometry,
    name_template: String,
    quality: Option<u8>,
    #[serde(default = "eight_bit")]
    bit_depth: u8,
}

fn eight_bit() -> u8 {
    8
}

#[derive(Clone, Debug, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct DeliveryRequest {
    batch_directory: String,
    run_id: String,
    output_directory: String,
    targets: Vec<DeliveryTarget>,
}

/// Private IPC document. It never lives among user outputs and is removed after collection.
struct RequestFile {
    directory: PathBuf,
    path: PathBuf,
}

impl Drop for RequestFile {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.path);
        let _ = fs::remove_dir(&self.directory);
    }
}

impl RequestFile {
    fn create(document: &Value) -> Result<Self, String> {
        let bytes = serde_json::to_vec(document).map_err(|error| error.to_string())?;
        if bytes.len() > REQUEST_BYTES {
            return Err("la demande d’export dépasse 128 Kio".into());
        }
        let nonce = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_err(|error| error.to_string())?
            .as_nanos();
        for attempt in 0..100 {
            let directory = env::temp_dir().join(format!(
                "raster-delivery-{}-{nonce}-{attempt}",
                std::process::id()
            ));
            let mut builder = fs::DirBuilder::new();
            #[cfg(unix)]
            {
                use std::os::unix::fs::DirBuilderExt;
                builder.mode(0o700);
            }
            match builder.create(&directory) {
                Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => continue,
                Err(error) => return Err(format!("transport d’export indisponible : {error}")),
                Ok(()) => {}
            }
            let file = Self {
                path: directory.join("request.json"),
                directory,
            };
            let mut options = OpenOptions::new();
            options.write(true).create_new(true);
            #[cfg(unix)]
            {
                use std::os::unix::fs::OpenOptionsExt;
                options.mode(0o600);
            }
            let mut writer = options
                .open(&file.path)
                .map_err(|error| error.to_string())?;
            writer
                .write_all(&bytes)
                .and_then(|_| writer.sync_all())
                .map_err(|error| error.to_string())?;
            return Ok(file);
        }
        Err("aucun transport privé d’export disponible".into())
    }
}

fn build_request(request: &DeliveryRequest) -> Result<Value, String> {
    if !(1..=8).contains(&request.targets.len()) {
        return Err("ajoute entre un et huit livrables".into());
    }
    if Path::new(&request.output_directory).is_symlink() {
        return Err("la destination ne peut pas être un lien symbolique".into());
    }
    let root = canonical_output_root(&request.output_directory)?;
    let (batch_root, batch, job) = canonical_batch_directory(&request.batch_directory)?;
    if !matches!(job.state.as_str(), "succeeded" | "partial") {
        return Err("le traitement source doit être terminé".into());
    }
    let item = batch
        .items
        .iter()
        .find(|item| item.run_id.as_deref() == Some(&request.run_id))
        .ok_or("run source absent de la preuve choisie")?;
    if item.status != "succeeded" {
        return Err("le run source n’a pas de master réussi".into());
    }
    let relative = Path::new(
        item.run_directory
            .as_deref()
            .ok_or("dossier du run absent")?,
    );
    if relative.is_absolute()
        || relative
            .components()
            .any(|part| !matches!(part, std::path::Component::Normal(_)))
    {
        return Err("le run source sort du dossier de preuve".into());
    }
    let mut source = batch_root.clone();
    for part in relative.components() {
        source.push(part);
        if source.is_symlink() {
            return Err("le run source traverse un lien symbolique".into());
        }
    }
    source = source.join("run.json");
    if source.is_symlink() {
        return Err("la preuve source ne peut pas être un lien symbolique".into());
    }
    let source = source.canonicalize().map_err(|error| error.to_string())?;
    require_path_below(&source, &batch_root, "le run source")?;
    let mut identities = HashSet::new();
    for target in &request.targets {
        target.geometry.validate()?;
        validated_output_format(&target.format)?;
        if target.id.is_empty()
            || target.id.len() > 64
            || !target
                .id
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || matches!(c, b'-' | b'_'))
            || !identities.insert(target.id.to_ascii_lowercase())
            || target.name_template.is_empty()
            || target.name_template.chars().count() > 200
            || target
                .quality
                .is_some_and(|quality| !(1..=100).contains(&quality))
            || !matches!(target.bit_depth, 8 | 16)
            || (target.bit_depth == 16 && !matches!(target.format.as_str(), "png" | "tiff"))
        {
            return Err(
                "un livrable contient un identifiant, un nom, une qualité ou une profondeur invalide".into(),
            );
        }
    }
    let native16 = request.targets.iter().any(|target| target.bit_depth == 16);
    if native16 && request.targets.iter().any(|target| target.bit_depth != 16) {
        return Err("tous les livrables 16 bits doivent partager la profondeur du master".into());
    }
    Ok(json!({
        "schema_version": if native16 { 2 } else { 1 },
        "source_run": source,
        "output_directory": root,
        "conflict_policy": "rename",
        "targets": request.targets
    }))
}

fn checked_result(output: &Output, command: &str) -> Result<Value, String> {
    let envelope: Value =
        serde_json::from_slice(&output.stdout).map_err(|_| "réponse d’export locale illisible")?;
    if envelope["schema_version"] != 1 || envelope["command"] != command {
        return Err("protocole de livraison incompatible".into());
    }
    if envelope["result"].is_object() {
        let result = &envelope["result"];
        let (status, code) = if result["dry_run"] == true {
            ("succeeded", 0)
        } else {
            let status = match result["record"]["status"].as_str() {
                Some("succeeded") => "succeeded",
                Some("partial") => "partial",
                Some("failed" | "cancelled") => "failed",
                _ => return Err("statut de livraison absent ou non terminal".into()),
            };
            let cancelled = result["record"]["items"]
                .as_array()
                .is_some_and(|items| items.iter().any(|item| item["status"] == "cancelled"));
            (
                status,
                if status == "succeeded" {
                    0
                } else if cancelled {
                    130
                } else {
                    1
                },
            )
        };
        if envelope["status"] != status || output.status.code() != Some(code) {
            return Err("le statut de livraison contredit la réponse du moteur".into());
        }
        return Ok(result.clone());
    }
    let detail = envelope["error"]["message"]
        .as_str()
        .unwrap_or("le moteur n’a pas fourni de preuve de livraison");
    Err(detail.chars().take(MAX_ERROR_CHARS).collect())
}

fn validate_plan(plan: &Value, document: &Value) -> Result<(), String> {
    let intent = &plan["intent"];
    let requested = &intent["request"];
    if !matches!(plan["schema_version"].as_u64(), Some(1 | 2))
        || plan["document_type"] != "delivery-set-plan"
        || !plan["plan_hash"].as_str().is_some_and(is_sha256)
        || intent["inference"] != "none"
        || requested["conflict_policy"] != "rename"
        || requested["source_run"] != document["source_run"]
        || requested["output_directory"] != document["output_directory"]
        || requested["schema_version"] != document["schema_version"]
    {
        return Err("le plan de livraison contredit la demande".into());
    }
    let targets = intent["targets"]
        .as_array()
        .ok_or("livrables absents du plan")?;
    let asked = document["targets"]
        .as_array()
        .ok_or("livrables absents de la demande")?;
    let confirmed = requested["targets"]
        .as_array()
        .ok_or("demande absente du plan")?;
    if targets.len() != asked.len() || confirmed.len() != asked.len() {
        return Err("le nombre de livrables diffère de la demande".into());
    }
    let root = Path::new(
        document["output_directory"]
            .as_str()
            .ok_or("destination absente")?,
    );
    for ((target, asked), confirmed) in targets.iter().zip(asked).zip(confirmed) {
        if target["id"] != asked["id"]
            || confirmed["id"] != asked["id"]
            || confirmed["format"] != asked["format"]
            || confirmed["quality"] != asked["quality"]
            || confirmed["name_template"] != asked["name_template"]
            || confirmed["bit_depth"] != asked["bit_depth"]
            || target["delivery_spec"]["format"] != asked["format"]
            || OutputGeometry::from_core(confirmed["geometry"].clone())?
                != OutputGeometry::from_core(asked["geometry"].clone())?
            || Path::new(
                target["destination"]
                    .as_str()
                    .ok_or("chemin de livraison absent")?,
            )
            .parent()
                != Some(root)
        {
            return Err("un livrable du plan contredit ses réglages".into());
        }
    }
    Ok(())
}

fn preview_blocking(
    request: &DeliveryRequest,
    cancellation: Option<(&UpscaleTasks, &str)>,
) -> Result<Value, String> {
    let document = build_request(request)?;
    let transport = RequestFile::create(&document)?;
    let (interpreter, _) = resolve_runtime()?;
    let mut command = Command::new(&interpreter.program);
    command
        .args(["-m", "raster_upscale", "export", "deliveries", "--request"])
        .arg(&transport.path)
        .args(["--dry-run", "--json"])
        .current_dir(interpreter_working_directory(&interpreter))
        .env("PYTHONUTF8", "1");
    let output = run_command_with_timeout_and_cancel(
        &mut command,
        Duration::from_secs(60),
        "des livrables",
        cancellation,
    )?;
    let payload = checked_result(&output, "export.deliveries")?;
    if !output.status.success() || payload["dry_run"] != true {
        return Err("le plan d’export n’a pas été vérifié".into());
    }
    validate_plan(&payload["plan"], &document)?;
    Ok(payload["plan"].clone())
}

fn inspect_blocking(directory: &Path) -> Result<Value, String> {
    if directory.is_symlink() {
        return Err("la preuve d’export ne peut pas être un lien symbolique".into());
    }
    let directory = directory
        .canonicalize()
        .map_err(|error| error.to_string())?;
    let (interpreter, _) = resolve_runtime()?;
    let output = run_python(
        &interpreter,
        &[
            "export",
            "inspect-deliveries",
            &directory.to_string_lossy(),
            "--json",
        ],
    )?;
    let result = checked_result(&output, "export.inspect-deliveries")?;
    let recorded = Path::new(
        result["record_path"]
            .as_str()
            .ok_or("journal d’export absent")?,
    );
    if recorded != directory.join("delivery-set.json")
        || !matches!(result["record"]["schema_version"].as_u64(), Some(1 | 2))
        || result["record"]["document_type"] != "delivery-set"
    {
        return Err("le journal d’export contredit son dossier".into());
    }
    Ok(result)
}

fn execute_blocking(
    request: &DeliveryRequest,
    expected_hash: &str,
    operation_id: &str,
    events: Channel<UpscaleProgressEvent>,
    tasks: &UpscaleTasks,
    controller: &DesktopController,
) -> Result<Value, String> {
    if !is_sha256(expected_hash) {
        return Err("vérifie les livrables avant de confirmer l’export".into());
    }
    let document = build_request(request)?;
    let transport = RequestFile::create(&document)?;
    let (interpreter, _) = resolve_runtime()?;
    let arguments = vec![
        "export".into(),
        "deliveries".into(),
        "--request".into(),
        transport.path.display().to_string(),
        "--expected-plan-hash".into(),
        expected_hash.into(),
        "--json".into(),
        "--progress".into(),
        "jsonl".into(),
    ];
    let output = run_python_streaming(
        controller,
        &interpreter,
        "export.deliveries",
        &arguments,
        &[],
        operation_id,
        events,
        tasks,
    )?;
    let result = checked_result(&output, "export.deliveries")?;
    let record = &result["record"];
    validate_plan(&record["plan"], &document)?;
    if record["plan"]["plan_hash"] != expected_hash {
        return Err("l’export ne correspond pas au plan confirmé".into());
    }
    let record_path = Path::new(
        result["record_path"]
            .as_str()
            .ok_or("journal de livraison absent")?,
    );
    let root = Path::new(
        document["output_directory"]
            .as_str()
            .ok_or("destination absente")?,
    )
    .join(".raster-upscale-evidence");
    let directory = record_path.parent().ok_or("dossier du journal absent")?;
    if directory.parent() != Some(root.as_path())
        || record_path.file_name() != Some(OsStr::new("delivery-set.json"))
    {
        return Err("le journal de livraison sort de sa destination".into());
    }
    // Preserve the bounded journal pointer even if the final read fails. The UI must
    // explicitly distinguish this receipt from verified deliveries and offer reinspection.
    match inspect_blocking(directory) {
        Ok(inspected) if inspected == result => Ok(result),
        checked => {
            let detail = checked
                .err()
                .unwrap_or_else(|| "le journal relu contredit la réponse de livraison".into());
            let mut receipt = result;
            receipt["inspection_error"] = Value::String(detail);
            Ok(receipt)
        }
    }
}

#[tauri::command]
pub async fn preview_delivery_set(
    request: DeliveryRequest,
    operation_id: String,
    tasks: State<'_, UpscaleTasks>,
) -> Result<Value, String> {
    let tasks = tasks.inner().clone();
    let guard = tasks.reserve(&operation_id)?;
    tauri::async_runtime::spawn_blocking(move || {
        let _guard = guard;
        preview_blocking(&request, Some((&tasks, &operation_id)))
    })
    .await
    .map_err(|error| format!("vérification des livrables interrompue : {error}"))?
}

#[tauri::command]
pub async fn run_delivery_set(
    request: DeliveryRequest,
    expected_plan_hash: String,
    operation_id: String,
    on_event: Channel<UpscaleProgressEvent>,
    tasks: State<'_, UpscaleTasks>,
    controller: State<'_, DesktopController>,
) -> Result<Value, String> {
    let tasks = tasks.inner().clone();
    let controller = controller.inner().clone();
    let guard = tasks.reserve(&operation_id)?;
    tauri::async_runtime::spawn_blocking(move || {
        let _guard = guard;
        execute_blocking(
            &request,
            &expected_plan_hash,
            &operation_id,
            on_event,
            &tasks,
            &controller,
        )
    })
    .await
    .map_err(|error| format!("export des livrables interrompu : {error}"))?
}

#[tauri::command]
pub async fn inspect_delivery_set(path: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || inspect_blocking(Path::new(&path)))
        .await
        .map_err(|error| format!("inspection des livrables interrompue : {error}"))?
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn private_delivery_transport_is_exclusive_bounded_and_removed() {
        let file = RequestFile::create(&json!({"targets": []})).unwrap();
        let path = file.path.clone();
        let directory = file.directory.clone();
        assert_eq!(fs::read_to_string(&path).unwrap(), "{\"targets\":[]}");
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            assert_eq!(
                fs::metadata(&directory).unwrap().permissions().mode() & 0o777,
                0o700
            );
            assert_eq!(
                fs::metadata(&path).unwrap().permissions().mode() & 0o777,
                0o600
            );
        }
        drop(file);
        assert!(!path.exists() && !directory.exists());
        assert!(RequestFile::create(&json!({"value": "x".repeat(REQUEST_BYTES)})).is_err());
    }

    #[test]
    #[cfg(unix)]
    fn delivery_envelopes_must_agree_with_terminal_status_and_exit_code() {
        use std::os::unix::process::ExitStatusExt;
        for (status, record_status, code, valid) in [
            ("succeeded", "succeeded", 0, true),
            ("partial", "partial", 1, true),
            ("failed", "failed", 1, true),
            ("succeeded", "failed", 0, false),
            ("succeeded", "succeeded", 1, false),
            ("succeeded", "running", 0, false),
        ] {
            let output = Output {
                status: std::process::ExitStatus::from_raw(code << 8),
                stderr: vec![],
                stdout: serde_json::to_vec(
                    &json!({"schema_version": 1, "command": "export.deliveries", "status": status,
                    "result": {"record": {"status": record_status, "items": []}}}),
                )
                .unwrap(),
            };
            assert_eq!(checked_result(&output, "export.deliveries").is_ok(), valid);
            assert!(checked_result(&output, "other.command").is_err());
        }
    }

    #[test]
    fn real_delivery_bridge_reuses_the_nested_master_and_rejects_stale_approval() {
        let _runtime_guard = crate::local_runtime_test_guard();
        if !repo_root().join(".venv/bin/python").is_file() {
            return;
        }
        let scratch = RequestFile::create(&json!({})).unwrap();
        let output = scratch.directory.join("output");
        fs::create_dir(&output).unwrap();
        let tasks = UpscaleTasks::default();
        let controller = DesktopController::default();
        let result = run_upscale_blocking(UpscaleRequest {
            name_template: None,
            input_path: repo_root().join("app/public/fixtures/evidence-root/benchmarks/macos-fixture/runs/macos-text-01/artifacts/output-preview.png").display().to_string(),
            output_root: output.display().to_string(), scale: Some(2), geometry: None, expected_plan_hash: None,
            output_format: "png".into(), engine_id: LANCZOS_ENGINE_ID.into(), domain: "illustration-screen".into(), treatment_profile: "lanczos-faithful".into(),
        }, "delivery-source".into(), Channel::new(|_| Ok(())), tasks.clone(), controller.clone(), tasks.reserve("delivery-source").unwrap()).unwrap();
        let request = DeliveryRequest { batch_directory: result.run_directory.clone(), run_id: result.run_id.clone(), output_directory: output.display().to_string(),
            targets: ["png", "jpeg", "webp", "tiff"].into_iter().map(|format| serde_json::from_value(json!({
                "id": format, "format": format, "geometry": {"mode": "restore-1x"},
                "name_template": format!("{{name}}-{format}"), "quality": if matches!(format, "jpeg" | "webp") { Some(90) } else { None },
            })).unwrap()).collect() };
        let document = build_request(&request).unwrap();
        let run = Path::new(document["source_run"].as_str().unwrap());
        assert!(run.starts_with(&result.run_directory));
        assert_eq!(run.file_name().unwrap(), "run.json");
        let before = sha256_file(run, "source run").unwrap();
        let plan = preview_blocking(&request, None).unwrap();
        assert_eq!(plan["intent"]["targets"].as_array().unwrap().len(), 4);
        let master = Path::new(plan["intent"]["master"]["path"].as_str().unwrap());
        let master_before = sha256_file(master, "master").unwrap();
        let mut changed = plan.clone();
        changed["intent"]["targets"][0]["destination"] = json!("/tmp/escaped.png");
        assert!(validate_plan(&changed, &document).is_err());
        changed = plan.clone();
        changed["intent"]["request"]["targets"][0]["geometry"] =
            json!({"mode": "scale", "scale": 4});
        assert!(validate_plan(&changed, &document).is_err());
        let _guard = tasks.reserve("delivery-execute").unwrap();
        let receipt = execute_blocking(
            &request,
            plan["plan_hash"].as_str().unwrap(),
            "delivery-execute",
            Channel::new(|_| Ok(())),
            &tasks,
            &controller,
        )
        .unwrap();
        assert!(receipt["inspection_error"].is_null(), "{receipt}");
        assert_eq!(receipt["record"]["status"], "succeeded");
        let directory = Path::new(receipt["record_path"].as_str().unwrap())
            .parent()
            .unwrap();
        assert_eq!(inspect_blocking(directory).unwrap(), receipt);
        assert_eq!(sha256_file(run, "source run").unwrap(), before);
        assert_eq!(sha256_file(master, "master").unwrap(), master_before);
        for item in receipt["record"]["items"].as_array().unwrap() {
            assert_eq!(item["status"], "succeeded");
            assert_eq!(item["delivery"]["width"], 320);
            assert_eq!(item["delivery"]["height"], 240);
        }
        drop(_guard);
        let _guard = tasks.reserve("delivery-stale").unwrap();
        assert!(
            execute_blocking(
                &request,
                plan["plan_hash"].as_str().unwrap(),
                "delivery-stale",
                Channel::new(|_| Ok(())),
                &tasks,
                &controller
            )
            .is_err()
        );
        let mut invalid = request.clone();
        invalid.run_id = "missing-run".into();
        assert!(build_request(&invalid).is_err());
        // Only the test-created output directory is removed; the canonical fixture is read-only.
        fs::remove_dir_all(&output).unwrap();
    }
}
