//! Wardlight desktop shell (docs/adr/0002). Thin by design: it supervises the backend sidecar,
//! owns the window and tray, and relays OS features. No business logic lives here.

mod commands;
mod sidecar;
mod tray;
mod window;

use std::path::PathBuf;
use std::sync::Arc;

use tauri::{AppHandle, Manager, RunEvent};
use tauri_plugin_autostart::MacosLauncher;
use tauri_plugin_log::{RotationStrategy, Target, TargetKind};
use tauri_plugin_window_state::StateFlags;

use crate::sidecar::{Launch, Sidecar};

/// Started by "start with Windows": stay in the tray.
const HIDDEN_ARG: &str = "--hidden";
/// Development override for the backend command, e.g. `uv run --project .. wardlight`.
const SIDECAR_ENV: &str = "WARDLIGHT_SIDECAR";
const LOG_MAX_BYTES: u128 = 5 * 1024 * 1024;

pub fn run() {
    let start_hidden = std::env::args().any(|arg| arg == HIDDEN_ARG);
    let sidecar = Sidecar::new();
    let supervisor = Arc::clone(&sidecar);

    let app = tauri::Builder::default()
        // Must be the first plugin: a second launch only focuses the running window.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            window::show(app);
        }))
        .plugin(
            tauri_plugin_log::Builder::new()
                .targets([Target::new(TargetKind::LogDir {
                    file_name: Some("desktop".into()),
                })])
                .max_file_size(LOG_MAX_BYTES)
                .rotation_strategy(RotationStrategy::KeepSome(5))
                .level(log::LevelFilter::Info)
                .build(),
        )
        .plugin(
            tauri_plugin_window_state::Builder::new()
                .with_state_flags(StateFlags::all() & !StateFlags::VISIBLE)
                .build(),
        )
        .plugin(tauri_plugin_autostart::init(
            MacosLauncher::LaunchAgent,
            Some(vec![HIDDEN_ARG]),
        ))
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_process::init())
        .plugin(tauri_plugin_opener::init())
        .manage(sidecar)
        .manage(tray::Paused::default())
        .invoke_handler(tauri::generate_handler![
            commands::backend_info,
            commands::open_logs_folder
        ])
        .setup(move |app| {
            let handle = app.handle().clone();
            supervisor.start(launch(&handle)?);
            window::create(&handle, !start_hidden)?;
            tray::create(&handle)?;
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build the Wardlight desktop app");

    app.run(|app, event| {
        if let RunEvent::Exit = event {
            app.state::<Arc<Sidecar>>().stop();
        }
    });
}

fn launch(app: &AppHandle) -> Result<Launch, Box<dyn std::error::Error>> {
    let data_dir = app.path().app_local_data_dir()?;
    if let Ok(command) = std::env::var(SIDECAR_ENV) {
        let mut parts = command.split_whitespace().map(str::to_owned);
        let program = parts.next().ok_or("WARDLIGHT_SIDECAR is empty")?;
        return Ok(Launch {
            program: PathBuf::from(program),
            args: parts.collect(),
            data_dir,
        });
    }
    let executable = if cfg!(windows) {
        "wardlight-server.exe"
    } else {
        "wardlight-server"
    };
    Ok(Launch {
        program: app.path().resource_dir()?.join("sidecar").join(executable),
        args: Vec::new(),
        data_dir,
    })
}
