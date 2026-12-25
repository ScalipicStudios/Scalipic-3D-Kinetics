//! Enough of an MCP client to see whether a server is there and to use its tools.

use crate::library::Result;
use crate::programs;
use serde_json::{Value, json};
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Stdio};
use std::sync::mpsc::{Receiver, channel};
use std::time::{Duration, Instant};

enum Link {
    Address { url: String, session: Option<String> },
    Program { child: Child, stdin: ChildStdin, lines: Receiver<String> },
}

pub struct Server {
    link: Link,
    next: u64,
}

impl Drop for Server {
    fn drop(&mut self) {
        if let Link::Program { child, .. } = &mut self.link {
            programs::kill(child.id());
            let _ = child.wait();
        }
    }
}

/// Words of a command, with quotes around those that hold spaces.
fn words(line: &str) -> Vec<String> {
    let (mut all, mut word, mut quoted) = (vec![], String::new(), false);
    for c in line.chars() {
        match c {
            '"' => quoted = !quoted,
            ' ' if !quoted => all.push(std::mem::take(&mut word)),
            c => word.push(c),
        }
    }
    all.push(word);
    all.retain(|w| !w.is_empty());
    all
}

impl Server {
    pub fn open(server: &str) -> Result<Self> {
        let server = server.trim();
        let (link, seconds) = if server.starts_with("http://") {
            (Link::Address { url: server.into(), session: None }, 6)
        } else if server.contains("://") {
            return Err("O endereço tem de começar por http://".into());
        } else {
            let words = words(server);
            let name = words.first().ok_or("Falta o endereço ou o comando do servidor MCP.")?;
            let path = Some(PathBuf::from(name)).filter(|p| p.is_file()).or_else(|| programs::find(name));
            let path = path.ok_or_else(|| format!("Não encontrei o programa \"{name}\"."))?;
            let mut command = programs::command(&path);
            command.args(&words[1..]).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
            let mut child = command.spawn().map_err(|e| format!("Não consegui abrir o servidor MCP: {e}"))?;
            let (Some(stdin), Some(stdout)) = (child.stdin.take(), child.stdout.take()) else {
                return Err("O servidor MCP não ficou ligado à app.".into());
            };
            let (send, lines) = channel();
            std::thread::spawn(move || BufReader::new(stdout).lines().map_while(|l| l.ok()).try_for_each(|l| send.send(l)));
            // npx may have to fetch it first.
            (Link::Program { child, stdin, lines }, 60)
        };
        let mut open = Self { link, next: 0 };
        let hello = json!({"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "scalipic-3d-kinetics", "version": env!("CARGO_PKG_VERSION")}});
        open.ask("initialize", hello, seconds)?;
        open.send(&json!({"jsonrpc": "2.0", "method": "notifications/initialized"}), None, 6)?;
        Ok(open)
    }

    pub fn tools(&mut self) -> Result<Vec<String>> {
        let (mut names, mut cursor) = (vec![], Value::Null);
        loop {
            let input = if cursor.is_null() { json!({}) } else { json!({"cursor": cursor}) };
            let page = self.ask("tools/list", input, 20)?;
            names.extend(page["tools"].as_array().into_iter().flatten().filter_map(|t| t["name"].as_str().map(String::from)));
            cursor = page["nextCursor"].clone();
            if cursor.is_null() || names.len() > 5000 {
                return Ok(names);
            }
        }
    }

    /// The text a tool answered with.
    pub fn call(&mut self, tool: &str, input: Value) -> Result<String> {
        let result = self.ask("tools/call", json!({"name": tool, "arguments": input}), 180)?;
        let parts = result["content"].as_array().into_iter().flatten().filter_map(|p| p["text"].as_str());
        let text = parts.collect::<Vec<_>>().join("\n");
        if result["isError"] == true { Err(text) } else { Ok(text) }
    }

    pub fn ask(&mut self, method: &str, params: Value, seconds: u64) -> Result<Value> {
        self.next += 1;
        let id = self.next;
        let answer = self.send(&json!({"jsonrpc": "2.0", "id": id, "method": method, "params": params}), Some(id), seconds)?;
        match answer.get("error") {
            Some(e) => Err(e["message"].as_str().map_or_else(|| e.to_string(), String::from)),
            None => Ok(answer["result"].clone()),
        }
    }

    fn send(&mut self, message: &Value, id: Option<u64>, seconds: u64) -> Result<Value> {
        let ours = |line: &str| serde_json::from_str::<Value>(line).ok().filter(|v| v["id"].as_u64() == id && v.get("method").is_none());
        match &mut self.link {
            Link::Address { url, session } => {
                let agent = ureq::Agent::new_with_config(
                    ureq::Agent::config_builder().timeout_global(Some(Duration::from_secs(seconds))).http_status_as_error(false).build(),
                );
                let mut post = agent.post(url.as_str()).header("Content-Type", "application/json").header("Accept", "application/json, text/event-stream");
                if let Some(session) = session {
                    post = post.header("Mcp-Session-Id", session.as_str()).header("MCP-Protocol-Version", "2025-06-18");
                }
                let mut answer = post.send(message.to_string()).map_err(|e| match e {
                    ureq::Error::Timeout(_) => "O servidor não respondeu a tempo.",
                    _ => "Ninguém responde neste endereço.",
                })?;
                if let Some(given) = answer.headers().get("mcp-session-id").and_then(|h| h.to_str().ok()) {
                    *session = Some(given.into());
                }
                let status = answer.status();
                let text = answer.body_mut().read_to_string().map_err(|e| e.to_string())?;
                if id.is_none() {
                    return Ok(Value::Null);
                }
                // Either the message itself, or events that hold it.
                let found = ours(&text).or_else(|| text.lines().filter_map(|l| l.strip_prefix("data:")).find_map(|l| ours(l.trim())));
                found.ok_or_else(|| format!("O que está neste endereço não é um servidor MCP ({status})."))
            }
            Link::Program { stdin, lines, .. } => {
                writeln!(stdin, "{message}").and_then(|()| stdin.flush()).map_err(|_| "O servidor MCP fechou.")?;
                let end = Instant::now() + Duration::from_secs(seconds);
                while id.is_some() {
                    let line = lines.recv_timeout(end.saturating_duration_since(Instant::now())).map_err(|_| "O servidor MCP não respondeu.")?;
                    if let Some(answer) = ours(&line) {
                        return Ok(answer);
                    }
                }
                Ok(Value::Null)
            }
        }
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn commands_are_split_into_words() {
        assert_eq!(super::words(r#""C:\my tools\a.exe" -y  "b c""#), [r"C:\my tools\a.exe", "-y", "b c"]);
    }
}
