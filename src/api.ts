import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";

export type Status = "working" | "ready" | "failed" | "stopped";
export type Message = { role: "user" | "claude" | "step" | "error"; text: string; images: string[]; at: number };
/** The movement of one object, in files of its own. `whole` has all clips of the object. */
export type Clip = { object: string; clip: string; seconds: number; file: string; whole: string };
export type Craft = "model" | "rig" | "animation";
export type Model = {
  id: string;
  name: string;
  craft: Craft;
  /** The models that a rig or an animation is made of. */
  from: string[];
  status: Status;
  created: number;
  updated: number;
  stats: { parts: number; triangles: number; size: [number, number, number]; print?: { open: number; groups: number; base: boolean } | null; bones: number; clips: Clip[]; length: number | null } | null;
  profile?: string | null;
  messages: Message[];
};
export type Setup = { problems: string[]; folder: string };

export type GuideKind = "agents" | "skills" | "profiles";
export type Guide = { name: string; title: string; description: string; toon: boolean; original: boolean };
export type ProgramKind = "claude" | "openclaude" | "opencode" | "other";
export type Program = { kind: ProgramKind; path: string; model: string };
export type Found = { kind: ProgramKind; path: string | null; version: string | null };
export type Mode = "auto" | "manual" | "off";
export type Connection = { mode: Mode; server: string; project: string };
export type EngineId = "unity" | "unreal" | "godot";
export type Settings = { program: Program; blender: Connection } & Record<EngineId, Connection> & { updates: boolean };
/** The Blender that belongs to the app. */
export type Kit = { state: "ready" } | { state: "working"; text: string; percent: number | null } | { state: "failed"; text: string };
export type Update = { state: "idle" | "checking" | "current" } | { state: "downloading" | "ready"; version: string } | { state: "failed"; text: string };
export type State = { state: "connected" | "waiting" | "missing" | "off"; text: string };

export const engineName: Record<EngineId, string> = { unity: "Unity", unreal: "Unreal", godot: "Godot" };

export const api = {
  setup: () => invoke<Setup>("setup"),
  list: () => invoke<Model[]>("list_models"),
  create: (name: string, text: string, images: string[], profile: string | null) => invoke<Model>("create_model", { name, text, images, profile }),
  createFrom: (craft: Craft, name: string, text: string, images: string[], from: string[]) => invoke<Model>("create_from", { craft, name, text, images, from }),
  send: (id: string, text: string, images: string[], more: string[]) => invoke<Model>("send_message", { id, text, images, more }),
  stop: () => invoke<void>("stop"),
  file: (id: string, file: string) => invoke<ArrayBuffer>("model_file", { id, file }),
  openInBlender: (id: string) => invoke<void>("open_in_blender", { id }),
  saveFromBlender: (id: string) => invoke<Model>("save_from_blender", { id }),
  openFolder: (id: string) => invoke<void>("open_folder", { id }),
  remove: (id: string) => invoke<void>("delete_model", { id }),
  sendToEngine: (id: string, engine: EngineId) => invoke<Model>("send_to_engine", { id, engine }),
  settings: () => invoke<Settings>("get_settings"),
  saveSettings: (settings: Settings) => invoke<void>("save_settings", { settings }),
  findPrograms: () => invoke<Found[]>("find_programs"),
  checkConnection: (engine: EngineId | null) => invoke<State>("check_connection", { engine }),
  choose: (folder: boolean) => invoke<string | null>("choose", { folder }),
  guides: (kind: GuideKind) => invoke<Guide[]>("list_guides", { kind }),
  readGuide: (kind: GuideKind, name: string) => invoke<string>("read_guide", { kind, name }),
  saveGuide: (kind: GuideKind, name: string, text: string) => invoke<void>("save_guide", { kind, name, text }),
  deleteGuide: (kind: GuideKind, name: string) => invoke<void>("delete_guide", { kind, name }),
  restoreGuide: (kind: GuideKind, name: string) => invoke<void>("restore_guide", { kind, name }),
  kitState: () => invoke<Kit>("kit_state"),
  prepareKit: () => invoke<void>("prepare_kit"),
  onKit: (run: (kit: Kit) => void) => listen<Kit>("kit", (e) => run(e.payload)),
  updateState: () => invoke<[string, Update]>("update_state"),
  checkUpdate: () => invoke<void>("check_update"),
  applyUpdate: () => invoke<void>("apply_update"),
  /** Null once this edition was accepted. */
  terms: () => invoke<string | null>("terms_to_accept"),
  acceptTerms: () => invoke<void>("accept_terms"),
  declineTerms: () => invoke<void>("decline_terms"),
  onUpdate: (run: (update: Update) => void) => listen<Update>("update", (e) => run(e.payload)),
  onModel: (run: (model: Model) => void) => listen<Model>("model", (e) => run(e.payload)),
  onPicture: (run: (picture: { model: string; data: string }) => void) => listen<{ model: string; data: string }>("picture", (e) => run(e.payload)),
};

export const crafts: Record<Craft, { page: string; working: string }> = {
  model: { page: "Biblioteca", working: "A modelar" },
  rig: { page: "Rigging", working: "A fazer o rig" },
  animation: { page: "Animação", working: "A animar" },
};
export const statusText: Record<Status, string> = { working: "A modelar", ready: "Pronto", failed: "Falhou", stopped: "Parado" };
