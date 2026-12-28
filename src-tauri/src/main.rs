#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod assistant;
mod blender;
mod engines;
mod guides;
mod kit;
mod library;
mod mcp;
mod programs;
mod settings;
mod updates;

use assistant::{Event, Order};
use base64::{Engine, prelude::BASE64_STANDARD};
use blender::Blender;
use engines::{Engine as Game, State as Connected};
use guides::Guide;
use kit::Kit;
use library::{Library, Message, Model, Result, Role, Status, now};
use serde::Serialize;
use settings::{Kind, Mode, Settings};
use std::fs;
use std::path::PathBuf;
use std::sync::{Mutex, MutexGuard, PoisonError};
use updates::Update;
use tauri::{AppHandle, Emitter, Manager, State, ipc::Response};

/// What is being made. One at a time: there is one Blender.
struct Job {
    model: String,
    claude: Option<u32>,
    stop: bool,
}

struct Studio {
    library: Library,
    /// Settings, agents, skills and scripts of the app.
    home: PathBuf,
    job: Mutex<Option<Job>>,
    blender: Mutex<Option<Blender>>,
    /// Held while `model.json` is changed.
    writing: Mutex<()>,
    update: Mutex<Update>,
    kit: Mutex<Kit>,
}

fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(PoisonError::into_inner)
}

impl Studio {
    fn change(&self, app: &AppHandle, id: &str, change: impl FnOnce(&mut Model)) -> Result<Model> {
        let _writing = lock(&self.writing);
        let model = self.library.change(id, change)?;
        let _ = app.emit("model", &model);
        Ok(model)
    }

    fn say(&self, app: &AppHandle, id: &str, role: Role, text: String) {
        let message = Message { role, text, images: vec![], at: now() };
        let _ = self.change(app, id, |m| m.messages.push(message));
    }

    fn stopped(&self) -> bool {
        lock(&self.job).as_ref().is_none_or(|j| j.stop)
    }

    fn extras(&self, id: &str) -> serde_json::Value {
        guides::extras(&self.home, self.library.get(id).ok().and_then(|m| m.profile).as_deref())
    }

    /// Opens the model in the app's Blender, unless it already is.
    fn open(&self, id: &str, slot: &mut Option<Blender>, stop: impl Fn() -> bool) -> Result<()> {
        if slot.is_none() {
            *slot = Blender::again(&self.home);
        }
        if let Some(open) = slot.as_ref() {
            if open.is_open() {
                if open.model == id && open.answers() {
                    return Ok(());
                }
                // Another model: what the user did there by hand is kept.
                open.finish(&self.library.folder(&open.model)?, &self.extras(&open.model))
                    .map_err(|e| format!("O Blender tem outro modelo aberto e não consegui guardá-lo. Fecha-o e tenta outra vez. {e}"))?;
                open.quit();
            }
            *slot = None;
        }
        let find = || blender::find(&Settings::load(&self.home).blender.server, &self.home);
        // The one of the app may still be on its way.
        while find().is_none() && matches!(*lock(&self.kit), Kit::Working { .. }) {
            if stop() {
                return Err("Parado.".into());
            }
            std::thread::sleep(std::time::Duration::from_millis(500));
        }
        let exe = find().ok_or("Não encontrei o Blender. Deixa a app prepará-lo ou indica onde está em MCP Connections.")?;
        *slot = Some(Blender::start(exe, id, &self.library.folder(id)?, &self.home, stop)?);
        Ok(())
    }

