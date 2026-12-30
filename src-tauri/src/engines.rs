//! Unity, Unreal and Godot: whether their MCP server is there, and how a model gets into a project.

use crate::library::Result;
use crate::mcp::Server;
use crate::settings::Connection;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value, json};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

#[derive(Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Engine {
    Unity,
    Unreal,
    Godot,
}

#[derive(Serialize)]
pub struct State {
    /// `connected`, `waiting` (something is still to be done) or `missing`.
    pub state: &'static str,
    pub text: String,
}

impl State {
    pub fn new(state: &'static str, text: impl Into<String>) -> Self {
        Self { state, text: text.into() }
    }
}

const FOLDER: &str = "Scalipic3DKinetics";

impl Engine {
    pub fn name(self) -> &'static str {
        match self {
            Self::Unity => "Unity",
            Self::Unreal => "Unreal",
            Self::Godot => "Godot",
        }
    }

    /// What `finish.py` wrote for this engine.
    pub fn file(self) -> &'static str {
        if self == Self::Godot { "model.glb" } else { "model.fbx" }
    }

    fn check_project(self, project: &str) -> Result<PathBuf> {
        if project.trim().is_empty() {
            return Err(format!("Escolhe a pasta do projeto do {}.", self.name()));
        }
        let folder = PathBuf::from(project.trim());
        let (fine, wanted) = match self {
            Self::Unity => (folder.join("Assets").is_dir() && folder.join("ProjectSettings").is_dir(), "Assets e ProjectSettings"),
            Self::Unreal => (unreal_name(&folder).is_some(), "um ficheiro .uproject"),
            Self::Godot => (folder.join("project.godot").is_file(), "project.godot"),
        };
        if fine { Ok(folder) } else { Err(format!("Esta pasta não é um projeto do {}: falta {wanted}.", self.name())) }
    }

    pub fn state(self, with: &Connection) -> State {
        let project = self.check_project(&with.project);
        match self.connect(with) {
            Err(e) => State::new("missing", e),
            Ok((_, Err(e))) => State::new("waiting", e),
            Ok((tools, Ok(()))) => match project {
                Err(e) => State::new("waiting", format!("Servidor ligado, com {tools} ferramentas. {e}")),
                Ok(_) => State::new("connected", format!("Ligado, com {tools} ferramentas")),
            },
        }
    }

    /// How many tools there are, and whether the editor behind the server is the right one.
    fn connect(self, with: &Connection) -> Result<(usize, Result<()>)> {
        let mut server = Server::open(&with.server)?;
        let tools = server.tools()?.len();
        let editor = if self == Self::Unity { unity_project(&mut server, &with.project) } else { Ok(()) };
        Ok((tools, editor))
    }

    /// Puts the model in the project and says what became of it. What has bones or moves comes with its clips.
    pub fn send(self, with: &Connection, from: &Path, id: &str, moving: bool) -> Result<String> {
        let project = self.check_project(&with.project)?;
        let source = &from.join(self.file());
        let kind = source.extension().unwrap_or_default().to_string_lossy();
        // Unreal keeps its own format in Content, and what it was made from elsewhere.
        let folder = if self == Self::Unity { project.join("Assets").join(FOLDER) } else { project.join(FOLDER) };
        let file = folder.join(format!("{id}.{kind}"));
        let copied = fs::create_dir_all(&folder).and_then(|()| fs::copy(source, &file));
        copied.map_err(|e| format!("Não consegui copiar o modelo para {}: {e}", folder.display()))?;

        if moving {
            let clips = copy_clips(&from.join("animations"), &folder.join(format!("{id}_animations")), &kind);
            clips.map_err(|e| format!("Não consegui copiar as animações para {}: {e}", folder.display()))?;
            if self == Self::Unreal {
                // Its server only knows how to import what doesn't move.
                return Ok(format!("Copiado para {}. No Unreal, arrasta os ficheiros para o Content Browser: a importação de esqueletos e animações é feita no editor.", folder.display()));
            }
        }

        // The engine writes this when it has the model.
        let proof = match self {
            Self::Unity => folder.join(format!("{id}.{kind}.meta")),
            Self::Unreal => project.join("Content").join(FOLDER).join(format!("{}.uasset", unreal_asset(id))),
            Self::Godot => folder.join(format!("{id}.{kind}.import")),
        };
        let before = changed(&proof);
        let asked = self.import(with, &file, id);
        let start = Instant::now();
        let wait = Duration::from_secs(if asked.is_ok() && self != Self::Godot { 20 } else { 3 });
        let done = loop {
            if proof.exists() && (self == Self::Unity || changed(&proof) != before) {
                break true;
            }
            if start.elapsed() > wait {
                break false;
            }
            std::thread::sleep(Duration::from_millis(300));
        };
        let place = file.strip_prefix(&project).unwrap_or(&file).display();
        match (done, asked) {
            (true, Ok(())) => Ok(format!("Importado no {}: {place}", self.name())),
            (_, _) if self == Self::Godot => Ok(format!("Copiado para o projeto do Godot: {place}. O Godot importa-o quando voltares ao editor.")),
            (_, Ok(())) => Err(format!("Copiei o modelo para {place}, mas o {} ainda não o importou.", self.name())),
            (_, Err(e)) if self == Self::Unity => Err(format!("Copiei o modelo para {place}. O Unity importa-o quando abrires o projeto. Pelo MCP não deu: {e}")),
            (_, Err(e)) => Err(format!("Copiei o modelo para {place}, mas não o importei. Arrasta-o para o Content Browser. Pelo MCP não deu: {e}")),
        }
    }

    fn import(self, with: &Connection, file: &Path, id: &str) -> Result<()> {
        match self {
            // Godot imports by itself, and its server has no tool for it.
            Self::Godot => Ok(()),
            Self::Unity => {
                let mut server = Server::open(&with.server)?;
                unity_project(&mut server, &with.project)?;
                server.call("refresh_unity", json!({"mode": "force", "scope": "assets", "compile": "none", "wait_for_ready": true})).map(drop)
            }
            Self::Unreal => unreal_import(&mut Server::open(&with.server)?, file, &unreal_asset(id)),
        }
    }
}

