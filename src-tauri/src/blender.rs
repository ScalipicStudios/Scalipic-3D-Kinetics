//! The Blender the app opens for one model, on a port of its own. A Blender of the user isn't touched.

use crate::library::{Result, Stats};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::fs;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

/// Written down, so the app finds it again after a restart.
#[derive(Serialize, Deserialize)]
pub struct Blender {
    pid: u32,
    pub port: u16,
    pub model: String,
}

const NOTE: &str = "blender.json";

/// The one the user chose, the one of the app, or the newest in the usual place.
pub fn find(chosen: &str, scripts: &Path) -> Option<PathBuf> {
    if !chosen.trim().is_empty() {
        return Some(PathBuf::from(chosen.trim())).filter(|p| p.is_file());
    }
    if let Some(own) = crate::kit::blender(scripts) {
        return Some(own);
    }
    if let Some(files) = std::env::var_os("ProgramFiles").filter(|_| cfg!(windows)) {
        return newest(&PathBuf::from(files).join("Blender Foundation"), "blender.exe");
    }
    let home = std::env::home_dir().unwrap_or_default();
    crate::programs::find("blender").or_else(|| [Path::new("/opt"), &home, &home.join("Applications")].iter().find_map(|p| newest(p, "blender")))
}

/// Folders are called after the version, such as `Blender 5.3` or `blender-5.3.0-linux-x64`.
fn newest(base: &Path, program: &str) -> Option<PathBuf> {
    let folders = fs::read_dir(base).ok()?.flatten().map(|e| e.path());
    let named = |p: &PathBuf| p.file_name().is_some_and(|n| n.to_string_lossy().to_lowercase().starts_with("blender"));
    folders.filter(named).map(|p| p.join(program)).filter(|p| p.is_file()).max()
}

impl Blender {
    pub fn start(exe: PathBuf, model: &str, folder: &Path, scripts: &Path, stop: impl Fn() -> bool) -> Result<Self> {
        let port = TcpListener::bind("127.0.0.1:0").and_then(|l| l.local_addr()).map_err(|e| e.to_string())?.port();
        let script = scripts.join("startup.py");
        fs::create_dir_all(scripts)
            .and_then(|()| fs::write(&script, include_str!("../scripts/startup.py")))
            .map_err(|e| e.to_string())?;
        let mut command = Command::new(exe);
        let file = folder.join("model.blend");
        if file.exists() {
            command.arg(file);
        }
        command.arg("--python").arg(script).env("KINETICS_PORT", port.to_string());
        if let Some(addons) = crate::kit::addons(scripts) {
            command.env("KINETICS_ADDONS", addons);
        }
        command.stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
        crate::programs::apart(&mut command);
        let mut child = command.spawn().map_err(|e| format!("Não consegui abrir o Blender: {e}"))?;
        let blender = Self { pid: child.id(), port, model: model.into() };
        let start = Instant::now();
        while !blender.answers() {
            if stop() {
                blender.quit();
                return Err("Parado.".into());
            }
            if !matches!(child.try_wait(), Ok(None)) {
                return Err("O Blender fechou antes de ficar pronto.".into());
            }
            if start.elapsed() > Duration::from_secs(120) {
                blender.quit();
                return Err("O Blender abriu, mas o addon MCP for Blender não respondeu. Confirma que está instalado.".into());
            }
            std::thread::sleep(Duration::from_millis(400));
        }
        let note = serde_json::to_string(&blender).map_err(|e| e.to_string())?;
        let _ = fs::write(scripts.join(NOTE), note);
        Ok(blender)
    }

    /// The one that an earlier run of the app left open, if it still is.
    pub fn again(scripts: &Path) -> Option<Self> {
        let blender: Self = serde_json::from_str(&fs::read_to_string(scripts.join(NOTE)).ok()?).ok()?;
        // Another program may have the port by now.
        let who = blender.run("import os; print('pid', os.getpid())", 5).ok()?;
        (who.trim() == format!("pid {}", blender.pid)).then_some(blender)
    }

    pub fn is_open(&self) -> bool {
        TcpStream::connect(("127.0.0.1", self.port)).is_ok()
    }

    pub fn answers(&self) -> bool {
        self.run("print('ok')", 5).is_ok()
    }

    pub fn quit(&self) {
        crate::programs::kill(self.pid);
    }

    /// One of the scripts that build something Claude asked for.
    pub fn make(&self, script: &str, input: &Value, people: &Path) -> Result<String> {
        // Inside r'''…''', where only a quote could end the text.
        let text = |v: &Value| v.to_string().replace('\'', "\\u0027");
        let code = script
            .replace("# __MATERIALS__", include_str!("../scripts/materials.py"))
            .replace("__FILE__", &text(&json!(people)))
            .replace("__SKELETON__", include_str!("../scripts/skeleton.json"))
            .replace("__INPUT__", &text(input));
        let said = self.run(&code, 580)?;
        said.lines().find_map(|l| l.strip_prefix("KINETICS ")).map(Into::into).ok_or_else(|| "O Blender não disse o que fez.".into())
    }

    /// Puts models of the library in the scene, unless they are in it already. Returns what is there now, as JSON.
    pub fn bring(&self, folder: &Path, sources: &[Value]) -> Result<String> {
        self.make(include_str!("../scripts/bring.py"), &json!({"folder": folder, "sources": sources}), Path::new(""))
    }

    /// Runs one of the app's own scripts and returns what it printed.
    fn run(&self, code: &str, seconds: u64) -> Result<String> {
        let failed = |e: std::io::Error| format!("O Blender não respondeu: {e}");
        let mut stream = TcpStream::connect(("127.0.0.1", self.port)).map_err(failed)?;
        stream.set_read_timeout(Some(Duration::from_secs(seconds))).map_err(failed)?;
        let order = json!({"type": "execute_code", "params": {"code": code}});
        stream.write_all(order.to_string().as_bytes()).map_err(failed)?;
        let (mut answer, mut part) = (vec![], [0; 8192]);
        // The answer has no end mark: it is over when it is whole JSON.
        let value: Value = loop {
            let n = stream.read(&mut part).map_err(failed)?;
            if n == 0 {
                return Err("O Blender fechou a ligação.".into());
            }
            answer.extend_from_slice(&part[..n]);
            if let Ok(value) = serde_json::from_slice(&answer) {
                break value;
            }
        };
        if value["status"] == "success" {
            Ok(value["result"]["result"].as_str().unwrap_or_default().into())
        } else {
            Err(format!("O Blender deu um erro: {}", value["message"]))
        }
    }

    /// Saves the scene, exports it and takes its picture. `None` if there is nothing in it.
    pub fn finish(&self, folder: &Path, extras: &Value) -> Result<Option<(Stats, Vec<String>)>> {
        #[derive(Deserialize)]
        struct Report {
            #[serde(flatten)]
            stats: Stats,
            problems: Vec<String>,
        }
        let place = serde_json::to_string(&folder.to_string_lossy()).map_err(|e| e.to_string())?;
        let script = include_str!("../scripts/finish.py").replace("# __BAKE__", include_str!("../scripts/bake.py")).replace("# __CLIPS__", include_str!("../scripts/clips.py"));
        let script = script.replace("__FOLDER__", &place).replace("__EXTRAS__", &extras.to_string());
        let said = self.run(&script, 900)?;
        let line = said.lines().find_map(|l| l.strip_prefix("KINETICS ")).ok_or("O Blender não disse o que guardou.")?;
        let report: Report = serde_json::from_str(line).map_err(|e| e.to_string())?;
        Ok((report.stats.parts > 0).then_some((report.stats, report.problems)))
    }
}
