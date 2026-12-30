//! Newer versions of the app, from its releases on GitHub. The setup program of the new version installs itself.

use crate::library::Result;
use crate::settings::Settings;
use crate::{Studio, lock, programs};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::path::{Path, PathBuf};
use std::time::Duration;
use std::{fs, io, thread};
use tauri::{AppHandle, Emitter, Manager};

const LATEST: &str = "https://api.github.com/repos/ScalipicStudios/Scalipic-3D-Kinetics/releases/latest";
const VERSION: &str = env!("CARGO_PKG_VERSION");
const ASSET: &str = if cfg!(windows) { "Scalipic-3D-Kinetics-Setup-Windows-x64.exe" } else { "Scalipic-3D-Kinetics-Setup-Linux-x64.run" };
const EVERY: Duration = Duration::from_secs(6 * 60 * 60);

#[derive(Clone, Default, Serialize)]
#[serde(tag = "state", rename_all = "lowercase")]
pub enum Update {
    /// Not asked yet.
    #[default]
    Idle,
    Checking,
    Current,
    Downloading { version: String },
    Ready { version: String },
    Failed { text: String },
}

#[derive(Deserialize)]
struct Release {
    tag_name: String,
    assets: Vec<Asset>,
}

#[derive(Deserialize)]
struct Asset {
    name: String,
    browser_download_url: String,
    /// `sha256:…`, worked out by GitHub.
    digest: Option<String>,
}

fn numbers(version: &str) -> Option<[u32; 3]> {
    let mut parts = version.trim_start_matches('v').split('.').map(|p| p.parse().ok());
    let all = [parts.next()??, parts.next()??, parts.next()??];
    parts.next().is_none().then_some(all)
}

fn newer(version: &str, than: &str) -> bool {
    matches!((numbers(version), numbers(than)), (Some(a), Some(b)) if a > b)
}

/// Beside the app, if its setup program put it there. Only then can that program replace it or take it away.
fn remover() -> Option<PathBuf> {
    let name = if cfg!(windows) { "uninstall.exe" } else { "uninstall" };
    Some(std::env::current_exe().ok()?.with_file_name(name)).filter(|p| p.is_file())
}

fn installed() -> bool {
    remover().is_some()
}

/// Starts the uninstaller, which waits for this app to end. An app that was not installed only closes.
pub fn uninstall() -> Result<()> {
    let Some(remover) = remover() else { return Ok(()) };
    let mut command = programs::command(&remover);
    command.args(["--uninstall", "--declined"]).current_dir(std::env::temp_dir());
    command.spawn().map(drop).map_err(|e| format!("Não consegui abrir o desinstalador: {e}"))
}

fn file(home: &Path) -> PathBuf {
    home.join("updates").join(ASSET)
}

pub fn hash(path: &Path) -> io::Result<String> {
    let mut hasher = Sha256::new();
    io::copy(&mut fs::File::open(path)?, &mut hasher)?;
    Ok(hasher.finalize().iter().map(|b| format!("{b:02x}")).collect())
}

fn show(app: &AppHandle, update: Update) {
    *lock(&app.state::<Studio>().update) = update.clone();
    let _ = app.emit("update", update);
}

/// Asks for the newest version, and gets it if it is newer than this one.
pub fn check(app: &AppHandle) {
    {
        let studio = app.state::<Studio>();
        let mut now = lock(&studio.update);
        if matches!(*now, Update::Checking | Update::Downloading { .. }) {
            return;
        }
        *now = Update::Checking;
    }
    show(app, Update::Checking);
    let found = get(app).unwrap_or_else(|text| Update::Failed { text });
    show(app, found);
}

