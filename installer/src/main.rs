#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
//! Installs Scalipic 3D Kinetics for the current user, and takes it away again. Needs no administrator.
//! Without a window: `--silent [--dir <folder>]` and `--uninstall --silent`. The app then asks for the terms itself.
//! Started by the app for a new version: `--update [--relaunch]`, and when its terms are declined: `--uninstall --declined`.

mod system;
#[path = "../../src-tauri/src/terms.rs"]
mod terms;

use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};

type Result<T> = std::result::Result<T, String>;

const APP: &[u8] = include_bytes!(env!("KINETICS_APP"));
const ICON: &[u8] = include_bytes!("../icons/icon.png");
const VERSION: &str = env!("CARGO_PKG_VERSION");
const NAME: &str = "Scalipic 3D Kinetics";
const PROGRAM: &str = if cfg!(windows) { "scalipic-3d-kinetics.exe" } else { "scalipic-3d-kinetics" };
const REMOVER: &str = if cfg!(windows) { "uninstall.exe" } else { "uninstall" };

/// What was put where, so that exactly this is taken away.
#[derive(Clone, Serialize, Deserialize)]
struct Note {
    version: String,
    dir: PathBuf,
    shortcuts: Vec<PathBuf>,
}

fn local() -> Result<PathBuf> {
    dirs::data_local_dir().ok_or_else(|| "Não encontrei a tua pasta de dados.".into())
}

fn note_path() -> Result<PathBuf> {
    Ok(local()?.join("com.scalipic.kinetics3d.setup").join("installed.json"))
}

fn installed() -> Option<Note> {
    let note: Note = serde_json::from_str(&fs::read_to_string(note_path().ok()?).ok()?).ok()?;
    note.dir.join(PROGRAM).exists().then_some(note)
}

fn usual_dir() -> Result<PathBuf> {
    Ok(if cfg!(windows) { local()?.join("Programs").join(NAME) } else { local()?.join("scalipic-3d-kinetics") })
}

/// The settings, agents, skills and profiles of the app.
fn settings_dir() -> Result<PathBuf> {
    Ok(local()?.join("com.scalipic.kinetics3d"))
}

fn models_dir() -> Option<PathBuf> {
    Some(dirs::document_dir()?.join(NAME))
}

/// Written beside its place and then moved there, so a program is never half there.
fn put(path: &Path, data: &[u8]) -> Result<()> {
    let part = path.with_extension("part");
    let done = fs::write(&part, data).and_then(|()| system::make_program(&part)).and_then(|()| fs::rename(&part, path));
    done.map_err(|e| {
        let _ = fs::remove_file(&part);
        format!("Não consegui escrever {}: {e}. Se a app estiver aberta, fecha-a e tenta outra vez.", path.display())
    })
}

fn install(dir: &Path, desktop: bool) -> Result<()> {
    if !dir.is_absolute() {
        return Err("Escolhe uma pasta com o caminho completo.".into());
    }
    let before = installed();
    fs::create_dir_all(dir).map_err(|e| format!("Não consegui criar {}: {e}", dir.display()))?;
    let program = dir.join(PROGRAM);
    put(&program, APP)?;
    let this = std::env::current_exe().and_then(fs::read).map_err(|e| e.to_string())?;
    put(&dir.join(REMOVER), &this)?;
    fs::write(dir.join("icon.png"), ICON).map_err(|e| e.to_string())?;
    if let Some(before) = before {
        before.shortcuts.iter().for_each(|s| drop(fs::remove_file(s)));
        if before.dir != dir {
            remove_programs(&before.dir, SHORT)?;
        }
    }
    let mut note = Note { version: VERSION.into(), dir: dir.into(), shortcuts: vec![] };
    let path = note_path()?;
    let save = |note: &Note| {
        let text = serde_json::to_string_pretty(note).map_err(|e| e.to_string())?;
        fs::create_dir_all(path.parent().unwrap_or(&path)).and_then(|()| fs::write(&path, text)).map_err(|e| e.to_string())
    };
    // Known from here on, also if a shortcut fails.
    save(&note)?;
    note.shortcuts = system::shortcuts(dir, desktop)?;
    save(&note)?;
    system::register(dir, (APP.len() + this.len()) / 1024)
}

/// Tries, one each second, to delete a program that may still be closing.
const SHORT: u32 = 3;
const LONG: u32 = 30;

fn remove(path: &Path, tries: u32) -> std::io::Result<()> {
    for _ in 1..tries {
        if fs::remove_file(path).is_ok() {
            return Ok(());
        }
        std::thread::sleep(std::time::Duration::from_secs(1));
    }
    fs::remove_file(path)
}

/// Only what `install` put there. Anything else in the folder stays.
fn remove_programs(dir: &Path, tries: u32) -> Result<()> {
    for name in [PROGRAM, REMOVER, "icon.png"] {
        let path = dir.join(name);
        if path.exists() {
            remove(&path, tries).map_err(|e| format!("Não consegui apagar {}: {e}. Se a app estiver aberta, fecha-a e tenta outra vez.", path.display()))?;
        }
    }
    let _ = fs::remove_dir(dir);
    Ok(())
}

/// In the place of the version that is there. That one may still be closing.
fn update() -> Result<()> {
    let note = installed().ok_or("A app não está instalada.")?;
    let desktop = note.shortcuts.len() > 1;
    let mut done = install(&note.dir, desktop);
    for _ in 0..30 {
        if done.is_ok() {
            break;
        }
        std::thread::sleep(std::time::Duration::from_secs(1));
        done = install(&note.dir, desktop);
    }
    done
}

fn start_app() -> Result<()> {
    let note = installed().ok_or("A app não está instalada.")?;
    std::process::Command::new(note.dir.join(PROGRAM)).current_dir(&note.dir).spawn().map(drop).map_err(|e| e.to_string())
}

