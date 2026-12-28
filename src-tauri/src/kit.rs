//! The Blender that belongs to the app: portable, with the add-on and the MCP server. Got once, from where they are published.

use crate::library::Result;
use crate::settings::Settings;
use crate::{Studio, assistant, blender, lock, programs, updates};
use serde::Serialize;
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::time::Duration;
use std::{fs, io, thread};
use tauri::{AppHandle, Emitter, Manager};

/// A new number here makes every app get the parts again.
const NAME: &str = "blender-5.3.1-mcp-2.7.0";
const PAGE: &str = "https://download.blender.org/release/Blender5.3/";
#[cfg(windows)]
const FILE: (&str, u64, &str) = ("blender-5.3.1-windows-x64.zip", 425_321_584, "7545c1e6e505297e8ba63d2cd6939daeba6c90c91946a8f6b7ef741e334b8005");
#[cfg(not(windows))]
const FILE: (&str, u64, &str) = ("blender-5.3.1-linux-x64.tar.xz", 405_880_728, "32949925325bb85ee4273ea4c05841aa7abad81c5549c1543409f6824bc182fe");
const PROGRAM: &str = if cfg!(windows) { "blender.exe" } else { "blender" };
const PYTHON: &str = if cfg!(windows) { "5.3/python/bin/python.exe" } else { "5.3/python/bin/python3.13" };
/// Everything the MCP server is made of, each part with its hash.
const PARTS: &str = include_str!("../scripts/server.txt");
/// Python started with `-I` knows nothing of the user's own Python. The parts go before older ones that Blender has.
const SERVE: &str = "import os, site, sys\nown = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mcp')\nsys.path.insert(0, own)\nsite.addsitedir(own)\nfrom blender_mcp.server import main\nsys.exit(main())\n";

#[derive(Clone, Default, Serialize)]
#[serde(tag = "state", rename_all = "lowercase")]
pub enum Kit {
    /// There, or not needed.
    #[default]
    Ready,
    Working { text: String, percent: Option<u8> },
    Failed { text: String },
}

fn place(home: &Path) -> PathBuf {
    home.join("blender").join(NAME)
}

/// Only once every part is there and was tried.
fn ready(home: &Path) -> bool {
    place(home).join("ready").is_file()
}

pub fn blender(home: &Path) -> Option<PathBuf> {
    ready(home).then(|| place(home).join(PROGRAM))
}

/// Folder with the add-on, for a Blender of the user that lacks it.
pub fn addons(home: &Path) -> Option<PathBuf> {
    ready(home).then(|| place(home).join("portable/scripts/addons"))
}

/// What starts the MCP server.
pub fn server(home: &Path) -> Option<Vec<String>> {
    if ready(home) {
        let place = place(home);
        return Some(vec![place.join(PYTHON).to_string_lossy().into(), "-I".into(), place.join("serve.py").to_string_lossy().into()]);
    }
    programs::find("uvx").map(|p| vec![p.to_string_lossy().into(), "mcp-for-blender".into()])
}

fn show(app: &AppHandle, kit: Kit) {
    *lock(&app.state::<Studio>().kit) = kit.clone();
    let _ = app.emit("kit", kit);
}

/// Gets what is missing, without keeping the app waiting.
pub fn prepare(app: AppHandle) {
    let studio = app.state::<Studio>();
    let chosen = Settings::load(&studio.home).blender.server;
    let own = !chosen.trim().is_empty() && blender::find(&chosen, &studio.home).is_some() && assistant::has_server(&studio.home);
    let mut now = lock(&studio.kit);
    if ready(&studio.home) || own || matches!(*now, Kit::Working { .. }) {
        return;
    }
    *now = Kit::Working { text: "A preparar o Blender…".into(), percent: None };
    drop(now);
    let home = studio.home.clone();
    let after = app.clone();
    thread::spawn(move || {
        let done = install(&home, |text, percent| show(&after, Kit::Working { text: text.into(), percent }));
        show(&after, done.map_or_else(|text| Kit::Failed { text }, |()| Kit::Ready));
    });
}

