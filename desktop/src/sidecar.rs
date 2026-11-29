//! Starts and supervises the Python backend (docs/adr/0006).
//!
//! The shell writes a fresh 256-bit token to the sidecar's stdin, the sidecar binds a free port on
//! 127.0.0.1 and prints `WARDLIGHT_READY {"port": N}`. Only the webview gets the token, through the
//! `backend_info` command. If the sidecar exits, it is restarted with exponential backoff.

use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc;
use std::sync::{Arc, Mutex, MutexGuard, PoisonError};
use std::thread;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use tokio::sync::watch;

const READY_PREFIX: &str = "WARDLIGHT_READY ";
const READY_TIMEOUT: Duration = Duration::from_secs(60);
const POLL_INTERVAL: Duration = Duration::from_millis(500);
const MAX_BACKOFF: Duration = Duration::from_secs(30);
const STABLE_RUN: Duration = Duration::from_secs(60);
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

/// Where the webview finds the API and how it authenticates.
#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct BackendInfo {
    pub base_url: String,
    pub token: String,
}

/// How to start the backend.
#[derive(Clone, Debug)]
pub struct Launch {
    /// Executable: the bundled `wardlight-server`, or a development command such as `uv`.
    pub program: PathBuf,
    /// Arguments placed before `serve --port 0 --token-stdin`.
    pub args: Vec<String>,
    /// The app's local data directory, also used by the uninstaller's "delete app data" option.
    pub data_dir: PathBuf,
}

#[derive(Deserialize)]
struct Ready {
    port: u16,
}

/// Supervisor of the backend process.
pub struct Sidecar {
    info: watch::Sender<Option<BackendInfo>>,
    child: Mutex<Option<Child>>,
    stopping: AtomicBool,
}

impl Sidecar {
    pub fn new() -> Arc<Self> {
        let (info, _) = watch::channel(None);
        Arc::new(Self {
            info,
            child: Mutex::new(None),
            stopping: AtomicBool::new(false),
        })
    }

    /// Start supervising the backend on a background thread.
    pub fn start(self: &Arc<Self>, launch: Launch) {
        let sidecar = Arc::clone(self);
        thread::spawn(move || sidecar.supervise(&launch));
    }

    /// Wait until the backend is ready (or report why it is not).
    pub async fn wait_ready(&self, timeout: Duration) -> Result<BackendInfo, String> {
        let mut receiver = self.info.subscribe();
        match tokio::time::timeout(timeout, receiver.wait_for(Option::is_some)).await {
            Ok(Ok(info)) => info.clone().ok_or_else(|| "backend not ready".to_owned()),
            Ok(Err(_)) => Err("backend supervisor stopped".to_owned()),
            Err(_) => Err("backend did not start in time; see the logs folder".to_owned()),
        }
    }

    /// Stop the backend for good (on quit).
    pub fn stop(&self) {
        self.stopping.store(true, Ordering::SeqCst);
        if let Some(child) = self.lock_child().as_mut() {
            let _ = child.kill();
            let _ = child.wait();
        }
        self.info.send_replace(None);
    }

