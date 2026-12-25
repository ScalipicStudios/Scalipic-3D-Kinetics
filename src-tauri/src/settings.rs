//! What the user chose, in `settings.json`. There is no place for keys: the programs have their own sign-in.

use crate::library::Result;
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::Path;

#[derive(Clone, Copy, PartialEq, Default, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    #[default]
    Claude,
    OpenClaude,
    OpenCode,
    /// Another program with the options of Claude Code.
    Other,
}

#[derive(Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct Program {
    pub kind: Kind,
    /// Empty: found by the app.
    pub path: String,
    /// Empty: what the program itself uses, or Opus for Claude Code.
    pub model: String,
}

#[derive(Clone, Copy, PartialEq, Default, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Mode {
    Auto,
    Manual,
    #[default]
    Off,
}

#[derive(Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct Connection {
    pub mode: Mode,
    /// An address, or a command that starts the server. For Blender: `blender.exe`, or empty.
    pub server: String,
    /// Folder of the project that gets the models.
    pub project: String,
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct Settings {
    pub program: Program,
    pub blender: Connection,
    pub unity: Connection,
    pub unreal: Connection,
    pub godot: Connection,
    /// Look for new versions of the app, and install them when it closes.
    pub updates: bool,
}

impl Default for Settings {
    fn default() -> Self {
        let engine = |server: &str| Connection { server: server.into(), ..Default::default() };
        Self {
            program: Program::default(),
            blender: Connection { mode: Mode::Auto, ..Default::default() },
            unity: engine("http://127.0.0.1:8080/mcp"),
            unreal: engine("http://127.0.0.1:8000/mcp"),
            godot: engine("npx -y @coding-solo/godot-mcp"),
            updates: true,
        }
    }
}

impl Settings {
    pub fn load(home: &Path) -> Self {
        fs::read_to_string(home.join("settings.json")).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default()
    }

    pub fn save(&self, home: &Path) -> Result<()> {
        let text = serde_json::to_string_pretty(self).map_err(|e| e.to_string())?;
        let part = home.join("settings.json.part");
        fs::create_dir_all(home)
            .and_then(|()| fs::write(&part, text))
            .and_then(|()| fs::rename(&part, home.join("settings.json")))
            .map_err(|e| format!("Não consegui guardar a configuração: {e}"))
    }
}