fn install(home: &Path, tell: impl Fn(&str, Option<u8>)) -> Result<()> {
    let base = home.join("blender");
    let new = base.join("new");
    let disk = |e: io::Error| format!("Não consegui preparar o Blender: {e}. São precisos 2 GB livres.");
    fs::create_dir_all(&base).map_err(disk)?;
    let packed = base.join(FILE.0);
    download(&packed, |p| tell("A descarregar o Blender. Só acontece uma vez.", Some(p)))?;

    tell("A instalar o Blender na pasta da app…", None);
    if new.exists() {
        fs::remove_dir_all(&new).map_err(disk)?;
    }
    fs::create_dir_all(&new).map_err(disk)?;
    // The one of Windows also opens zip files, another one in the PATH may not.
    let tar = std::env::var_os("SystemRoot").filter(|_| cfg!(windows)).map_or("tar".into(), |r| PathBuf::from(r).join("System32/tar.exe"));
    run(programs::command(&tar).arg("-xf").arg(&packed).arg("-C").arg(&new).arg("--strip-components=1"), "abrir o Blender descarregado")?;

    tell("A instalar o addon e o servidor MCP…", None);
    let list = new.join("server.txt");
    fs::write(&list, PARTS).and_then(|()| fs::write(new.join("serve.py"), SERVE)).map_err(disk)?;
    let mut pip = programs::command(&new.join(PYTHON));
    pip.args(["-I", "-m", "pip", "install", "--isolated", "--no-input", "--disable-pip-version-check", "--no-cache-dir", "--no-deps", "--only-binary", ":all:", "--require-hashes"]);
    run(pip.arg("--target").arg(new.join("mcp")).arg("-r").arg(&list), "instalar o servidor MCP")?;
    // With this folder next to it, Blender keeps everything there and leaves the user's own settings alone.
    let addons = new.join("portable/scripts/addons");
    fs::create_dir_all(&addons).and_then(|()| fs::copy(new.join("mcp/blender_mcp/bundled/addon.py"), addons.join("blender_mcp.py"))).map_err(disk)?;

    tell("A experimentar o Blender…", None);
    let script = new.join("portable.py");
    fs::write(&script, include_str!("../scripts/portable.py")).map_err(disk)?;
    let said = run(programs::command(&new.join(PROGRAM)).args(["-b", "--python-exit-code", "1", "--python"]).arg(&script), "ligar o addon no Blender")?;
    if !said.contains("KINETICS ready") {
        return Err("O Blender da app abriu, mas o addon não ficou ligado.".into());
    }
    run(programs::command(&new.join(PYTHON)).arg("-I").arg(new.join("serve.py")).arg("--help"), "abrir o servidor MCP")?;

    fs::write(new.join("ready"), NAME).map_err(disk)?;
    let last = place(home);
    if last.exists() {
        fs::remove_dir_all(&last).map_err(disk)?;
    }
    // Something that looks at new files, such as an antivirus, may hold them for a moment.
    let mut moved = fs::rename(&new, &last);
    for _ in 0..20 {
        if moved.is_ok() {
            break;
        }
        thread::sleep(Duration::from_millis(500));
        moved = fs::rename(&new, &last);
    }
    moved.map_err(disk)?;
    // The download, and the one of an earlier version.
    for old in fs::read_dir(&base).into_iter().flatten().flatten().map(|e| e.path()).filter(|p| *p != last) {
        let _ = if old.is_dir() { fs::remove_dir_all(old) } else { fs::remove_file(old) };
    }
    Ok(())
}

fn run(command: &mut std::process::Command, what: &str) -> Result<String> {
    // Settings of another Blender of the user don't count here.
    for name in ["BLENDER_USER_RESOURCES", "BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS", "BLENDER_USER_EXTENSIONS", "BLENDER_SYSTEM_SCRIPTS"] {
        command.env_remove(name);
    }
    let out = command.output().map_err(|e| format!("Não consegui {what}: {e}"))?;
    let (said, wrong) = (String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
    if out.status.success() {
        return Ok(said.into_owned());
    }
    let last = wrong.lines().chain(said.lines()).rfind(|l| !l.trim().is_empty()).unwrap_or("sem explicação").to_owned();
    Err(format!("Não consegui {what}: {last}"))
}

/// Goes on where an earlier try stopped.
fn download(path: &Path, tell: impl Fn(u8)) -> Result<()> {
    let (name, size, wanted) = FILE;
    let whole = |p: &Path| updates::hash(p).is_ok_and(|h| h == wanted);
    if whole(path) {
        return Ok(());
    }
    let part = path.with_extension("part");
    let disk = |e: io::Error| format!("A descarga do Blender parou: {e}. Carrega em Tentar outra vez para continuar.");
    let mut out = fs::OpenOptions::new().create(true).append(true).open(&part).map_err(disk)?;
    let mut have = out.metadata().map_err(disk)?.len();
    if have > size {
        out.set_len(0).map_err(disk)?;
        have = 0;
    }
    if have < size {
        let config = ureq::Agent::config_builder().user_agent("scalipic-3d-kinetics").timeout_connect(Some(Duration::from_secs(20))).timeout_recv_response(Some(Duration::from_secs(60)));
        let agent = ureq::Agent::new_with_config(config.https_only(true).build());
        let mut answer = agent
            .get(format!("{PAGE}{name}"))
            .header("Range", format!("bytes={have}-"))
            .call()
            .map_err(|e| format!("Não consegui descarregar o Blender: {e}. Confirma a ligação à internet."))?;
        if answer.status() != 206 {
            out.set_len(0).and_then(|()| out.seek(SeekFrom::Start(0))).map_err(disk)?;
            have = 0;
        }
        let mut from = answer.body_mut().with_config().limit(size + 1).reader();
        let mut piece = vec![0; 1 << 18];
        let mut shown = u8::MAX;
        loop {
            let n = from.read(&mut piece).map_err(disk)?;
            if n == 0 {
                break;
            }
            out.write_all(&piece[..n]).map_err(disk)?;
            have += n as u64;
            let percent = (have * 100 / size).min(100) as u8;
            if percent != shown {
                shown = percent;
                tell(percent);
            }
        }
    }
    drop(out);
    if have < size {
        return Err("A descarga do Blender parou a meio. Carrega em Tentar outra vez para continuar.".into());
    }
    if !whole(&part) {
        let _ = fs::remove_file(&part);
        return Err("O Blender descarregado chegou estragado e não foi instalado. Tenta outra vez.".into());
    }
    fs::rename(&part, path).map_err(disk)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Downloads 425 MB, so only when asked for: `cargo test --release -- --ignored`. `KINETICS_KIT` keeps the result.
    #[test]
    #[ignore]
    fn the_portable_blender_works() {
        let kept = std::env::var_os("KINETICS_KIT").map(PathBuf::from);
        let home = kept.clone().unwrap_or_else(|| std::env::temp_dir().join(format!("kinetics kit {}", std::process::id())));
        install(&home, |text, percent| if percent.is_none_or(|p| p % 20 == 0) { println!("{text} {percent:?}") }).unwrap();
        assert!(blender(&home).unwrap().is_file() && addons(&home).unwrap().join("blender_mcp.py").is_file());
        assert_eq!(fs::read_dir(home.join("blender")).unwrap().count(), 1);
        if kept.is_none() {
            fs::remove_dir_all(home).unwrap();
        }
    }
}