/// Those of before go, so that what was renamed isn't there twice. The rest of the folder stays.
fn copy_clips(from: &Path, to: &Path, kind: &str) -> std::io::Result<()> {
    let clips: Vec<_> = fs::read_dir(from).into_iter().flatten().flatten().map(|e| e.path()).filter(|p| p.extension().is_some_and(|e| e == kind)).collect();
    if clips.is_empty() {
        return Ok(());
    }
    fs::create_dir_all(to)?;
    for old in fs::read_dir(to)?.flatten().map(|e| e.path()).filter(|p| p.extension().is_some_and(|e| e == kind)) {
        if !clips.iter().any(|c| c.file_name() == old.file_name()) {
            fs::remove_file(old)?;
        }
    }
    clips.iter().try_for_each(|c| fs::copy(c, to.join(c.file_name().unwrap_or_default())).map(drop))
}

fn changed(path: &Path) -> Option<std::time::SystemTime> {
    fs::metadata(path).and_then(|m| m.modified()).ok()
}

fn unreal_name(folder: &Path) -> Option<PathBuf> {
    fs::read_dir(folder).ok()?.flatten().map(|e| e.path()).find(|p| p.extension().is_some_and(|e| e == "uproject"))
}

fn unreal_asset(id: &str) -> String {
    format!("SM_{}", id.replace('-', "_"))
}

/// The first value with this name, however deep it is.
fn within<'a>(value: &'a Value, name: &str) -> Option<&'a Value> {
    match value {
        Value::Object(map) => map.get(name).or_else(|| map.values().find_map(|v| within(v, name))),
        Value::Array(all) => all.iter().find_map(|v| within(v, name)),
        _ => None,
    }
}

/// Whether Unity is open behind the server, with the project the user chose.
fn unity_project(server: &mut Server, project: &str) -> Result<()> {
    let closed = "Servidor ligado, mas o Unity não. Abre o projeto e liga-o na janela MCP for Unity.";
    // Without an editor the server waits for one.
    let info = server.ask("resources/read", json!({"uri": "mcpforunity://project/info"}), 10).map_err(|_| closed)?;
    let text = info["contents"][0]["text"].as_str().unwrap_or_default();
    let info: Value = serde_json::from_str(text).unwrap_or_default();
    let open = within(&info, "projectRoot").and_then(Value::as_str).filter(|p| !p.is_empty());
    let open = open.ok_or(closed)?;
    let plain = |p: &str| p.replace('\\', "/").trim_end_matches('/').to_lowercase();
    if project.trim().is_empty() || plain(open) == plain(project.trim()) {
        Ok(())
    } else {
        Err(format!("O Unity tem aberto outro projeto: {open}"))
    }
}