    /// Lets Claude answer the last message of the user. Returns how it ended.
    fn work(&self, app: &AppHandle, id: &str) -> Result<()> {
        let settings = Settings::load(&self.home);
        settings.program.check()?;
        let folder = self.library.folder(id)?;
        let with = serde_json::to_string(&settings.program.kind).map_err(|e| e.to_string())?;
        // A conversation can't go on in another program.
        let model = self.change(app, id, |m| {
            if m.with.as_ref().is_some_and(|w| *w != with) {
                m.session = None;
            }
            m.with = Some(with);
        })?;
        let mut slot = lock(&self.blender);
        match settings.blender.mode {
            Mode::Off => return Err("O Blender está desligado em MCP Connections.".into()),
            Mode::Manual if !self.has_open(id, &mut slot) => {
                return Err("O Blender está em manual. Abre este modelo com \"Abrir no Blender\" e diz ao Claude para continuar.".into());
            }
            _ => {}
        }
        self.open(id, &mut slot, || self.stopped())?;
        let blender = slot.as_ref().ok_or("O Blender não está aberto.")?;

        // What the app found out about the mesh, Claude should know too.
        let found = model.stats.as_ref().and_then(|s| s.print.as_ref()).map(|p| p.problems()).filter(|p| !p.is_empty());

        // Without a conversation to go on with, everything the user said goes along.
        let asked: Vec<_> = model.messages.iter().filter(|m| m.role == Role::User).collect();
        let part = if model.session.is_some() { &asked[asked.len().saturating_sub(1)..] } else { &asked[..] };
        let mut text = part.iter().map(|m| m.text.as_str()).collect::<Vec<_>>().join("\n\n");
        if model.session.is_none() {
            text = format!("Model: {}\n\n{text}", model.name);
        }
        if let Some(found) = found {
            text += &format!("\n\n[Check of the app before this message: {}]", found.join("; "));
        }
        let images: Vec<_> = part.iter().flat_map(|m| &m.images).map(|name| folder.join("references").join(name)).collect();

        let order = Order {
            program: &settings.program,
            home: &self.home,
            folder: &folder,
            port: blender.port,
            profile: model.profile.as_deref(),
            session: model.session.as_deref(),
            text: &text,
            images: &images,
        };
        let started = |pid| {
            let mut job = lock(&self.job);
            if let Some(job) = job.as_mut() {
                job.claude = Some(pid);
                if job.stop {
                    programs::kill(pid);
                }
            }
        };
        let answer = assistant::run(&order, started, |event| match event {
            Event::Session(session) => drop(self.change(app, id, |m| m.session = Some(session))),
            Event::Text(text) => self.say(app, id, Role::Claude, text),
            Event::Step(text) => self.say(app, id, Role::Step, text),
            Event::Picture(data) => {
                let _ = app.emit("picture", Picture { model: id, data: BASE64_STANDARD.encode(data) });
            }
        });
        if let Some(job) = lock(&self.job).as_mut() {
            job.claude = None;
        }
        // What is in Blender is kept, also if Claude didn't get to the end.
        self.say(app, id, Role::Step, "A criar as texturas e a guardar o modelo. Pode demorar uns minutos.".into());
        let kept = blender.finish(&folder, &self.extras(id));
        if let Ok(Some((stats, problems))) = &kept {
            self.change(app, id, |m| m.stats = Some(stats.clone()))?;
            if let Some(found) = stats.print.as_ref().map(|p| p.problems()).filter(|p| !p.is_empty()) {
                self.say(app, id, Role::Error, format!("Ainda não está pronto para imprimir: {}. Pede ao Claude para corrigir.", found.join("; ")));
            }
            for problem in problems {
                self.say(app, id, Role::Error, problem.clone());
            }
        }
        answer?;
        kept?.ok_or("O Claude terminou, mas a cena está vazia.")?;
        drop(slot);
        for (engine, with) in [(Game::Unity, &settings.unity), (Game::Unreal, &settings.unreal), (Game::Godot, &settings.godot)] {
            if with.mode == Mode::Auto && !self.stopped() {
                match engine.send(with, &folder.join(engine.file()), id) {
                    Ok(text) => self.say(app, id, Role::Step, text),
                    Err(text) => self.say(app, id, Role::Error, text),
                }
            }
        }
        Ok(())
    }

    /// Whether the app's Blender is open with this model.
    fn has_open(&self, id: &str, slot: &mut Option<Blender>) -> bool {
        if slot.is_none() {
            *slot = Blender::again(&self.home);
        }
        slot.as_ref().is_some_and(|b| b.model == id && b.is_open())
    }

    /// Adds a message of the user and starts to work on it.
    fn start(&self, app: &AppHandle, id: &str, text: &str, images: &[Vec<u8>]) -> Result<Model> {
        let mut job = lock(&self.job);
        if job.is_some() {
            return Err("Já há um modelo a ser feito. Espera que acabe ou para-o.".into());
        }
        let images = self.library.add_images(id, images)?;
        let model = self.change(app, id, |m| {
            m.status = Status::Working;
            m.messages.push(Message { role: Role::User, text: text.into(), images, at: now() });
        })?;
        *job = Some(Job { model: id.into(), claude: None, stop: false });
        drop(job);
        let (app, id) = (app.clone(), id.to_owned());
        std::thread::spawn(move || {
            let studio = app.state::<Studio>();
            let end = studio.work(&app, &id);
            let stopped = studio.stopped();
            *lock(&studio.job) = None;
            let _ = studio.change(&app, &id, |m| {
                m.status = match &end {
                    _ if stopped => Status::Stopped,
                    Ok(()) => Status::Ready,
                    Err(_) => Status::Failed,
                };
                if let (false, Err(text)) = (stopped, end) {
                    // Said once is enough.
                    m.messages.retain(|m| m.role != Role::Claude || m.text != text);
                    m.messages.push(Message { role: Role::Error, text, images: vec![], at: now() });
                }
            });
        });
        Ok(model)
    }
}

