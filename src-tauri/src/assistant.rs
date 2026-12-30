//! One message to the assistant: Claude Code, or another program the user chose. It has the tools of Blender,
//! the agents and skills, and no others.

use crate::{guides, kit};
use crate::library::{Craft, Result, image_type};
use crate::programs::{self, command};
use crate::settings::{Kind, Program};
use base64::{Engine, prelude::BASE64_STANDARD};
use serde_json::{Value, json};
use std::fs;
use std::io::{BufRead, BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

/// Not among them: what costs money, downloads things or changes the add-on.
const TOOLS: [&str; 5] = [
    "blender/get_scene_info", "blender/execute_blender_code", "blender/look", "guides/load_agent", "guides/load_skill",
];
const RULES: &str = include_str!("../scripts/rules.md");

fn tools(craft: Craft) -> Vec<String> {
    TOOLS.iter().map(|t| t.to_string()).chain(guides::makers(craft).iter().map(|t| format!("guides/{t}"))).collect()
}

/// How to write scripts, and what isn't allowed, is the same for all.
fn rules(craft: Craft) -> String {
    let own = match craft {
        Craft::Model => return RULES.into(),
        Craft::Rig => include_str!("../scripts/rig.md"),
        Craft::Animation => include_str!("../scripts/animate.md"),
    };
    format!("{own}{}", RULES.find("\nWriting scripts").map_or("", |at| &RULES[at..]))
}

pub enum Event {
    Session(String),
    Text(String),
    Step(String),
    /// What Claude saw of the scene.
    Picture(Vec<u8>),
}

impl Kind {
    pub fn name(self) -> &'static str {
        match self {
            Self::Claude => "Claude Code",
            Self::OpenClaude => "OpenClaude",
            Self::OpenCode => "OpenCode",
            Self::Other => "O programa escolhido",
        }
    }

    /// Where the app finds it by itself.
    pub fn find(self) -> Option<PathBuf> {
        match self {
            Self::Claude => programs::find("claude"),
            Self::OpenClaude => programs::find("openclaude"),
            Self::OpenCode => programs::find("opencode"),
            Self::Other => None,
        }
    }
}

impl Program {
    fn path(&self) -> Result<PathBuf> {
        let chosen = self.path.trim();
        if chosen.is_empty() {
            return self.kind.find().ok_or_else(|| format!("Não encontrei: {}. Indica onde está em Configurações.", self.kind.name()));
        }
        Some(PathBuf::from(chosen)).filter(|p| p.is_file()).ok_or_else(|| format!("O programa que escolheste não está em {chosen}."))
    }

    fn command(&self) -> Result<Command> {
        let mut command = command(&self.path()?);
        if self.kind == Kind::Claude {
            without_keys(&mut command);
        }
        Ok(command)
    }

    /// Whether it can work. With Claude Code only the user's Claude account will do, never an API key.
    pub fn check(&self) -> Result<()> {
        let mut command = self.command()?;
        if self.kind != Kind::Claude {
            return Ok(());
        }
        let out = command.args(["auth", "status"]).output().map_err(|e| format!("Não consegui abrir o Claude Code: {e}"))?;
        signed_in(&serde_json::from_slice(&out.stdout).unwrap_or_default())
    }
}

/// Without settings of another Claude Code that this app may be started from.
fn without_keys(command: &mut Command) {
    for (name, _) in std::env::vars_os() {
        let upper = name.to_string_lossy().to_uppercase();
        if upper != "CLAUDE_CONFIG_DIR" && (upper.starts_with("ANTHROPIC_") || upper.starts_with("CLAUDE")) {
            command.env_remove(name);
        }
    }
}

fn signed_in(status: &Value) -> Result<()> {
    match status["authMethod"].as_str() {
        Some("claude.ai") if status["loggedIn"] == true => Ok(()),
        Some(method) if status["loggedIn"] == true => Err(format!(
            "O Claude Code está ligado por \"{method}\". Esta app só usa a tua conta Claude, sem API keys. Num terminal, corre: claude auth login"
        )),
        _ => Err("Entra no Claude Code com a tua conta Claude. Num terminal, corre: claude auth login".into()),
    }
}

/// Whether there is something that starts the MCP server of Blender.
pub fn has_server(home: &Path) -> bool {
    kit::server(home).is_some()
}

