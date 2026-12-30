//! The models on disk: one folder each, with a `model.json`, the references and what Blender made.

use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

pub type Result<T> = std::result::Result<T, String>;

#[derive(Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Status {
    Working,
    Ready,
    Failed,
    Stopped,
}

#[derive(Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Role {
    User,
    Claude,
    /// Something done in Blender.
    Step,
    Error,
}

/// What was made: a model from words, a skeleton for one, or a scene in which several move.
#[derive(Clone, Copy, PartialEq, Default, Debug, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Craft {
    #[default]
    Model,
    Rig,
    Animation,
}

#[derive(Clone, Serialize, Deserialize)]
pub struct Message {
    pub role: Role,
    pub text: String,
    /// Files in `references`.
    #[serde(default)]
    pub images: Vec<String>,
    pub at: u64,
}

#[derive(Clone, Serialize, Deserialize)]
pub struct Stats {
    pub parts: u64,
    pub triangles: u64,
    /// Metres.
    pub size: [f64; 3],
    /// Only for models that will be printed.
    #[serde(default)]
    pub print: Option<Print>,
    #[serde(default)]
    pub bones: u64,
    /// The movements of each object, in files of their own in `animations`.
    #[serde(default)]
    pub clips: Vec<Clip>,
    /// Seconds that the whole scene plays.
    #[serde(default)]
    pub length: Option<f64>,
}

#[derive(Clone, Serialize, Deserialize)]
pub struct Clip {
    pub object: String,
    pub clip: String,
    pub seconds: f64,
    /// FBX for the engines, with nothing but the skeleton if the object has one.
    pub file: String,
    /// GLB of the object with all its clips.
    pub whole: String,
}

#[derive(Clone, Serialize, Deserialize)]
pub struct Print {
    /// Edges without exactly two faces: the mesh isn't closed there.
    pub open: u64,
    /// Groups of parts that touch nothing else.
    pub groups: u64,
    /// Whether it has something flat to stand on.
    pub base: bool,
}

impl Print {
    pub fn problems(&self) -> Vec<String> {
        let mut all = vec![];
        if self.open > 0 {
            all.push(format!("a malha não está fechada ({} arestas)", self.open));
        }
        if self.groups > 1 {
            all.push(format!("há {} partes separadas que não se tocam", self.groups));
        }
        if !self.base {
            all.push("falta uma base plana".into());
        }
        all
    }
}

#[derive(Clone, Serialize, Deserialize)]
pub struct Model {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub craft: Craft,
    /// The models that a rig or an animation began with.
    #[serde(default)]
    pub from: Vec<String>,
    pub status: Status,
    pub created: u64,
    pub updated: u64,
    /// The conversation of Claude Code, to go on with it.
    pub session: Option<String>,
    /// The program that conversation is in.
    #[serde(default)]
    pub with: Option<String>,
    #[serde(default)]
    pub profile: Option<String>,
    pub stats: Option<Stats>,
    pub messages: Vec<Message>,
}

pub fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_millis() as u64)
}

pub struct Library {
    pub root: PathBuf,
}

impl Library {
    pub fn open(root: PathBuf) -> Result<Self> {
        fs::create_dir_all(&root).map_err(|e| format!("Não consegui criar a biblioteca em {}: {e}", root.display()))?;
        let library = Self { root };
        // Whatever was being made when the app last ended isn't any more.
        for mut model in library.list() {
            if model.status == Status::Working {
                model.status = Status::Stopped;
                library.save(&model)?;
            }
        }
        Ok(library)
    }

    /// The folder of a model. An id is never a path.
    pub fn folder(&self, id: &str) -> Result<PathBuf> {
        let fine = !id.is_empty() && id.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-');
        if fine { Ok(self.root.join(id)) } else { Err("Este modelo não existe.".into()) }
    }

    pub fn list(&self) -> Vec<Model> {
        let entries = fs::read_dir(&self.root).into_iter().flatten().flatten();
        let mut models: Vec<_> = entries.filter_map(|e| read(&e.path()).ok()).collect();
        models.sort_by_key(|m| std::cmp::Reverse(m.updated));
        models
    }

    pub fn get(&self, id: &str) -> Result<Model> {
        read(&self.folder(id)?)
    }