#[derive(Clone, Serialize)]
struct Picture<'a> {
    model: &'a str,
    data: String,
}

#[derive(Serialize)]
struct Setup {
    /// What keeps the app from working, in words.
    problems: Vec<String>,
    folder: String,
}

fn decode(images: Vec<String>) -> Result<Vec<Vec<u8>>> {
    images.iter().map(|i| BASE64_STANDARD.decode(i).map_err(|_| "Uma das imagens não chegou inteira.".into())).collect()
}

#[tauri::command(async)]
fn setup(studio: State<Studio>) -> Setup {
    let settings = Settings::load(&studio.home);
    let mut problems: Vec<String> = settings.program.check().err().into_iter().collect();
    // While the app gets its own Blender, or after that failed, a bar already says so.
    if matches!(*lock(&studio.kit), Kit::Ready) {
        if blender::find(&settings.blender.server, &studio.home).is_none() {
            problems.push("Não encontrei o Blender que escolheste. Corrige onde está, ou apaga o caminho para usar o da app, em MCP Connections.".into());
        } else if !assistant::has_server(&studio.home) {
            problems.push("Falta o servidor MCP do Blender. Abre a app outra vez para ela o instalar.".into());
        }
    }
    Setup { problems, folder: studio.library.root.display().to_string() }
}

#[tauri::command(async)]
fn list_models(studio: State<Studio>) -> Vec<Model> {
    let _writing = lock(&studio.writing);
    studio.library.list()
}

#[tauri::command(async)]
fn create_model(app: AppHandle, studio: State<Studio>, name: String, text: String, images: Vec<String>, profile: Option<String>) -> Result<Model> {
    let (name, text) = (name.trim(), text.trim());
    if name.is_empty() || text.is_empty() {
        return Err("Dá um nome ao modelo e descreve-o.".into());
    }
    if lock(&studio.job).is_some() {
        return Err("Já há um modelo a ser feito. Espera que acabe ou para-o.".into());
    }
    let images = decode(images)?;
    let model = studio.library.create(name, profile)?;
    studio.start(&app, &model.id, text, &images)
}

#[tauri::command(async)]
fn send_message(app: AppHandle, studio: State<Studio>, id: String, text: String, images: Vec<String>) -> Result<Model> {
    if text.trim().is_empty() {
        return Err("Escreve o que queres mudar.".into());
    }
    studio.start(&app, &id, text.trim(), &decode(images)?)
}

#[tauri::command(async)]
fn stop(studio: State<Studio>) {
    if let Some(job) = lock(&studio.job).as_mut() {
        job.stop = true;
        if let Some(pid) = job.claude {
            programs::kill(pid);
        }
    }
}

/// `preview.png`, `model.glb` or a reference, or nothing if it isn't there.
#[tauri::command(async)]
fn model_file(studio: State<Studio>, id: String, file: String) -> Result<Response> {
    let folder = studio.library.folder(&id)?;
    let known = studio.library.get(&id)?.messages.iter().any(|m| m.images.contains(&file));
    let path = match file.as_str() {
        "preview.png" | "model.glb" => folder.join(&file),
        _ if known => folder.join("references").join(&file),
        _ => return Err("Este ficheiro não existe.".into()),
    };
    Ok(Response::new(fs::read(path).unwrap_or_default()))
}

#[tauri::command(async)]
fn open_in_blender(studio: State<Studio>, id: String) -> Result<()> {
    if lock(&studio.job).as_ref().is_some_and(|j| j.model != id) {
        return Err("O Blender está a ser usado noutro modelo.".into());
    }
    // While its own model is being made it is open already.
    match studio.blender.try_lock() {
        Ok(mut slot) => studio.open(&id, &mut slot, || false),
        Err(_) => Ok(()),
    }
}

/// Keeps what the user changed by hand in the app's Blender.
#[tauri::command(async)]
fn save_from_blender(app: AppHandle, studio: State<Studio>, id: String) -> Result<Model> {
    if lock(&studio.job).is_some() {
        return Err("O Claude está a trabalhar. O modelo é guardado quando acabar.".into());
    }
    let mut slot = lock(&studio.blender);
    if !studio.has_open(&id, &mut slot) {
        return Err("Abre primeiro este modelo no Blender.".into());
    }
    let open = slot.as_ref().ok_or("Abre primeiro este modelo no Blender.")?;
    let (stats, problems) = open.finish(&studio.library.folder(&id)?, &studio.extras(&id))?.ok_or("A cena está vazia.")?;
    if let Some(problem) = problems.first() {
        return Err(problem.clone());
    }
    studio.change(&app, &id, |m| m.stats = Some(stats))
}

