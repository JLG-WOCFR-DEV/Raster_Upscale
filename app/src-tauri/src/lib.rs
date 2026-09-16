mod controller;
mod evidence;
mod image_header;
mod output_geometry;
mod upscale;

use tauri::Manager;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let builder = tauri::Builder::default()
        .manage(upscale::UpscaleTasks::default())
        .setup(|app| {
            let executable = std::env::current_exe()?;
            if let Some(bundled_sidecar) = upscale::bundled_runtime_for_executable(&executable)
                .map_err(std::io::Error::other)?
            {
                upscale::configure_bundled_runtime(bundled_sidecar)
                    .map_err(std::io::Error::other)?;
            }
            let state_root = app
                .path()
                .app_local_data_dir()?
                .join("desktop-controller-v1");
            app.manage(controller::DesktopController::new(state_root));
            Ok(())
        })
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())
        .invoke_handler(tauri::generate_handler![
            evidence::allow_evidence_directory,
            upscale::prepare_image,
            upscale::inventory_batch_folder,
            upscale::assign_batch_item_ids,
            upscale::probe_upscale_runtime,
            upscale::repair_upscale_runtime,
            upscale::run_upscale,
            upscale::preview_upscale,
            upscale::deliveries::preview_delivery_set,
            upscale::deliveries::run_delivery_set,
            upscale::deliveries::inspect_delivery_set,
            upscale::run_audition,
            upscale::run_upscale_batch,
            upscale::inspect_upscale_batch,
            upscale::inspect_upscale_run,
            upscale::discover_latest_upscale_run,
            upscale::forget_latest_upscale_run,
            upscale::prepare_comparison_previews,
            upscale::prepare_master_crops,
            upscale::read_comparison_image,
            upscale::export_comparison_png,
            upscale::import_upscale_recipe,
            upscale::export_upscale_recipe,
            upscale::export_support_diagnostic,
            upscale::list_model_catalog,
            upscale::verify_model_assets,
            upscale::download_model_asset,
            upscale::install_local_model_asset,
            upscale::remove_local_model,
            upscale::export_commercial_challenge,
            upscale::import_commercial_challenge,
            upscale::reveal_commercial_challenge,
            upscale::pause_upscale,
            upscale::cancel_upscale,
            upscale::reveal_output,
        ]);
    #[cfg(not(test))]
    builder
        .run(tauri::generate_context!())
        .expect("failed to run Raster Upscale");
    #[cfg(test)]
    let _ = builder;
}