fn uninstall(settings: bool, models: bool, tries: u32) -> Result<()> {
    let note = installed().ok_or("A app já não está instalada.")?;
    remove_programs(&note.dir, tries)?;
    note.shortcuts.iter().for_each(|s| drop(fs::remove_file(s)));
    system::unregister();
    if let Ok(path) = note_path() {
        let _ = fs::remove_file(&path);
        let _ = path.parent().map(fs::remove_dir);
    }
    if let Ok(home) = settings_dir() {
        // The app gets these by itself. The Blender is its own, not the one of the user.
        for made in ["updates", "blender"] {
            let _ = fs::remove_dir_all(home.join(made));
        }
        // Who installs it again is asked again.
        let _ = fs::remove_file(terms::file(&home));
    }
    for (wanted, folder) in [(settings, settings_dir().ok()), (models, models_dir())] {
        if let Some(folder) = folder.filter(|f| wanted && f.exists()) {
            trash::delete(&folder).map_err(|e| format!("A app foi desinstalada, mas não consegui mover {} para a Reciclagem: {e}", folder.display()))?;
        }
    }
    Ok(())
}

#[derive(Serialize)]
struct Need {
    name: &'static str,
    why: &'static str,
    link: &'static str,
    found: bool,
}

#[derive(Serialize)]
struct Info {
    uninstall: bool,
    installed: Option<String>,
    version: &'static str,
    dir: PathBuf,
    models: Option<PathBuf>,
    needs: Vec<Need>,
    /// To accept before installing. None: this edition was accepted already.
    terms: Option<&'static str>,
}

const LINKS: [&str; 1] = ["https://claude.com/claude-code"];

#[tauri::command(async)]
fn info() -> Result<Info> {
    let note = installed();
    let need = |i: usize, name, why, found| Need { name, why, link: LINKS[i], found };
    Ok(Info {
        uninstall: note.is_some() && wants_uninstall(),
        installed: note.as_ref().map(|n| n.version.clone()),
        version: VERSION,
        dir: note.map_or_else(usual_dir, |n| Ok(n.dir))?,
        models: models_dir().filter(|m| m.exists()),
        needs: vec![
            need(0, "Claude Code", "quem modela, com a tua conta", system::has("claude")),
        ],
        terms: (!terms::accepted(&settings_dir()?)).then_some(terms::TEXT),
    })
}

#[tauri::command(async)]
fn choose() -> Option<PathBuf> {
    let folder = rfd::FileDialog::new().pick_folder()?;
    // In a folder of its own, unless it is one already.
    Some(if folder.ends_with(NAME) { folder } else { folder.join(NAME) })
}

#[tauri::command(async)]
fn start_install(dir: PathBuf, desktop: bool, accepted: bool) -> Result<()> {
    let home = settings_dir()?;
    if !accepted && !terms::accepted(&home) {
        return Err("Para instalar, tens de aceitar os termos e condições.".into());
    }
    install(&dir, desktop)?;
    terms::accept(&home)
}

#[tauri::command(async)]
fn start_uninstall(settings: bool, models: bool) -> Result<()> {
    uninstall(settings, models, SHORT)
}

/// Only the pages this program links to.
#[tauri::command(async)]
fn open_link(link: String) -> Result<()> {
    let link = LINKS.iter().find(|l| **l == link).ok_or("Esta ligação não existe.")?;
    system::open(link).map_err(|e| e.to_string())
}

#[tauri::command(async)]
fn launch(app: tauri::AppHandle) -> Result<()> {
    start_app()?;
    app.exit(0);
    Ok(())
}

#[tauri::command]
fn close(app: tauri::AppHandle) {
    app.exit(0);
}

fn wants_uninstall() -> bool {
    let called = std::env::current_exe().ok().and_then(|p| p.file_stem().map(|n| n.to_string_lossy().to_lowercase()));
    std::env::args().any(|a| a == "--uninstall") || called.is_some_and(|n| n.starts_with("uninstall"))
}

fn main() {
    let args: Vec<_> = std::env::args().collect();
    let silent = args.iter().any(|a| a == "--silent");
    if wants_uninstall() && system::step_aside(&args[1..]) {
        return;
    }
    let relaunch = args.iter().any(|a| a == "--relaunch");
    // If a wanted update fails, the window opens, where the user can try again.
    let updated = args.iter().any(|a| a == "--update").then(update).filter(|done| done.is_ok() || !relaunch);
    // The same for an app whose terms were declined.
    let declined = args.iter().any(|a| a == "--declined") && wants_uninstall() && uninstall(false, false, LONG).is_ok();
    let done = if declined {
        Ok(())
    } else if let Some(updated) = updated {
        updated.and_then(|()| if relaunch { start_app() } else { Ok(()) })
    } else if silent && wants_uninstall() {
        uninstall(false, false, SHORT)
    } else if silent {
        let dir = args.iter().position(|a| a == "--dir").and_then(|i| args.get(i + 1)).map(PathBuf::from);
        dir.map_or_else(usual_dir, Ok).and_then(|dir| install(&dir, false))
    } else {
        tauri::Builder::default()
            .invoke_handler(tauri::generate_handler![info, choose, start_install, start_uninstall, open_link, launch, close])
            .build(tauri::generate_context!())
            .map(|app| {
                app.run_return(|_, _| {});
            })
            .map_err(|e| e.to_string())
    };
    // The folder of this program also holds the note, which stays as long as the app does.
    system::clean_up(note_path().ok().filter(|n| !n.exists()).and_then(|n| n.parent().map(Path::to_owned)).filter(|p| p.exists()));
    if let Err(e) = done {
        eprintln!("{e}");
        std::process::exit(1);
    }
}