#[tauri::command(async)]
fn open_folder(studio: State<Studio>, id: String) -> Result<()> {
    let folder = studio.library.folder(&id)?;
    programs::show(&folder).map_err(|e| e.to_string())
}

#[tauri::command(async)]
fn delete_model(studio: State<Studio>, id: String) -> Result<()> {
    if lock(&studio.job).as_ref().is_some_and(|j| j.model == id) {
        return Err("Para primeiro o trabalho neste modelo.".into());
    }
    let mut slot = lock(&studio.blender);
    if studio.has_open(&id, &mut slot) {
        slot.take().iter().for_each(Blender::quit);
    }
    trash::delete(studio.library.folder(&id)?).map_err(|e| format!("Não consegui mover o modelo para a Reciclagem: {e}"))
}

/// Puts the model in the project of an engine. Models from before there was an FBX get one first.
#[tauri::command(async)]
fn send_to_engine(app: AppHandle, studio: State<Studio>, id: String, engine: Game) -> Result<Model> {
    if lock(&studio.job).is_some() {
        return Err("O Claude está a trabalhar. Envia o modelo quando acabar.".into());
    }
    let settings = Settings::load(&studio.home);
    let with = connection(&settings, engine);
    if with.mode == Mode::Off {
        return Err(format!("O {} está desligado em MCP Connections.", engine.name()));
    }
    let folder = studio.library.folder(&id)?;
    let file = folder.join(engine.file());
    if !file.exists() {
        let mut slot = lock(&studio.blender);
        studio.open(&id, &mut slot, || false)?;
        slot.as_ref().ok_or("O Blender não está aberto.")?.finish(&folder, &studio.extras(&id))?.ok_or("A cena está vazia.")?;
    }
    let text = engine.send(with, &file, &id)?;
    studio.change(&app, &id, |m| m.messages.push(Message { role: Role::Step, text, images: vec![], at: now() }))
}

fn connection(settings: &Settings, engine: Game) -> &settings::Connection {
    match engine {
        Game::Unity => &settings.unity,
        Game::Unreal => &settings.unreal,
        Game::Godot => &settings.godot,
    }
}

/// `None` is Blender. Nothing is asked of what is turned off.
#[tauri::command(async)]
fn check_connection(studio: State<Studio>, engine: Option<Game>) -> Connected {
    let settings = Settings::load(&studio.home);
    let with = engine.map_or(&settings.blender, |e| connection(&settings, e));
    if with.mode == Mode::Off {
        return Connected::new("off", "Desligado");
    }
    if let Some(engine) = engine {
        return engine.state(with);
    }
    let kit = lock(&studio.kit).clone();
    let Some(exe) = blender::find(&with.server, &studio.home).filter(|_| assistant::has_server(&studio.home)) else {
        return match kit {
            Kit::Working { text, .. } => Connected::new("waiting", text),
            Kit::Failed { text } => Connected::new("missing", text),
            Kit::Ready => Connected::new("missing", "Não encontrei o Blender. Corrige onde está, ou apaga o caminho para usar o da app."),
        };
    };
    let Ok(mut slot) = studio.blender.try_lock() else {
        return Connected::new("connected", "Ligado, a ser usado");
    };
    if slot.is_none() {
        *slot = Blender::again(&studio.home);
    }
    if slot.as_ref().is_some_and(Blender::answers) {
        Connected::new("connected", "Ligado")
    } else {
        let when = if with.mode == Mode::Auto { "Abre quando for preciso" } else { "Abre-o a partir de um modelo" };
        Connected::new("waiting", format!("Fechado. {when}. {}", exe.display()))
    }
}

#[tauri::command(async)]
fn get_settings(studio: State<Studio>) -> Settings {
    Settings::load(&studio.home)
}

#[tauri::command(async)]
fn save_settings(app: AppHandle, studio: State<Studio>, settings: Settings) -> Result<()> {
    settings.save(&studio.home)?;
    // Needed now, if the user no longer uses a Blender of their own.
    kit::prepare(app);
    Ok(())
}

#[derive(Serialize)]
struct Found {
    kind: Kind,
    path: Option<String>,
    version: Option<String>,
}