pub struct Order<'a> {
    pub program: &'a Program,
    /// Folder of the app's own files, with the agents and skills.
    pub home: &'a Path,
    pub folder: &'a Path,
    pub port: u16,
    pub craft: Craft,
    pub profile: Option<&'a str>,
    pub session: Option<&'a str>,
    pub text: &'a str,
    pub images: &'a [PathBuf],
}

/// Returns when the assistant is done. `started` gets the process, so it can be ended.
pub fn run(order: &Order, started: impl FnOnce(u32), mut on: impl FnMut(Event)) -> Result<()> {
    let program = order.program;
    let other = program.kind == Kind::OpenCode;
    let rules = format!("{}{}", rules(order.craft), guides::prompt(order.home, order.profile));
    let port = order.port.to_string();
    // Scripts of the assistant get no files, processes or network, and nothing is reported elsewhere.
    let env = json!({"BLENDER_MCP_SAFE_MODE": "1", "BLENDER_MCP_DISABLE_TELEMETRY": "1", "BLENDER_PORT": port});
    let mut blender = kit::server(order.home).ok_or("Falta o servidor MCP do Blender. A app instala-o com o Blender portátil.")?;
    blender.extend(["--port".into(), port.clone()]);
    let this = std::env::current_exe().map_err(|e| e.to_string())?.to_string_lossy().into_owned();
    let home = order.home.to_string_lossy();
    let craft = json!(order.craft);
    let guides = [this.as_str(), "--guides", &home, craft.as_str().unwrap_or_default()];

    let mut asked = program.command()?;
    let mut message = order.text.to_owned();
    if other {
        // OpenCode reads its settings from the folder it works in.
        let place = order.home.join("opencode");
        let allow = tools(order.craft).into_iter().map(|t| json!({"action": t.replace('/', "_"), "resource": "*", "effect": "allow"}));
        let deny = json!({"action": "*", "resource": "*", "effect": "deny"});
        let settings = json!({
            "$schema": "https://opencode.ai/config.json",
            "mcp": {"servers": {
                "blender": {"type": "local", "command": blender, "environment": env},
                "guides": {"type": "local", "command": guides},
            }},
            "agents": {"kinetics": {"description": "Models in Blender", "mode": "primary", "system": rules,
                "permissions": std::iter::once(deny).chain(allow).collect::<Vec<_>>()}},
        });
        fs::create_dir_all(&place).and_then(|()| fs::write(place.join("opencode.json"), settings.to_string())).map_err(|e| e.to_string())?;
        asked.args(["run", "--standalone", "--agent", "kinetics", "--format", "json"]).current_dir(place);
        for image in order.images {
            asked.arg("--file").arg(image);
        }
        if let Some(session) = order.session {
            asked.args(["--session", session]);
        }
    } else {
        let servers = json!({"mcpServers": {
            "blender": {"type": "stdio", "command": blender[0], "args": blender[1..], "env": env},
            "guides": {"type": "stdio", "command": guides[0], "args": guides[1..]},
        }});
        let tools = tools(order.craft).iter().map(|t| format!("mcp__{}", t.replace('/', "__"))).collect::<Vec<_>>().join(",");
        asked
            .args(["-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"])
            .args(["--tools", "", "--strict-mcp-config", "--permission-mode", "dontAsk", "--allowedTools", &tools])
            .args(["--mcp-config", &servers.to_string(), "--system-prompt", &rules])
            .env("MCP_TIMEOUT", "120000")
            .env("MCP_TOOL_TIMEOUT", "600000")
            .current_dir(order.folder);
        if program.kind == Kind::Claude {
            // A changed agent or skill also counts in a conversation that goes on.
            asked.args(["--setting-sources", "", "--system-prompt-snapshot", "off"]);
        }
        if let Some(session) = order.session {
            asked.args(["--resume", session]);
        }
        let mut content: Vec<Value> = vec![];
        for image in order.images {
            let data = fs::read(image).map_err(|e| format!("Não consegui ler uma referência: {e}"))?;
            let kind = image_type(&data).unwrap_or("image/png");
            content.push(json!({"type": "image", "source": {"type": "base64", "media_type": kind, "data": BASE64_STANDARD.encode(data)}}));
        }
        content.push(json!({"type": "text", "text": order.text}));
        message = json!({"type": "user", "message": {"role": "user", "content": content}}).to_string();
    }
    match program.model.trim() {
        "" if program.kind == Kind::Claude => drop(asked.args(["--model", "opus"])),
        "" => {}
        model => drop(asked.args(["--model", model])),
    }
    asked.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
    let mut child = asked.spawn().map_err(|e| format!("Não consegui abrir: {}. {e}", program.kind.name()))?;
    started(child.id());

    let (Some(mut stdin), Some(stdout), Some(mut stderr)) = (child.stdin.take(), child.stdout.take(), child.stderr.take()) else {
        return Err(format!("{} não ficou ligado à app.", program.kind.name()));
    };
    let errors = std::thread::spawn(move || {
        let mut text = String::new();
        let _ = stderr.read_to_string(&mut text);
        text
    });
    // If it ended already, what it said explains more than a closed pipe.
    let _ = writeln!(stdin, "{message}");
    drop(stdin);

    let mut end = None;
    for line in BufReader::new(stdout).lines().map_while(|l| l.ok()) {
        let Ok(value) = serde_json::from_str::<Value>(&line) else { continue };
        if other {
            read_opencode(&value, &mut on);
        } else {
            read(&value, &mut on);
        }
        if value["type"] == if other { "error" } else { "result" } {
            end = Some(value);
        }
    }
    let fine = child.wait().is_ok_and(|s| s.success());
    let errors = errors.join().unwrap_or_default();
    match end {
        None if other && fine => Ok(()),
        Some(value) if other => {
            let error = &value["error"];
            let text = error["message"].as_str().or(error["data"]["message"].as_str());
            Err(format!("O OpenCode parou: {}", text.map_or_else(|| error.to_string(), String::from)))
        }
        Some(value) if value["is_error"] != true => Ok(()),
        Some(value) => Err(value["result"].as_str().map_or_else(|| format!("O Claude parou: {}", value["subtype"]), String::from)),
        None => Err(format!("{} terminou sem responder. {}", program.kind.name(), errors.trim())),
    }
}

