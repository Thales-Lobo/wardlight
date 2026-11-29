//! Commands the webview may call.

use std::sync::Arc;
use std::time::Duration;

use tauri::{AppHandle, Manager, State};
use tauri_plugin_opener::OpenerExt;

use crate::sidecar::{BackendInfo, Sidecar};

const READY_WAIT: Duration = Duration::from_secs(60);

/// API base URL and per-launch token. Waits until the backend has started.
#[tauri::command]
pub async fn backend_info(sidecar: State<'_, Arc<Sidecar>>) -> Result<BackendInfo, String> {
    sidecar.wait_ready(READY_WAIT).await
}

/// Open the folder with the shell's and the backend's log files.
#[tauri::command]
pub fn open_logs_folder(app: AppHandle) -> Result<(), String> {
    open_logs(&app)
}

pub fn open_logs(app: &AppHandle) -> Result<(), String> {
    let dir = app
        .path()
        .app_local_data_dir()
        .map_err(|e| e.to_string())?
        .join("logs");
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    app.opener()
        .open_path(dir.to_string_lossy(), None::<&str>)
        .map_err(|e| e.to_string())
}