/// Unreal's own server shows its tools in sets, and how to fill them in is read from their description.
fn unreal_import(server: &mut Server, file: &Path, asset: &str) -> Result<()> {
    let listed = server.ask("tools/list", json!({}), 20)?;
    let plain = |s: &str| s.to_lowercase().replace('_', "");
    let imports = |name: &str| plain(name).contains("staticmesh") && plain(name).ends_with("importfile");
    let direct = listed["tools"].as_array().into_iter().flatten().find(|t| t["name"].as_str().is_some_and(imports));
    if let Some(tool) = direct {
        let input = fill(&tool["inputSchema"], file, asset);
        return server.call(tool["name"].as_str().unwrap_or_default(), input).map(drop);
    }
    let schema = |name: &str| {
        let tool = listed["tools"].as_array().into_iter().flatten().find(|t| t["name"].as_str().is_some_and(|n| plain(n) == plain(name)));
        tool.map(|t| (t["name"].as_str().unwrap_or_default().to_owned(), t["inputSchema"]["properties"].as_object().cloned().unwrap_or_default()))
    };
    let missing = "O servidor não tem ferramenta para importar malhas. No Unreal, ativa o plugin All Toolsets.";
    let (call, call_fields) = schema("call_tool").ok_or(missing)?;
    let (describe, fields) = schema("describe_toolsets").or_else(|| schema("describe_toolset")).ok_or(missing)?;
    let sets = server.call("list_toolsets", json!({}))?;
    let set = sets.split(|c: char| !(c.is_alphanumeric() || c == '_' || c == '.')).find(|w| plain(w).contains("staticmesh")).ok_or(missing)?;

    let mut input = Map::new();
    for (name, kind) in &fields {
        if kind["type"] == "array" {
            input.insert(name.clone(), json!([set]));
        } else if kind["type"] == "boolean" {
            input.insert(name.clone(), json!(plain(name).contains("schema")));
        } else if plain(name).contains("name") || plain(name).contains("toolset") {
            input.insert(name.clone(), json!(set));
        }
    }
    let described: Value = serde_json::from_str(&server.call(&describe, input.into())?).map_err(|_| "Não percebi a descrição das ferramentas do Unreal.")?;
    let (tool, arguments) = import_tool(&described).ok_or(missing)?;
    let arguments = fill(arguments, file, asset);
    let split = call_fields.keys().any(|n| plain(n).contains("toolset"));
    let tool = tool.rsplit('.').next().unwrap_or(tool);
    let mut input = Map::new();
    for (name, kind) in &call_fields {
        let value = if kind["type"] == "object" {
            arguments.clone()
        } else if plain(name).contains("toolset") {
            json!(set)
        } else if plain(name).contains("name") || plain(name) == "tool" {
            if split { json!(tool) } else { json!(format!("{set}.{tool}")) }
        } else {
            continue;
        };
        input.insert(name.clone(), value);
    }
    server.call(&call, input.into()).map(drop)
}

/// The tool that imports a file, and the fields it takes.
fn import_tool(described: &Value) -> Option<(&str, &Value)> {
    match described {
        Value::Object(map) => {
            let name = map.get("name").and_then(Value::as_str).filter(|n| n.to_lowercase().replace('_', "").ends_with("importfile"));
            let schema = ["inputSchema", "input_schema", "parameters"].iter().find_map(|k| map.get(*k));
            name.zip(schema).or_else(|| map.values().find_map(import_tool))
        }
        Value::Array(all) => all.iter().find_map(import_tool),
        _ => None,
    }
}

fn fill(schema: &Value, file: &Path, asset: &str) -> Value {
    let mut input = Map::new();
    for name in schema["properties"].as_object().into_iter().flat_map(Map::keys) {
        let plain = name.to_lowercase().replace('_', "");
        let value = if plain.contains("replace") || plain.ends_with("save") {
            json!(true)
        } else if plain.contains("file") || plain.contains("source") {
            json!(file.to_string_lossy().replace('\\', "/"))
        } else if plain.contains("folder") || plain.contains("directory") {
            json!(format!("/Game/{FOLDER}"))
        } else if plain.contains("name") {
            json!(asset)
        } else if plain.contains("path") || plain.contains("package") {
            json!(format!("/Game/{FOLDER}/{asset}"))
        } else {
            continue;
        };
        input.insert(name.clone(), value);
    }
    input.into()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_model_only_goes_to_a_project_of_the_engine() {
        let root = std::env::temp_dir().join(format!("kinetics-engine-{}", crate::library::now()));
        fs::create_dir_all(&root).unwrap();
        fs::write(root.join("model.glb"), "glTF").unwrap();
        let with = Connection { project: root.to_string_lossy().into(), ..Default::default() };
        assert!(Engine::Godot.send(&with, &root, "cup-1", false).is_err());
        assert!(!root.join(FOLDER).exists());
        fs::write(root.join("project.godot"), "").unwrap();
        assert!(Engine::Godot.send(&with, &root, "cup-1", true).unwrap().contains("Copiado"));
        assert!(root.join(FOLDER).join("cup-1.glb").exists());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn the_import_tool_of_unreal_is_filled_in() {
        let described = json!([{"toolset": "a.StaticMeshTools", "tools": [{"name": "GetBounds", "inputSchema": {}}, {"name": "ImportFile", "inputSchema":
            {"properties": {"SourceFile": {}, "FolderPath": {}, "AssetName": {}, "bReplaceExisting": {}, "bSave": {}}}}]}]);
        let (name, schema) = import_tool(&described).unwrap();
        assert_eq!(name, "ImportFile");
        assert_eq!(fill(schema, Path::new("C:\\p\\a.fbx"), "SM_a"), json!({"SourceFile": "C:/p/a.fbx",
            "FolderPath": "/Game/Scalipic3DKinetics", "AssetName": "SM_a", "bReplaceExisting": true, "bSave": true}));
    }
}
