//! What differs between Windows and Linux.

use crate::{NAME, PROGRAM, REMOVER, Result, VERSION};
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::process::Command;

pub fn has(program: &str) -> bool {
    let mut places: Vec<PathBuf> = std::env::var_os("PATH").map(|p| std::env::split_paths(&p).collect()).unwrap_or_default();
    if let Some(home) = dirs::home_dir() {
        places.extend([".local/bin", ".claude/local", ".cargo/bin", ".npm-global/bin"].map(|p| home.join(p)));
    }
    if cfg!(windows) {
        places.extend(dirs::config_dir().map(|p| p.join("npm")));
    }
    let names = if cfg!(windows) { vec![format!("{program}.exe"), format!("{program}.cmd")] } else { vec![program.to_owned()] };
    places.iter().any(|p| names.iter().any(|n| p.join(n).is_file()))
}

fn folders(base: &Path) -> Vec<PathBuf> {
    fs::read_dir(base).into_iter().flatten().flatten().map(|e| e.path()).collect()
}

/// The add-on in the folders of any Blender version of this user.
pub fn has_addon() -> bool {
    let Some(base) = dirs::config_dir() else { return false };
    let base = if cfg!(windows) { base.join("Blender Foundation").join("Blender") } else { base.join("blender") };
    let places = folders(&base).into_iter().flat_map(|v| {
        let extensions = folders(&v.join("extensions"));
        std::iter::once(v.join("scripts").join("addons")).chain(extensions)
    });
    places.flat_map(|p| folders(&p)).any(|p| p.file_name().is_some_and(|n| n.to_string_lossy().replace('_', "").contains("blendermcp")))
}

#[cfg(windows)]
mod only {
    use super::*;
    use std::os::windows::process::CommandExt;
    use winreg::{RegKey, enums::HKEY_CURRENT_USER};

    const NO_WINDOW: u32 = 0x0800_0000;
    const KEY: &str = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Scalipic3DKinetics";

    pub fn has_blender() -> bool {
        let base = PathBuf::from(std::env::var_os("ProgramFiles").unwrap_or_default()).join("Blender Foundation");
        folders(&base).iter().any(|p| p.join("blender.exe").is_file())
    }

    pub fn make_program(_: &Path) -> io::Result<()> {
        Ok(())
    }

    pub fn open(link: &str) -> io::Result<()> {
        Command::new("explorer").arg(link).spawn().map(drop)
    }

    pub fn shortcuts(dir: &Path, desktop: bool) -> Result<Vec<PathBuf>> {
        let menu = dirs::config_dir().ok_or("Não encontrei o menu Iniciar.")?.join(r"Microsoft\Windows\Start Menu\Programs");
        let mut made = vec![];
        for place in std::iter::once(menu).chain(dirs::desktop_dir().filter(|_| desktop)) {
            let link = place.join(format!("{NAME}.lnk"));
            // Paths go in the environment, so nothing in them is read as a command.
            let script = "$l=(New-Object -ComObject WScript.Shell).CreateShortcut($env:K_LINK);$l.TargetPath=$env:K_TARGET;$l.WorkingDirectory=$env:K_DIR;$l.Save()";
            let out = Command::new("powershell")
                .args(["-NoProfile", "-NonInteractive", "-Command", script])
                .env("K_LINK", &link)
                .env("K_TARGET", dir.join(PROGRAM))
                .env("K_DIR", dir)
                .creation_flags(NO_WINDOW)
                .output()
                .map_err(|e| e.to_string())?;
            if !link.exists() {
                return Err(format!("A app foi instalada, mas não consegui criar o atalho. {}", String::from_utf8_lossy(&out.stderr)));
            }
            made.push(link);
        }
        Ok(made)
    }

    pub fn register(dir: &Path, kilobytes: usize) -> Result<()> {
        let write = || -> io::Result<()> {
            let (key, _) = RegKey::predef(HKEY_CURRENT_USER).create_subkey(KEY)?;
            let remover = dir.join(REMOVER);
            key.set_value("DisplayName", &NAME)?;
            key.set_value("DisplayVersion", &VERSION)?;
            key.set_value("Publisher", &"Scalipic Studios")?;
            key.set_value("DisplayIcon", &dir.join(PROGRAM).as_os_str())?;
            key.set_value("InstallLocation", &dir.as_os_str())?;
            key.set_value("UninstallString", &format!("\"{}\" --uninstall", remover.display()))?;
            key.set_value("QuietUninstallString", &format!("\"{}\" --uninstall --silent", remover.display()))?;
            key.set_value("EstimatedSize", &(kilobytes as u32))?;
            key.set_value("NoModify", &1u32)?;
            key.set_value("NoRepair", &1u32)
        };
        write().map_err(|e| format!("A app foi instalada, mas não ficou na lista de aplicações do Windows: {e}"))
    }

