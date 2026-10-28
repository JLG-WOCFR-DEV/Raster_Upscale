//! Entrée image, aperçus comparatifs et crops master du pont natif.

use super::bounded_text;
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::collections::HashSet;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
#[cfg(target_os = "macos")]
use std::process::Command;
use tauri::Manager;
use tauri_plugin_dialog::DialogExt;

const SUPPORTED_IMAGE_EXTENSIONS: &[&str] = &["bmp", "jpeg", "jpg", "png", "tif", "tiff", "webp"];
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
const PNG_SIGNATURE: &[u8; 8] = b"\x89PNG\r\n\x1a\n";

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PreparedImage {
    pub(super) path: String,
    pub(super) file_name: String,
    pub(super) extension: String,
    pub(super) size_bytes: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) width: Option<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) height: Option<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) bit_depth: Option<u8>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) mode: Option<String>,
    pub(super) native16_admissible: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) native16_unavailable_reason: Option<String>,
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

pub(super) fn image_extension(path: &Path) -> Result<String, String> {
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

pub(super) fn canonical_image(path: &str) -> Result<(PathBuf, String, fs::Metadata), String> {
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

/// Source admise au traitement : même refus pour l’aperçu, la file, le
/// préflight et le lancement (R16-09b).
pub(super) fn admitted_source_image(path: &str) -> Result<(PathBuf, String, fs::Metadata), String> {
    let source = canonical_image(path)?;
    crate::image_header::refuse_unsupported_variant(&source.0)?;
    Ok(source)
}

#[tauri::command]
pub fn prepare_image(path: String, app: tauri::AppHandle) -> Result<PreparedImage, String> {
    let (canonical, extension, metadata) = admitted_source_image(&path)?;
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

pub(super) fn describe_prepared_image(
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

#[cfg(not(target_os = "macos"))]
fn sips_image_properties(_: &Path) -> Result<SipsProperties, String> {
    Err("les crops master 1:1 sont disponibles sur macOS".into())
}

#[cfg(target_os = "macos")]
pub(super) fn sips_image_dimensions(path: &Path) -> Result<(u32, u32), String> {
    let properties = sips_image_properties(path)?;
    Ok((properties.width, properties.height))
}

#[cfg(not(target_os = "macos"))]
pub(super) fn sips_image_dimensions(_: &Path) -> Result<(u32, u32), String> {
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
    use super::super::{
        bounded_text,
        tests::{TINY_PNG, write_named_bytes},
        validated_output_format,
    };
    use super::*;
    use std::env;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn admits_sources_except_big_endian_bigtiff_before_any_preview() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = env::temp_dir().join(format!("raster-admitted-source-{nonce}"));
        fs::create_dir_all(&root).unwrap();
        let png = write_named_bytes(&root, "kept.png", TINY_PNG);
        let refused = write_named_bytes(&root, "refused.tif", b"MM\x00\x2b\x00\x08\x00\x00");
        let before = fs::read(&refused).unwrap();

        assert_eq!(admitted_source_image(png.to_str().unwrap()).unwrap().0, png);
        let error = admitted_source_image(refused.to_str().unwrap()).unwrap_err();
        assert!(error.starts_with("input.unsupported-tiff-variant : BigTIFF big-endian"));
        assert!(error.contains("refused.tif"));
        assert_eq!(fs::read(&refused).unwrap(), before);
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
}
