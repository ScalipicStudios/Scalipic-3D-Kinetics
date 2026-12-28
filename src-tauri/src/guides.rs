//! Agents, skills and profiles: texts the user can change, and that Claude works by.
//! This program is also the MCP server that hands them out (`--guides <folder>`), so any assistant can read them.

use crate::library::Result;
use include_dir::{Dir, include_dir};
use serde::Serialize;
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fs;
use std::io::{BufRead, Write};
use std::path::{Path, PathBuf};

static DEFAULTS: Dir = include_dir!("$CARGO_MANIFEST_DIR/defaults");

#[derive(Serialize)]
pub struct Guide {
    pub name: String,
    /// How profiles are called on the screen.
    pub title: String,
    pub description: String,
    /// Shown with light in steps, as if drawn.
    pub toon: bool,
    /// Came with the app, so it can be put back as it was.
    pub original: bool,
}

/// The bodies that `add_human` starts from.
static PEOPLE: &[u8] = include_bytes!("../people/people.blend");

/// Puts the ones of the app in place. A new version of the app also brings new versions of them, but what the user
/// changed or deleted stays as they left it.
pub fn install(home: &Path) -> Result<()> {
    let note = home.join("defaults.json");
    // Before 0.4 nothing was noted. What came with the app until then is in this list.
    let known = fs::read_to_string(&note).unwrap_or_else(|_| include_str!("guides_0.3.json").into());
    let known: BTreeMap<String, String> = serde_json::from_str(&known).unwrap_or_default();
    let mut now = BTreeMap::new();
    for kind in ["agents", "skills", "profiles"] {
        let first = !home.join(kind).exists();
        fs::create_dir_all(home.join(kind)).map_err(|e| e.to_string())?;
        for file in all_files(DEFAULTS.get_dir(kind).ok_or("Faltam ficheiros na app.")?) {
            let (path, place) = (slashes(file.path()), home.join(file.path()));
            let untouched = match fs::read(&place) {
                Ok(have) => known.get(&path) == Some(&mark(&have)),
                Err(_) => first || !known.contains_key(&path),
            };
            if untouched {
                place.parent().map_or(Ok(()), fs::create_dir_all).and_then(|()| fs::write(&place, file.contents())).map_err(|e| e.to_string())?;
            }
            now.insert(path, mark(file.contents()));
        }
    }
    let people = home.join("people.blend");
    if fs::metadata(&people).map_or(0, |m| m.len()) != PEOPLE.len() as u64 {
        fs::write(people, PEOPLE).map_err(|e| e.to_string())?;
    }
    fs::write(note, json!(now).to_string()).map_err(|e| e.to_string())
}

fn all_files<'a>(dir: &'a Dir<'a>) -> Vec<&'a include_dir::File<'a>> {
    dir.files().chain(dir.dirs().flat_map(all_files)).collect()
}

/// The same for a text whether its lines end as in Windows or not.
fn mark(contents: &[u8]) -> String {
    let plain: Vec<u8> = contents.iter().copied().filter(|b| *b != b'\r').collect();
    format!("{:x}", Sha256::digest(plain))
}

fn put(home: &Path, entry: &include_dir::DirEntry) -> Result<()> {
    let place = home.join(entry.path());
    match entry {
        include_dir::DirEntry::File(file) => fs::write(place, file.contents()).map_err(|e| e.to_string()),
        include_dir::DirEntry::Dir(dir) => {
            fs::create_dir_all(place).map_err(|e| e.to_string())?;
            dir.entries().iter().try_for_each(|e| put(home, e))
        }
    }
}

/// The path within the folder of the app. Names are never paths.
fn place(kind: &str, name: &str) -> Result<PathBuf> {
    let fine = !name.is_empty() && name.len() <= 60 && name.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-');
    match kind {
        _ if !fine => Err("O nome só pode ter letras minúsculas sem acentos, números e hífenes.".into()),
        "agents" | "profiles" => Ok(Path::new(kind).join(format!("{name}.md"))),
        "skills" => Ok(Path::new("skills").join(name)),
        _ => Err("Isto não existe.".into()),
    }
}

fn text_file(home: &Path, kind: &str, name: &str) -> Result<PathBuf> {
    let path = home.join(place(kind, name)?);
    Ok(if kind == "skills" { path.join("SKILL.md") } else { path })
}

pub fn read(home: &Path, kind: &str, name: &str) -> Result<String> {
    fs::read_to_string(text_file(home, kind, name)?).map_err(|_| format!("Não existe \"{name}\"."))
}