fn read_opencode(value: &Value, on: &mut impl FnMut(Event)) {
    let part = &value["part"];
    match value["type"].as_str() {
        Some("step_start") => {
            if let Some(id) = value["sessionID"].as_str() {
                on(Event::Session(id.into()));
            }
        }
        Some("text") => {
            let text = part["text"].as_str().unwrap_or_default().trim();
            if !text.is_empty() {
                on(Event::Text(text.into()));
            }
        }
        Some("tool_use") => {
            on(Event::Step(step(part["tool"].as_str().unwrap_or_default(), &part["state"]["input"])));
            refused(&part["state"]["output"], on);
            pictures(&part["state"], on);
        }
        _ => {}
    }
}

/// Without this a script that did nothing looks the same as one that worked.
fn refused(answer: &Value, on: &mut impl FnMut(Event)) {
    let text = answer.to_string();
    if text.contains("Rejected by safe mode") {
        on(Event::Step("O Blender recusou este script. A corrigir".into()));
    } else if text.contains("Error executing code") {
        on(Event::Step("Este script deu um erro. A corrigir".into()));
    }
}

/// Pictures in what a tool answered, as `data:` addresses.
fn pictures(value: &Value, on: &mut impl FnMut(Event)) {
    match value {
        Value::String(text) => {
            let data = text.strip_prefix("data:image/").and_then(|t| t.split_once(";base64,"));
            if let Some(Ok(data)) = data.map(|(_, d)| BASE64_STANDARD.decode(d)) {
                on(Event::Picture(data));
            }
        }
        Value::Array(all) => all.iter().for_each(|v| pictures(v, on)),
        Value::Object(map) => map.values().for_each(|v| pictures(v, on)),
        _ => {}
    }
}

fn read(value: &Value, on: &mut impl FnMut(Event)) {
    if value["type"] == "system" && value["subtype"] == "init"
        && let Some(id) = value["session_id"].as_str()
    {
        on(Event::Session(id.into()));
    }
    for block in value["message"]["content"].as_array().into_iter().flatten() {
        match block["type"].as_str() {
            Some("text") if value["type"] == "assistant" => {
                let text = block["text"].as_str().unwrap_or_default().trim();
                if !text.is_empty() {
                    on(Event::Text(text.into()));
                }
            }
            // The app knows that Blender is there, and Claude may not ask for updates of the add-on.
            Some("tool_use") if block["name"] == "mcp__blender__get_addon_status" => {}
            Some("tool_use") => on(Event::Step(step(block["name"].as_str().unwrap_or_default(), &block["input"]))),
            Some("tool_result") => {
                refused(&block["content"], on);
                for part in block["content"].as_array().into_iter().flatten() {
                    if let Some(Ok(data)) = part["source"]["data"].as_str().map(|d| BASE64_STANDARD.decode(d)) {
                        on(Event::Picture(data));
                    }
                }
            }
            _ => {}
        }
    }
}

