//! Tray icon and menu: Open, Pause/Resume, Open logs folder, Quit.
//! Labels are English for now; they move to the i18n files with the second locale (M7).

use std::sync::atomic::{AtomicBool, Ordering};

use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, Wry};

use crate::{commands, window};

pub const TRAY_ID: &str = "main";

/// Whether the user paused Wardlight from the tray. Polling and LLM calls honor it (issue #15).
#[derive(Default)]
pub struct Paused(pub AtomicBool);

pub fn create(app: &AppHandle) -> tauri::Result<()> {
    let open = MenuItem::with_id(app, "open", "Open Wardlight", true, None::<&str>)?;
    let pause = MenuItem::with_id(app, "pause", "Pause", true, None::<&str>)?;
    let logs = MenuItem::with_id(app, "logs", "Open logs folder", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
    let separator = PredefinedMenuItem::separator(app)?;
    let menu = Menu::with_items(app, &[&open, &pause, &separator, &logs, &quit])?;

    let mut builder = TrayIconBuilder::with_id(TRAY_ID)
        .tooltip("Wardlight · Idle")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(move |app, event| match event.id.as_ref() {
            "open" => window::show(app),
            "pause" => toggle_pause(app, &pause),
            "logs" => {
                if let Err(error) = commands::open_logs(app) {
                    log::error!("cannot open logs folder: {error}");
                }
            }
            "quit" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                window::show(tray.app_handle());
            }
        });
    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }
    builder.build(app)?;
    Ok(())
}

fn toggle_pause(app: &AppHandle, item: &MenuItem<Wry>) {
    let paused = !app.state::<Paused>().0.fetch_xor(true, Ordering::SeqCst);
    let _ = item.set_text(if paused { "Resume" } else { "Pause" });
    if let Some(tray) = app.tray_by_id(TRAY_ID) {
        let _ = tray.set_tooltip(Some(if paused {
            "Wardlight · Paused"
        } else {
            "Wardlight · Idle"
        }));
    }
    let _ = app.emit("pause-changed", paused);
}