pub fn save(home: &Path, kind: &str, name: &str, text: &str) -> Result<()> {
    let file = text_file(home, kind, name)?;
    if description(text).is_empty() {
        return Err("Falta a descrição no início do texto. É por ela que o Claude sabe quando usar isto.".into());
    }
    file.parent().map_or(Ok(()), fs::create_dir_all).and_then(|()| fs::write(file, text)).map_err(|e| format!("Não consegui guardar: {e}"))
}

pub fn delete(home: &Path, kind: &str, name: &str) -> Result<()> {
    trash::delete(home.join(place(kind, name)?)).map_err(|e| format!("Não consegui mover para a Reciclagem: {e}"))
}

/// As it came with the app. What was there goes to the Recycle Bin.
pub fn restore(home: &Path, kind: &str, name: &str) -> Result<()> {
    let path = place(kind, name)?;
    let entry = DEFAULTS.get_entry(slashes(&path)).ok_or("Isto não veio com a app.")?;
    if home.join(&path).exists() {
        delete(home, kind, name)?;
    }
    put(home, entry)
}

fn slashes(path: &Path) -> String {
    path.to_string_lossy().replace('\\', "/")
}

pub fn list(home: &Path, kind: &str) -> Vec<Guide> {
    let entries = fs::read_dir(home.join(kind)).into_iter().flatten().flatten();
    let mut all: Vec<_> = entries
        .filter_map(|e| {
            let file = e.file_name().into_string().ok()?;
            let name = if kind != "skills" { file.strip_suffix(".md")?.to_owned() } else { file };
            let text = read(home, kind, &name).ok()?;
            let original = DEFAULTS.get_entry(slashes(&place(kind, &name).ok()?)).is_some();
            Some(Guide { title: field(&text, "title"), description: description(&text), toon: field(&text, "shading") == "toon", original, name })
        })
        .collect();
    all.sort_by(|a, b| a.name.cmp(&b.name));
    all
}

fn description(text: &str) -> String {
    field(text, "description")
}

/// From the lines between `---` at the start, also if it goes on over several.
fn field(text: &str, name: &str) -> String {
    let mut lines = text.lines().skip_while(|l| l.trim().is_empty());
    if lines.next().map(str::trim) != Some("---") {
        return String::new();
    }
    let value = |l: &str| l.strip_prefix(name).and_then(|l| l.strip_prefix(':')).map(|l| l.trim().to_owned());
    let mut lines = lines.take_while(|l| l.trim() != "---").skip_while(|l| value(l).is_none());
    let first = lines.next().and_then(value).unwrap_or_default();
    let more = lines.take_while(|l| l.starts_with([' ', '\t'])).map(str::trim);
    let all: Vec<_> = std::iter::once(first.trim_start_matches(['>', '|', '-'])).chain(more).filter(|l| !l.is_empty()).collect();
    all.join(" ").trim_matches('"').into()
}

/// What `finish.py` does besides, for a profile: its picture in steps of light, an STL, and how large its images get.
pub fn extras(home: &Path, profile: Option<&str>) -> Value {
    let text = profile.and_then(|p| read(home, "profiles", p).ok()).unwrap_or_default();
    json!({"toon": field(&text, "shading") == "toon", "print": field(&text, "export") == "stl", "textures": field(&text, "textures").parse().unwrap_or(2048)})
}

/// What Claude is told about them. All of them belong to every session: the user doesn't pick.
pub fn prompt(home: &Path, profile: Option<&str>) -> String {
    let index = |kind| list(home, kind).iter().map(|g| format!("- {}: {}", g.name, g.description)).collect::<Vec<_>>().join("\n");
    let (agents, skills) = (index("agents"), index("skills"));
    let mut text = String::new();
    if !agents.is_empty() {
        text += &format!("\n\nAgents\nThey are your team, and all of them work on every model. You play each in turn, as the work gets to its stage: direction and references first, then the artists whose field the model touches, then topology, materials and technical quality, and the final inspection last. Load each with load_agent when its stage begins and work as it says. Leave one out only if the model has nothing at all of its field.\n{agents}");
    }
    if !skills.is_empty() {
        text += &format!("\n\nSkills\nThe same goes for skills: load each with load_skill when the work gets to what it covers, also when no agent names it. A skill can come with files, which load_skill also returns.\n{skills}");
    }
    if !text.is_empty() {
        text += "\n\nAgents and skills are written for a whole studio. Take the craft from them: proportions, construction, topology, materials, checks. Here you do all the parts yourself and in one go, so don't wait for approvals, and skip versioned saves, reports and documents they mention but you can't open. Where they and the rules above disagree, the rules above win.";
    }
    if let Some(profile) = profile.and_then(|p| read(home, "profiles", p).ok()) {
        text += &format!("\n\nProfile\nThe user chose this look and purpose for the model. It decides what the whole team aims for. Where it disagrees with an agent, a skill or the rules about the result, the profile wins; what the user writes wins over all.\n\n<profile>\n{profile}\n</profile>");
    }
    text
}