#[tauri::command(async)]
fn find_programs() -> Vec<Found> {
    let look = |kind: Kind| {
        let path = kind.find();
        Found { kind, version: path.as_deref().and_then(programs::version), path: path.map(|p| p.display().to_string()) }
    };
    [Kind::Claude, Kind::OpenClaude, Kind::OpenCode].map(|k| std::thread::spawn(move || look(k))).into_iter().filter_map(|t| t.join().ok()).collect()
}

/// A program, or a folder. `None` if the user changed their mind.
#[tauri::command(async)]
fn choose(folder: bool) -> Option<String> {
    let dialog = rfd::FileDialog::new();
    let path = if folder { dialog.pick_folder() } else { if cfg!(windows) { dialog.add_filter("Programas", &["exe", "cmd"]).pick_file() } else { dialog.pick_file() } };
    path.map(|p| p.display().to_string())
}

#[tauri::command(async)]
fn list_guides(studio: State<Studio>, kind: String) -> Vec<Guide> {
    guides::list(&studio.home, &kind)
}

#[tauri::command(async)]
fn read_guide(studio: State<Studio>, kind: String, name: String) -> Result<String> {
    guides::read(&studio.home, &kind, &name)
}

#[tauri::command(async)]
fn save_guide(studio: State<Studio>, kind: String, name: String, text: String) -> Result<()> {
    guides::save(&studio.home, &kind, &name, &text)
}

#[tauri::command(async)]
fn delete_guide(studio: State<Studio>, kind: String, name: String) -> Result<()> {
    guides::delete(&studio.home, &kind, &name)
}

#[tauri::command(async)]
fn restore_guide(studio: State<Studio>, kind: String, name: String) -> Result<()> {
    guides::restore(&studio.home, &kind, &name)
}

#[tauri::command]
fn kit_state(studio: State<Studio>) -> Kit {
    lock(&studio.kit).clone()
}

#[tauri::command(async)]
fn prepare_kit(app: AppHandle) {
    kit::prepare(app);
}

#[tauri::command]
fn update_state(studio: State<Studio>) -> (&'static str, Update) {
    (env!("CARGO_PKG_VERSION"), lock(&studio.update).clone())
}

#[tauri::command(async)]
fn check_update(app: AppHandle) {
    updates::check(&app);
}

#[tauri::command(async)]
fn apply_update(app: AppHandle, studio: State<Studio>) -> Result<()> {
    if lock(&studio.job).is_some() {
        return Err("Há um modelo a ser feito. Atualiza quando acabar.".into());
    }
    updates::apply(&studio, true)?;
    app.exit(0);
    Ok(())
}

fn main() {
    // Started by the assistant as the MCP server of agents and skills.
    let mut args = std::env::args_os().skip(1);
    if args.next().is_some_and(|a| a == "--guides") {
        return guides::serve(&PathBuf::from(args.next().unwrap_or_default()));
    }
    let done = tauri::Builder::default()
        .setup(|app| {
            let root = match std::env::var_os("KINETICS_LIBRARY") {
                Some(path) => path.into(),
                None => app.path().document_dir()?.join("Scalipic 3D Kinetics"),
            };
            let (job, blender, writing, update, kit) = Default::default();
            let home = match std::env::var_os("KINETICS_HOME") {
                Some(path) => path.into(),
                None => app.path().app_local_data_dir()?,
            };
            guides::install(&home)?;
            app.manage(Studio { library: Library::open(root)?, home, job, blender, writing, update, kit });
            kit::prepare(app.handle().clone());
            updates::watch(app.handle().clone());
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            setup, list_models, create_model, send_message, stop, model_file, open_in_blender, save_from_blender, open_folder, delete_model,
            send_to_engine, check_connection, get_settings, save_settings, find_programs, choose,
            list_guides, read_guide, save_guide, delete_guide, restore_guide,
            update_state, check_update, apply_update, kit_state, prepare_kit
        ])
        .on_window_event(|window, event| {
            // Claude doesn't go on without the app. Blender stays, with whatever is in it.
            if let tauri::WindowEvent::Destroyed = event
                && let Some(pid) = lock(&window.state::<Studio>().job).as_ref().and_then(|j| j.claude)
            {
                programs::kill(pid);
            }
        })
        .build(tauri::generate_context!())
        .map(|app| {
            app.run(|app, event| {
                let studio = app.state::<Studio>();
                if let tauri::RunEvent::Exit = event
                    && Settings::load(&studio.home).updates
                {
                    let _ = updates::apply(&studio, false);
                }
            });
        });
    if let Err(e) = done {
        eprintln!("{e}");
        std::process::exit(1);
    }
}
