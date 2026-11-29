fn main() {
    // App commands need an explicit permission in capabilities/ (docs/SECURITY_MODEL.md, B7).
    let manifest = tauri_build::AppManifest::new().commands(&["backend_info", "open_logs_folder"]);
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(manifest))
        .expect("Tauri build script failed");
}