/// The tools that build something in the Blender of the app, with its own scripts.
fn build(home: &Path, tool: &str, input: &Value) -> Result<String> {
    let script = if tool == "add_human" { include_str!("../scripts/human.py") } else { include_str!("../scripts/surfaces.py") };
    let blender = crate::blender::Blender::again(home).ok_or("Blender isn't open.")?;
    let said = blender.make(script, input, &home.join("people.blend"))?;
    said.lines().find_map(|l| l.strip_prefix("KINETICS ")).map(Into::into).ok_or_else(|| "Blender didn't say what it made.".into())
}

fn load(home: &Path, tool: &str, input: &Value) -> Result<String> {
    let name = input["name"].as_str().unwrap_or_default();
    let kind = if tool == "load_agent" { "agents" } else { "skills" };
    if !list(home, kind).iter().any(|g| g.name == name) {
        return Err(format!("There is no \"{name}\" in {kind}."));
    }
    if kind == "agents" {
        return read(home, kind, name);
    }
    let folder = home.join(place(kind, name)?);
    let files = files(&folder, "");
    match input["file"].as_str().filter(|f| !f.is_empty()) {
        // Only what was listed, so a name never leads elsewhere.
        Some(file) if files.iter().any(|f| f == file) => fs::read_to_string(folder.join(file)).map_err(|e| e.to_string()),
        Some(file) => Err(format!("There is no file \"{file}\". There is: {}", files.join(", "))),
        None => Ok(format!("{}\n\nFiles of this skill: {}", read(home, kind, name)?, files.join(", "))),
    }
}

fn files(folder: &Path, before: &str) -> Vec<String> {
    let mut all = vec![];
    for entry in fs::read_dir(folder).into_iter().flatten().flatten() {
        let name = format!("{before}{}", entry.file_name().to_string_lossy());
        match entry.file_type() {
            Ok(t) if t.is_dir() => all.extend(files(&entry.path(), &format!("{name}/"))),
            Ok(t) if t.is_file() && name != "SKILL.md" => all.push(name),
            _ => {}
        }
    }
    all
}

/// The MCP server: one JSON message per line, until the other side closes.
pub fn serve(home: &Path) {
    let mut out = std::io::stdout().lock();
    for line in std::io::stdin().lock().lines().map_while(|l| l.ok()) {
        if let Some(answer) = serde_json::from_str(&line).ok().and_then(|m| answer(home, &m))
            && writeln!(out, "{answer}").and_then(|()| out.flush()).is_err()
        {
            return;
        }
    }
}

const HUMAN: &str = "Puts a finished realistic person in the scene: real anatomy with face, ears, hands, fingers and nails, skin with pores, eyes, brows, lashes, hair and clothes that fit. \
Stands on the ground at the origin in an A-pose, front towards -Y. Always start people from this, never model a body, face or hands yourself. \
It answers with the names of the objects, the width and depth of the body at several heights to fit equipment to, and those objects can be used as a base for more clothes. Calling it again with the same `name` replaces that person and keeps what you added to it, so correct a face that way.";
const MATERIAL: &str = "Gives objects a realistic layered material: variation, worn edges, scratches, dirt in the corners, relief, all in real size. The app turns it into textures for the export. \
Calling it again with the same `name` replaces that material everywhere.";