    pub fn unregister() {
        let _ = RegKey::predef(HKEY_CURRENT_USER).delete_subkey_all(KEY);
    }

    fn away() -> PathBuf {
        std::env::temp_dir().join(format!("scalipic-kinetics-uninstall-{}.exe", std::process::id()))
    }

    /// Windows can't delete a program that runs, so the uninstaller goes on from a copy elsewhere.
    pub fn step_aside(args: &[String]) -> bool {
        let Ok(this) = std::env::current_exe() else { return false };
        if this.file_name().is_none_or(|n| n != REMOVER) {
            return false;
        }
        let copy = away();
        let mut args: Vec<_> = args.iter().filter(|a| *a != "--uninstall").collect();
        let wanted = "--uninstall".to_owned();
        args.push(&wanted);
        fs::copy(&this, &copy).and_then(|_| Command::new(&copy).args(args).current_dir(std::env::temp_dir()).spawn()).is_ok()
    }

    /// That copy goes once it has ended, and `leftover`, what the window of this program kept.
    pub fn clean_up(leftover: Option<PathBuf>) {
        let Ok(this) = std::env::current_exe() else { return };
        let ours = this.file_name().is_some_and(|n| n.to_string_lossy().starts_with("scalipic-kinetics-uninstall-"))
            && this.parent().is_some_and(|p| fs::canonicalize(p).ok() == fs::canonicalize(std::env::temp_dir()).ok());
        let copy = Some(this).filter(|_| ours);
        if copy.is_none() && leftover.is_none() {
            return;
        }
        let script = "Start-Sleep 3; foreach ($p in $env:K_COPY, $env:K_LEFT) { if ($p) { Remove-Item -LiteralPath $p -Recurse -Force } }";
        let _ = Command::new("powershell")
            .args(["-NoProfile", "-NonInteractive", "-Command", script])
            .env("K_COPY", copy.unwrap_or_default())
            .env("K_LEFT", leftover.unwrap_or_default())
            .current_dir(std::env::temp_dir())
            .creation_flags(NO_WINDOW)
            .spawn();
    }
}

#[cfg(unix)]
mod only {
    use super::*;
    use std::os::unix::fs::PermissionsExt;

    pub fn has_blender() -> bool {
        let home = dirs::home_dir().unwrap_or_default();
        has("blender") || [PathBuf::from("/opt"), home].iter().flat_map(|p| folders(p)).any(|p| {
            p.file_name().is_some_and(|n| n.to_string_lossy().to_lowercase().starts_with("blender")) && p.join("blender").is_file()
        })
    }

    pub fn make_program(path: &Path) -> io::Result<()> {
        fs::set_permissions(path, fs::Permissions::from_mode(0o755))
    }

    pub fn open(link: &str) -> io::Result<()> {
        Command::new("xdg-open").arg(link).spawn().map(drop)
    }

    pub fn shortcuts(dir: &Path, desktop: bool) -> Result<Vec<PathBuf>> {
        let menu = dirs::data_dir().ok_or("Não encontrei o menu de aplicações.")?.join("applications");
        // Quoted as the desktop entry format asks.
        let quoted = |p: PathBuf| {
            let text = p.to_string_lossy().replace('\\', r"\\\\").replace('"', r#"\\""#).replace('`', r"\\`").replace('$', r"\\$").replace('%', "%%");
            format!("\"{text}\"")
        };
        let text = format!(
            "[Desktop Entry]\nType=Application\nName={NAME}\nComment=Modelos 3D feitos pelo Claude no Blender\nExec={}\nIcon={}\nTerminal=false\nCategories=Graphics;3DGraphics;\nActions=uninstall;\n\n[Desktop Action uninstall]\nName=Desinstalar\nExec={} --uninstall\n",
            quoted(dir.join(PROGRAM)),
            dir.join("icon.png").display(),
            quoted(dir.join(REMOVER)),
        );
        let mut made = vec![];
        for place in std::iter::once(menu).chain(dirs::desktop_dir().filter(|_| desktop)) {
            let file = place.join("scalipic-3d-kinetics.desktop");
            let done = fs::create_dir_all(&place).and_then(|()| fs::write(&file, &text)).and_then(|()| make_program(&file));
            done.map_err(|e| format!("A app foi instalada, mas não consegui criar o atalho: {e}"))?;
            made.push(file);
        }
        Ok(made)
    }

    pub fn register(_: &Path, _: usize) -> Result<()> {
        // The list of applications is the desktop entry.
        let _ = VERSION;
        Ok(())
    }

    pub fn unregister() {}

    /// Linux lets a program delete itself.
    pub fn step_aside(_: &[String]) -> bool {
        false
    }

    pub fn clean_up(leftover: Option<PathBuf>) {
        let _ = leftover.map(fs::remove_dir_all);
    }
}

pub use only::*;
