//! Finds programs, and runs them without a window.

use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

/// Looks where the system does, and where the installers of these programs put them.
pub fn find(name: &str) -> Option<PathBuf> {
    let mut places: Vec<PathBuf> = std::env::var_os("PATH").map(|p| std::env::split_paths(&p).collect()).unwrap_or_default();
    if let Some(home) = std::env::home_dir() {
        let usual = [".local/bin", ".claude/local", ".opencode/bin", ".bun/bin", ".cargo/bin", ".npm-global/bin"];
        places.extend(usual.map(|p| home.join(p)));
    }
    if let Some(data) = std::env::var_os("APPDATA").map(PathBuf::from) {
        places.push(data.join("npm"));
    }
    let names = if cfg!(windows) { vec![format!("{name}.exe"), format!("{name}.cmd")] } else { vec![name.to_owned()] };
    places.iter().flat_map(|p| names.iter().map(|n| p.join(n))).find(|p| p.is_file())
}

/// What a `.cmd` of npm starts. Windows can't hand texts of several lines to a `.cmd`.
fn behind(shim: &Path) -> Option<PathBuf> {
    let text = std::fs::read_to_string(shim).ok()?;
    let folder = shim.parent()?;
    let parts = text.split("%dp0%\\").chain(text.split("%~dp0\\")).filter_map(|t| t.split('"').next());
    parts.map(|p| folder.join(p)).filter(|p| p.is_file() && !p.ends_with("node.exe")).last()
}

pub fn command(path: &Path) -> Command {
    let shim = path.extension().is_some_and(|e| e.eq_ignore_ascii_case("cmd"));
    let real = if shim { behind(path) } else { None };
    let mut command = match real {
        Some(real) if real.extension().is_some_and(|e| e == "exe") => Command::new(real),
        Some(script) => {
            let mut node = Command::new(find("node").unwrap_or_else(|| "node".into()));
            node.arg(script);
            node
        }
        None => Command::new(path),
    };
    apart(&mut command);
    command.stdin(Stdio::null());
    command
}

/// Without a console window, or in a group of its own, so that `kill` ends all of it.
pub fn apart(command: &mut Command) {
    #[cfg(windows)]
    std::os::windows::process::CommandExt::creation_flags(command, 0x0800_0000);
    #[cfg(unix)]
    std::os::unix::process::CommandExt::process_group(command, 0);
}

pub fn version(path: &Path) -> Option<String> {
    let out = command(path).arg("--version").output().ok().filter(|o| o.status.success())?;
    Some(String::from_utf8_lossy(&out.stdout).lines().next()?.trim().into())
}

/// Ends a process and all it started.
pub fn kill(pid: u32) {
    let _ = if cfg!(windows) {
        command(Path::new("taskkill.exe")).args(["/T", "/F", "/PID", &pid.to_string()]).output()
    } else {
        command(Path::new("kill")).args(["-KILL", "--", &format!("-{pid}")]).output()
    };
}

/// Shows a folder in the file manager.
pub fn show(folder: &Path) -> std::io::Result<()> {
    let mut command = Command::new(if cfg!(windows) { "explorer" } else { "xdg-open" });
    command.arg(folder).spawn().map(drop)
}
