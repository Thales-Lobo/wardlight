//! The main window: closing it hides it to the tray (docs/DESIGN.md "Desktop window and tray").

use tauri::webview::NewWindowResponse;
use tauri::{
    AppHandle, Manager, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent,
};

pub const MAIN: &str = "main";

pub fn create(app: &AppHandle, visible: bool) -> tauri::Result<WebviewWindow> {
    let window = WebviewWindowBuilder::new(app, MAIN, WebviewUrl::App("index.html".into()))
        .title("Wardlight")
        .inner_size(1280.0, 800.0)
        .min_inner_size(360.0, 480.0)
        .visible(visible)
        .on_navigation(is_app_url)
        .on_new_window(|_, _| NewWindowResponse::Deny)
        .build()?;
    let handle = window.clone();
    window.on_window_event(move |event| {
        if let WindowEvent::CloseRequested { api, .. } = event {
            api.prevent_close();
            let _ = handle.hide();
        }
    });
    Ok(window)
}

/// Only the bundled UI (and the dev server in debug builds) may load in the webview: no remote
/// content, no navigation away from the app (docs/SECURITY_MODEL.md, B7).
pub fn is_app_url(url: &Url) -> bool {
    match (url.scheme(), url.host_str()) {
        ("tauri", Some("localhost")) => true,
        ("http" | "https", Some("tauri.localhost")) => true,
        ("http", Some("127.0.0.1")) => cfg!(debug_assertions) && url.port() == Some(5173),
        ("about", None) => url.path() == "blank",
        _ => false,
    }
}

/// Bring the main window back (tray click, second launch).
pub fn show(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(MAIN) {
        let _ = window.unminimize();
        let _ = window.show();
        let _ = window.set_focus();
    }
}

#[cfg(test)]
mod tests {
    use super::is_app_url;
    use tauri::Url;

    fn allowed(url: &str) -> bool {
        is_app_url(&Url::parse(url).expect("valid URL"))
    }

    #[test]
    fn bundled_ui_is_allowed() {
        assert!(allowed("http://tauri.localhost/index.html#/game"));
        assert!(allowed("https://tauri.localhost/"));
        assert!(allowed("tauri://localhost/index.html"));
        assert!(allowed("about:blank"));
    }

    #[test]
    fn everything_else_is_refused() {
        assert!(!allowed("https://example.com/"));
        assert!(!allowed("http://tauri.localhost.example.com/"));
        assert!(!allowed("http://127.0.0.1:8765/api/health"));
        assert!(!allowed("file:///C:/Windows/win.ini"));
        assert!(!allowed("about:srcdoc"));
        assert!(!allowed("javascript:alert(1)"));
    }

    #[test]
    fn dev_server_only_in_debug_builds() {
        assert_eq!(allowed("http://127.0.0.1:5173/"), cfg!(debug_assertions));
    }
}