fn human() -> Value {
    let part = |text: &str| json!({"type": "number", "minimum": -1, "maximum": 1, "description": text});
    json!({"type": "object", "properties": {
        "name": {"type": "string", "description": "English, starts all object names"},
        "sex": {"type": "string", "enum": ["male", "female"]},
        "height": {"type": "number", "description": "Metres"},
        "skin": {"type": "number", "minimum": 0, "maximum": 1, "description": "0 very light, 0.5 olive to brown, 1 very dark"},
        "eyes": {"type": "string", "description": "brown, dark, hazel, green, blue, grey or #rrggbb"},
        "hair": {"type": "string", "enum": ["none", "buzz", "short", "medium", "long"]},
        "hair_color": {"type": "string", "description": "black, dark brown, brown, light brown, blond, red, grey, white or #rrggbb"},
        "hair_direction": {"type": "string", "enum": ["forward", "back", "left", "right", "part"]},
        "hair_length": {"type": "number", "description": "Metres, instead of the usual length of the style"},
        "hair_messy": {"type": "number", "minimum": 0, "maximum": 1},
        "beard": {"type": "number", "minimum": 0, "maximum": 1, "description": "Stubble, 0 is shaved"},
        "shape": {"type": "object", "description": "Face and build, each from -1 to 1, 0 is average. Use several, so that people differ.", "additionalProperties": false, "properties": {
            "Jaw width": part("narrow to wide"), "Chin length": part("short to long"), "Chin forward": part("receding to strong"),
            "Cheekbones": part("flat to marked"), "Cheeks full": part("hollow to round"), "Nose width": part("narrow to wide"),
            "Nose length": part("short to long"), "Nose size": part("small to large"), "Nose bridge": part("low to high"),
            "Lips full": part("thin to full"), "Mouth width": part("narrow to wide"), "Brow heavy": part("light to heavy"),
            "Eyes open": part("half closed to wide open, relaxed is -0.4"), "Forehead high": part("low to high"), "Ears out": part("close to standing out"),
            "Neck thick": part("slender to thick"), "Shoulders wide": part("narrow to wide"), "Weight": part("lean to heavy"),
        }},
        "clothes": {"type": "array", "description": "Without it only underwear. They come finished at the neck and the feet: a tshirt with a knitted band, a shirt with a folded collar and buttons, a jacket with a stand-up collar and a zip, shoes and boots with sole, heel and laces. Equipment, belts, armour, coats and dresses are yours to model over it.", "items": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": ["underwear", "sports_top", "tank_top", "tshirt", "shirt", "jacket", "trousers", "shorts", "socks", "shoes", "boots", "gloves"]},
            "color": {"type": "string", "description": "#rrggbb"},
            "surface": {"type": "string", "description": "fabric or leather, or another surface of add_material"},
            "loose": {"type": "number", "minimum": 0.5, "maximum": 3, "description": "1 is a usual fit"},
            "wear": {"type": "number", "minimum": 0, "maximum": 1}, "dirt": {"type": "number", "minimum": 0, "maximum": 1},
            "laces": {"type": "boolean", "description": "Shoes and boots have eyelets and tied laces, false for a plain slip-on"},
            "laces_color": {"type": "string", "description": "#rrggbb"},
        }, "required": ["kind"]}},
    }, "required": ["name", "sex"]})
}

fn material() -> Value {
    json!({"type": "object", "properties": {
        "objects": {"type": "array", "items": {"type": "string"}, "minItems": 1, "description": "Names of the objects that get it"},
        "name": {"type": "string", "description": "English name of the material, for example Paint_Green"},
        "surface": {"type": "string", "enum": ["metal", "painted_metal", "plastic", "rubber", "wood", "fabric", "leather", "stone", "concrete", "ground", "ceramic", "glass"]},
        "color": {"type": "string", "description": "#rrggbb of the clean surface"},
        "wear": {"type": "number", "minimum": 0, "maximum": 1, "description": "Edges and scratches, usually 0.35"},
        "dirt": {"type": "number", "minimum": 0, "maximum": 1, "description": "Corners and stains, rust on metal, usually 0.35"},
        "roughness": {"type": "number", "minimum": 0, "maximum": 1, "description": "Average, instead of the usual one"},
        "scale": {"type": "number", "description": "Size of the pattern, 1 is real size"},
        "grain": {"type": "string", "enum": ["x", "y", "z"], "description": "World axis that wood grain and brushed metal run along"},
        "slot": {"type": "integer", "minimum": 0, "description": "Only this material slot, to use several on one object"},
    }, "required": ["objects", "name", "surface"]})
}

