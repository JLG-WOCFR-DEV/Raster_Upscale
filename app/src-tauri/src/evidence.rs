use std::path::{Component, Path};
use tauri_plugin_fs::FsExt;

fn allow_raster_evidence(scope: &tauri::fs::Scope, path: &Path) -> Result<(), String> {
    if !path.is_absolute()
        || path.as_os_str().len() > 4096
        || path.file_name().and_then(|name| name.to_str()) != Some(".raster-upscale-evidence")
        || path
            .components()
            .any(|part| matches!(part, Component::ParentDir | Component::CurDir))
    {
        return Err("dossier de preuves Raster invalide".into());
    }
    let parent = path.parent().ok_or("dossier parent absent")?;
    let parent = parent.canonicalize().map_err(|error| error.to_string())?;
    let metadata = path.symlink_metadata().map_err(|error| error.to_string())?;
    if metadata.file_type().is_symlink() || !metadata.is_dir() {
        return Err("le dossier de preuves doit être un répertoire sans lien symbolique".into());
    }
    let canonical = path.canonicalize().map_err(|error| error.to_string())?;
    if canonical.parent() != Some(parent.as_path()) {
        return Err("le dossier de preuves sort de son parent autorisé".into());
    }
    // A user may select the evidence directory itself instead of its parent.
    if scope.is_allowed(&canonical) {
        return Ok(());
    }
    if !scope.is_allowed(&parent) {
        return Err("choisis d’abord le dossier parent dans le dialogue macOS".into());
    }
    // Keep Tauri's dotfile exclusion globally. Only this well-known child of an
    // already user-granted parent is readable; no filesystem write capability.
    scope
        .allow_directory(canonical, true)
        .map_err(|error| error.to_string())
}

#[tauri::command]
pub fn allow_evidence_directory(app: tauri::AppHandle, path: String) -> Result<(), String> {
    allow_raster_evidence(&app.fs_scope(), Path::new(&path))
}

#[cfg(test)]
mod tests {
    use super::allow_raster_evidence;
    use std::fs;
    use std::time::{SystemTime, UNIX_EPOCH};
    use tauri::utils::config::FsScope;

    #[test]
    fn user_selected_parent_exposes_only_its_raster_evidence() {
        let root = std::env::temp_dir().join(format!(
            "raster-evidence-scope-{}-{}",
            std::process::id(),
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        let evidence = root.join("output/.raster-upscale-evidence");
        fs::create_dir_all(evidence.join("delivery-test")).unwrap();
        let root = root.canonicalize().unwrap();
        let evidence = evidence.canonicalize().unwrap();
        let record = evidence.join("delivery-test/delivery-set.json");
        fs::write(&record, "{}").unwrap();
        let app = tauri::test::mock_app();
        let scope = tauri::fs::Scope::new(&app, &FsScope::AllowedPaths(vec![])).unwrap();
        scope.allow_directory(&root, true).unwrap();
        assert!(scope.is_allowed(root.join("output")));
        assert!(!scope.is_allowed(&record));
        allow_raster_evidence(&scope, &evidence).unwrap();
        assert!(
            scope.is_allowed(&record),
            "selected destination must expose Raster journals"
        );
        assert!(!scope.is_allowed(root.join(".ssh/id_rsa")));
        assert!(!scope.is_allowed(evidence.join(".private/secret")));
        assert!(allow_raster_evidence(&scope, &root.join(".ssh")).is_err());
        assert!(
            allow_raster_evidence(&scope, &root.join("output/../.raster-upscale-evidence"))
                .is_err()
        );
        let ungranted = tauri::fs::Scope::new(&app, &FsScope::AllowedPaths(vec![])).unwrap();
        assert!(allow_raster_evidence(&ungranted, &evidence).is_err());
        assert!(ungranted.allowed_patterns().is_empty());
        let direct = tauri::fs::Scope::new(&app, &FsScope::AllowedPaths(vec![])).unwrap();
        direct.allow_directory(&evidence, true).unwrap();
        assert!(!direct.is_allowed(&root));
        allow_raster_evidence(&direct, &evidence).unwrap();
        assert!(direct.is_allowed(&record));
        #[cfg(unix)]
        {
            let link = root.join("linked/.raster-upscale-evidence");
            fs::create_dir_all(link.parent().unwrap()).unwrap();
            std::os::unix::fs::symlink(&evidence, &link).unwrap();
            assert!(allow_raster_evidence(&scope, &link).is_err());
        }
        fs::remove_dir_all(&root).unwrap();
    }
}