    fn lock_child(&self) -> MutexGuard<'_, Option<Child>> {
        self.child.lock().unwrap_or_else(PoisonError::into_inner)
    }

    fn supervise(&self, launch: &Launch) {
        let mut backoff = Duration::from_secs(1);
        while !self.stopping.load(Ordering::SeqCst) {
            let started = Instant::now();
            if let Err(error) = self.run_once(launch) {
                log::error!("backend run failed: {error}");
            }
            self.info.send_replace(None);
            if self.stopping.load(Ordering::SeqCst) {
                break;
            }
            if started.elapsed() > STABLE_RUN {
                backoff = Duration::from_secs(1);
            }
            log::warn!("restarting backend in {} s", backoff.as_secs());
            thread::sleep(backoff);
            backoff = (backoff * 2).min(MAX_BACKOFF);
        }
    }

    fn run_once(&self, launch: &Launch) -> Result<(), String> {
        let token = new_token()?;
        let mut child = spawn(launch, &token).map_err(|e| format!("cannot start backend: {e}"))?;
        let stdout = child.stdout.take().ok_or("backend stdout unavailable")?;
        *self.lock_child() = Some(child);
        match wait_for_port(stdout) {
            Some(port) => {
                log::info!("backend ready on port {port}");
                self.info.send_replace(Some(BackendInfo {
                    base_url: format!("http://127.0.0.1:{port}"),
                    token,
                }));
            }
            None => {
                self.kill_child();
                return Err("backend did not announce readiness".to_owned());
            }
        }
        self.wait_for_exit();
        Ok(())
    }

    fn kill_child(&self) {
        if let Some(child) = self.lock_child().as_mut() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }

    fn wait_for_exit(&self) {
        loop {
            {
                let mut guard = self.lock_child();
                match guard.as_mut().map(Child::try_wait) {
                    Some(Ok(Some(status))) => {
                        log::warn!("backend exited: {status}");
                        *guard = None;
                        return;
                    }
                    Some(Ok(None)) => {}
                    Some(Err(error)) => {
                        log::error!("cannot query backend status: {error}");
                        return;
                    }
                    None => return,
                }
            }
            thread::sleep(POLL_INTERVAL);
        }
    }
}

fn spawn(launch: &Launch, token: &str) -> std::io::Result<Child> {
    let mut command = Command::new(&launch.program);
    command
        .args(&launch.args)
        .args(["serve", "--port", "0", "--token-stdin"])
        .env("WARDLIGHT_RUNTIME", "desktop")
        .env("WARDLIGHT_HOST", "127.0.0.1")
        .env("WARDLIGHT_DATA_DIR", &launch.data_dir)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null()); // the backend writes its own rotating log file in the data dir
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    let mut child = command.spawn()?;
    if let Some(mut stdin) = child.stdin.take() {
        writeln!(stdin, "{token}")?;
    }
    Ok(child)
}

/// Read stdout until the ready line (or give up), then keep draining it in the background.
fn wait_for_port(stdout: ChildStdout) -> Option<u16> {
    let (sender, receiver) = mpsc::channel();
    thread::spawn(move || {
        let mut lines = BufReader::new(stdout).lines();
        for line in lines.by_ref().map_while(Result::ok) {
            if let Some(port) = parse_ready_line(&line) {
                let _ = sender.send(port);
                break;
            }
        }
        for line in lines.map_while(Result::ok) {
            log::debug!("backend stdout: {line}");
        }
    });
    receiver.recv_timeout(READY_TIMEOUT).ok()
}

/// Port from a `WARDLIGHT_READY {"port": N}` line.
pub fn parse_ready_line(line: &str) -> Option<u16> {
    let payload = line.trim().strip_prefix(READY_PREFIX)?;
    serde_json::from_str::<Ready>(payload)
        .ok()
        .map(|ready| ready.port)
}

/// 256 random bits as 64 hex characters.
pub fn new_token() -> Result<String, String> {
    let mut bytes = [0_u8; 32];
    getrandom::fill(&mut bytes).map_err(|e| format!("no secure randomness: {e}"))?;
    Ok(bytes.iter().map(|byte| format!("{byte:02x}")).collect())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_ready_line() {
        assert_eq!(
            parse_ready_line(r#"WARDLIGHT_READY {"port": 51234}"#),
            Some(51234)
        );
        assert_eq!(
            parse_ready_line("WARDLIGHT_READY {\"port\": 80}\r\n"),
            Some(80)
        );
        assert_eq!(parse_ready_line("INFO started"), None);
        assert_eq!(parse_ready_line("WARDLIGHT_READY nonsense"), None);
    }

    #[test]
    fn tokens_are_long_and_unique() {
        let first = new_token().expect("token");
        let second = new_token().expect("token");
        assert_eq!(first.len(), 64);
        assert!(first.chars().all(|c| c.is_ascii_hexdigit()));
        assert_ne!(first, second);
    }
}