fn answer(home: &Path, message: &Value) -> Option<Value> {
    let id = message.get("id")?;
    let name = json!({"type": "string", "description": "Name from the list"});
    let result = match message["method"].as_str()? {
        "initialize" => json!({
            "protocolVersion": message["params"]["protocolVersion"],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "kinetics-guides", "version": env!("CARGO_PKG_VERSION")},
        }),
        "ping" => json!({}),
        "tools/list" => json!({"tools": [
            {"name": "load_agent", "description": "The text of an agent: how to work on a kind of model.", "annotations": {"readOnlyHint": true},
             "inputSchema": {"type": "object", "properties": {"name": name}, "required": ["name"]}},
            {"name": "load_skill", "description": "The text of a skill, or one of its files.", "annotations": {"readOnlyHint": true},
             "inputSchema": {"type": "object", "properties": {"name": name, "file": {"type": "string", "description": "A file of the skill, if not its text"}}, "required": ["name"]}},
            {"name": "add_human", "description": HUMAN, "inputSchema": human()},
            {"name": "add_material", "description": MATERIAL, "inputSchema": material()},
        ]}),
        "tools/call" => {
            let params = &message["params"];
            let tool = params["name"].as_str().unwrap_or_default();
            let work = if tool.starts_with("add_") { build } else { load };
            let done = work(home, tool, &params["arguments"]);
            json!({"isError": done.is_err(), "content": [{"type": "text", "text": done.unwrap_or_else(|e| e)}]})
        }
        _ => return Some(json!({"jsonrpc": "2.0", "id": id, "error": {"code": -32601, "message": "Unknown method"}})),
    };
    Some(json!({"jsonrpc": "2.0", "id": id, "result": result}))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn guides_are_installed_changed_and_handed_out() {
        let home = std::env::temp_dir().join(format!("kinetics-guides-{}", crate::library::now()));
        install(&home).unwrap();
        assert_eq!((list(&home, "agents").len(), list(&home, "skills").len()), (8, 11));
        assert!(list(&home, "agents").iter().chain(&list(&home, "skills")).all(|g| !g.description.is_empty() && g.original));

        assert!(save(&home, "agents", "a/../b", "---\ndescription: x\n---").is_err());
        assert!(save(&home, "agents", "mine", "no description").is_err());
        save(&home, "agents", "mine", "---\nname: mine\ndescription: >\n  Toys and\n  games\n---\nBe playful").unwrap();
        assert!(prompt(&home, None).contains("- mine: Toys and games"));
        // Nothing is left out of a session.
        assert!(list(&home, "agents").iter().chain(&list(&home, "skills")).all(|g| prompt(&home, None).contains(&format!("- {}: ", g.name))));

        let call = |tool: &str, input: Value| {
            let said = answer(&home, &json!({"id": 1, "method": "tools/call", "params": {"name": tool, "arguments": input}})).unwrap();
            (said["result"]["isError"] == false, said["result"]["content"][0]["text"].as_str().unwrap().to_owned())
        };
        assert!(call("load_skill", json!({"name": "quality-control"})).1.contains("scripts/validate_asset.py"));
        assert!(call("load_skill", json!({"name": "quality-control", "file": "scripts/validate_asset.py"})).0);
        assert!(!call("load_skill", json!({"name": "quality-control", "file": "../../settings.json"})).0);
        assert!(call("load_agent", json!({"name": "mine"})).1.contains("Be playful"));
        assert_eq!(list(&home, "profiles").len(), 5);
        assert!(prompt(&home, Some("cartoon")).contains("Exaggerate") && !prompt(&home, None).contains("Exaggerate"));
        assert_eq!(extras(&home, Some("3d-print")), json!({"toon": false, "print": true, "textures": 0}));
        assert_eq!(extras(&home, Some("anime")), json!({"toon": true, "print": false, "textures": 1024}));
        assert_eq!(extras(&home, Some("aaa"))["textures"], 4096);
        assert!(call("add_human", json!({"name": "A", "sex": "male"})).1.contains("Blender isn't open"));
        fs::remove_dir_all(home).unwrap();
    }

    #[test]
    fn a_new_version_renews_only_what_the_user_left_alone() {
        let home = std::env::temp_dir().join(format!("kinetics-renew-{}", crate::library::now()));
        install(&home).unwrap();
        let [aaa, realistic, anime] = ["aaa", "realistic", "anime"].map(|n| home.join(format!("profiles/{n}.md")));
        let new = fs::read_to_string(&aaa).unwrap();
        // As an earlier version left it: one text from then, one changed by the user, one deleted.
        fs::write(&aaa, "old\r\ntext").unwrap();
        fs::write(&realistic, "mine").unwrap();
        fs::remove_file(&anime).unwrap();
        let note = home.join("defaults.json");
        let mut known: BTreeMap<String, String> = serde_json::from_str(&fs::read_to_string(&note).unwrap()).unwrap();
        known.insert("profiles/aaa.md".into(), mark(b"old\ntext"));
        fs::write(&note, json!(known).to_string()).unwrap();
        for _ in 0..2 {
            install(&home).unwrap();
            assert_eq!(fs::read_to_string(&aaa).unwrap(), new);
            assert_eq!(fs::read_to_string(&realistic).unwrap(), "mine");
            assert!(!anime.exists());
        }
        assert_eq!(fs::read(home.join("people.blend")).unwrap().len(), PEOPLE.len());
        fs::remove_dir_all(home).unwrap();
    }
}