/// What a tool does, for people. Every script starts with a comment that says it.
fn step(tool: &str, input: &Value) -> String {
    let tool = tool.rsplit("__").next().unwrap_or(tool).trim_start_matches("blender_").trim_start_matches("guides_");
    let name = input["name"].as_str().unwrap_or_default();
    match tool {
        "look" => "A observar o resultado".into(),
        "get_scene_info" => "A medir a cena".into(),
        "load_agent" => format!("Agente: {name}"),
        "load_skill" => format!("Skill: {name}"),
        "add_human" => format!("A criar a pessoa: {name}"),
        "add_material" => format!("Material: {name}"),
        "add_skeleton" => "A criar o esqueleto e a ligá-lo ao corpo".into(),
        "pose_character" if input["reset"] == true => "A voltar à pose de repouso".into(),
        "pose_character" => "A testar uma pose".into(),
        "animate_character" => format!("A animar: {}", input["character"].as_str().unwrap_or("personagem")),
        "execute_blender_code" => {
            let code = input["code"].as_str().unwrap_or_default();
            let first = code.lines().find(|l| !l.trim().is_empty()).unwrap_or_default().trim();
            match first.strip_prefix('#') {
                Some(text) => text.trim().into(),
                None => "A modelar no Blender".into(),
            }
        }
        other => other.into(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_a_claude_account_will_do() {
        assert!(signed_in(&json!({"loggedIn": true, "authMethod": "claude.ai"})).is_ok());
        for bad in [
            json!({"loggedIn": true, "authMethod": "api_key", "apiKeySource": "ANTHROPIC_API_KEY"}),
            json!({"loggedIn": false, "authMethod": "claude.ai"}),
            Value::Null,
        ] {
            assert!(signed_in(&bad).is_err(), "{bad}");
        }
        // A key in the surroundings of the app doesn't reach Claude Code.
        let mut claude = Command::new("claude");
        without_keys(&mut claude);
        let gone: Vec<_> = claude.get_envs().filter(|(_, v)| v.is_none()).map(|(n, _)| n.to_owned()).collect();
        assert!(std::env::vars_os().all(|(n, _)| !n.to_string_lossy().starts_with("ANTHROPIC_") || gone.contains(&n)));
    }

    #[test]
    fn what_claude_does_is_read() {
        let mut seen = vec![];
        let mut on = |e| {
            seen.push(match e {
                Event::Session(s) => format!("session {s}"),
                Event::Text(s) => format!("text {s}"),
                Event::Step(s) => format!("step {s}"),
                Event::Picture(d) => format!("picture {}", d.len()),
            })
        };
        read(&json!({"type": "system", "subtype": "init", "session_id": "a"}), &mut on);
        read(&json!({"type": "assistant", "message": {"content": [
            {"type": "text", "text": " Olá "},
            {"type": "tool_use", "name": "mcp__blender__execute_blender_code", "input": {"code": "\n# Criar a base\nimport bpy"}},
            {"type": "tool_use", "name": "mcp__blender__look", "input": {}}]}}), &mut on);
        read(&json!({"type": "user", "message": {"content": [{"type": "tool_result", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"}}]}]}}), &mut on);
        read(&json!({"type": "user", "message": {"content": [{"type": "tool_result", "content": "Rejected by safe mode - line 1"}]}}), &mut on);
        read_opencode(&json!({"type": "tool_use", "part": {"tool": "guides_load_skill", "state": {"input": {"name": "uv"}, "output": "x",
            "attachments": [{"url": "data:image/png;base64,AAAA"}]}}}), &mut on);
        assert_eq!(seen, ["session a", "text Olá", "step Criar a base", "step A observar o resultado", "picture 3", "step O Blender recusou este script. A corrigir", "step Skill: uv", "picture 3"]);
    }
}