fn get(app: &AppHandle) -> Result<Update> {
    let offline = |e: ureq::Error| format!("Não consegui procurar atualizações: {e}");
    let config = ureq::Agent::config_builder().user_agent("scalipic-3d-kinetics").timeout_connect(Some(Duration::from_secs(15))).timeout_global(Some(Duration::from_secs(900)));
    let agent = ureq::Agent::new_with_config(config.https_only(true).build());
    let text = agent.get(LATEST).call().and_then(|mut r| r.body_mut().read_to_string()).map_err(offline)?;
    let release: Release = serde_json::from_str(&text).map_err(|e| format!("O GitHub respondeu de forma inesperada: {e}"))?;
    let version = release.tag_name.trim_start_matches('v').to_owned();
    if !newer(&version, VERSION) {
        return Ok(Update::Current);
    }
    if !installed() {
        return Err(format!("Há a versão {version}, mas esta app não foi posta aqui pelo instalador. Descarrega-a do GitHub."));
    }
    let asset = release.assets.into_iter().find(|a| a.name == ASSET).ok_or("A versão nova não tem instalador para este sistema.")?;
    let wanted = asset.digest.as_deref().and_then(|d| d.strip_prefix("sha256:")).ok_or("Não há como confirmar o ficheiro da versão nova.")?;

    let path = file(&app.state::<Studio>().home);
    if hash(&path).is_ok_and(|h| h == wanted) {
        return Ok(Update::Ready { version });
    }
    show(app, Update::Downloading { version: version.clone() });
    let part = path.with_extension("part");
    let disk = |e: io::Error| format!("Não consegui descarregar a versão {version}: {e}");
    fs::create_dir_all(path.with_file_name("")).map_err(disk)?;
    let mut answer = agent.get(&asset.browser_download_url).call().map_err(offline)?;
    let mut out = fs::File::create(&part).map_err(disk)?;
    io::copy(&mut answer.body_mut().as_reader(), &mut out).map_err(disk)?;
    drop(out);
    if hash(&part).map_err(disk)? != wanted {
        let _ = fs::remove_file(&part);
        return Err("O ficheiro da versão nova chegou estragado. Não foi instalado.".into());
    }
    #[cfg(unix)]
    fs::set_permissions(&part, std::os::unix::fs::PermissionsExt::from_mode(0o755)).map_err(disk)?;
    fs::rename(&part, &path).map_err(disk)?;
    Ok(Update::Ready { version })
}

/// Looks now and then, unless the user turned it off.
pub fn watch(app: AppHandle) {
    thread::spawn(move || {
        let home = app.state::<Studio>().home.clone();
        // The setup program of the last update may still be ending.
        thread::sleep(Duration::from_secs(5));
        loop {
            if Settings::load(&home).updates && installed() {
                check(&app);
                if matches!(*lock(&app.state::<Studio>().update), Update::Current) {
                    let _ = fs::remove_dir_all(home.join("updates"));
                }
            }
            thread::sleep(EVERY);
        }
    });
}

/// Starts the setup program of the new version. It waits for this app to end.
pub fn apply(studio: &Studio, again: bool) -> Result<()> {
    let mut update = lock(&studio.update);
    if !matches!(*update, Update::Ready { .. }) {
        return Err("Ainda não há uma versão nova pronta.".into());
    }
    let mut command = programs::command(&file(&studio.home));
    command.arg("--update").current_dir(&studio.home);
    if again {
        command.arg("--relaunch");
    }
    command.spawn().map_err(|e| format!("Não consegui abrir o instalador da versão nova: {e}"))?;
    *update = Update::Idle;
    Ok(())
}

#[cfg(test)]
mod tests {
    #[test]
    fn only_newer_versions() {
        use super::newer;
        assert!(newer("v0.10.0", "0.9.9") && newer("1.0.0", "0.10.0"));
        assert!(!newer("0.2.0", "0.2.0") && !newer("0.1.9", "0.2.0"));
        assert!(!newer("0.3.0-beta", "0.2.0") && !newer("nightly", "0.2.0") && !newer("1.0.0.1", "0.2.0"));
    }
}