    pub fn save(&self, model: &Model) -> Result<()> {
        let folder = self.folder(&model.id)?;
        let text = serde_json::to_string_pretty(model).map_err(|e| e.to_string())?;
        // Written whole or not at all.
        let part = folder.join("model.json.part");
        fs::write(&part, text)
            .and_then(|()| fs::rename(&part, folder.join("model.json")))
            .map_err(|e| format!("Não consegui guardar o modelo: {e}"))
    }

    pub fn create(&self, name: &str, profile: Option<String>, craft: Craft) -> Result<Model> {
        let at = now();
        let slug = slug(name);
        let id = if slug.is_empty() { at.to_string() } else { format!("{slug}-{at}") };
        fs::create_dir(self.folder(&id)?).map_err(|e| format!("Não consegui criar a pasta do modelo: {e}"))?;
        let model = Model {
            id,
            name: name.into(),
            craft,
            from: vec![],
            status: Status::Stopped,
            created: at,
            updated: at,
            session: None,
            with: None,
            profile,
            stats: None,
            messages: vec![],
        };
        self.save(&model)?;
        Ok(model)
    }

    /// Changes the stored model and returns it.
    pub fn change(&self, id: &str, change: impl FnOnce(&mut Model)) -> Result<Model> {
        let mut model = self.get(id)?;
        change(&mut model);
        model.updated = now();
        self.save(&model)?;
        Ok(model)
    }

    /// Keeps reference images and returns their file names.
    pub fn add_images(&self, id: &str, images: &[Vec<u8>]) -> Result<Vec<String>> {
        let folder = self.folder(id)?.join("references");
        fs::create_dir_all(&folder).map_err(|e| e.to_string())?;
        let mut names = vec![];
        for (i, data) in images.iter().enumerate() {
            let kind = image_type(data).ok_or("Uma das imagens não é PNG, JPEG nem WebP.")?;
            let name = format!("{}-{i}.{}", now(), kind.trim_start_matches("image/"));
            fs::write(folder.join(&name), data).map_err(|e| format!("Não consegui guardar uma imagem: {e}"))?;
            names.push(name);
        }
        Ok(names)
    }
}

fn read(folder: &Path) -> Result<Model> {
    let text = fs::read_to_string(folder.join("model.json")).map_err(|_| "Este modelo não existe.")?;
    serde_json::from_str(&text).map_err(|e| format!("O ficheiro do modelo está danificado: {e}"))
}

pub fn image_type(data: &[u8]) -> Option<&'static str> {
    match data {
        [0x89, b'P', b'N', b'G', ..] => Some("image/png"),
        [0xff, 0xd8, 0xff, ..] => Some("image/jpeg"),
        [b'R', b'I', b'F', b'F', _, _, _, _, b'W', b'E', b'B', b'P', ..] => Some("image/webp"),
        _ => None,
    }
}

fn slug(name: &str) -> String {
    let name = name.to_lowercase();
    let plain = name.chars().map(|c| match c {
        'á' | 'à' | 'â' | 'ã' | 'ä' => 'a',
        'é' | 'ê' | 'è' | 'ë' => 'e',
        'í' | 'ì' | 'î' | 'ï' => 'i',
        'ó' | 'ô' | 'õ' | 'ò' | 'ö' => 'o',
        'ú' | 'ù' | 'û' | 'ü' => 'u',
        'ç' => 'c',
        c if c.is_ascii_alphanumeric() => c,
        _ => ' ',
    });
    let words: Vec<_> = plain.collect::<String>().split_whitespace().map(String::from).collect();
    words.join("-").chars().take(40).collect::<String>().trim_matches('-').into()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_model_is_kept_and_ids_are_never_paths() {
        let root = std::env::temp_dir().join(format!("kinetics-test-{}", now()));
        let library = Library::open(root.clone()).unwrap();
        let model = library.create("Balão de Ar / Quente!", None, Craft::Model).unwrap();
        assert!(model.id.starts_with("balao-de-ar-quente-"));
        library.change(&model.id, |m| m.status = Status::Working).unwrap();
        let names = library.add_images(&model.id, &[vec![0xff, 0xd8, 0xff, 0]]).unwrap();
        assert!(names[0].ends_with(".jpeg"));
        assert!(library.add_images(&model.id, &[b"<svg>".to_vec()]).is_err());
        for bad in ["", "..", "a/b", "a\\b", "C:"] {
            assert!(library.folder(bad).is_err(), "{bad}");
        }
        // A new start finds it stopped.
        assert!(Library::open(root.clone()).unwrap().list()[0].status == Status::Stopped);
        fs::remove_dir_all(root).unwrap();
    }
}
