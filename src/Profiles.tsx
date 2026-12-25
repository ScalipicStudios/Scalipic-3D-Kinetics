import type { Guide } from "./api";

/** The same chest in the profiles that come with the app. */
const pictures = import.meta.glob<string>("./profiles/*.webp", { eager: true, query: "?url", import: "default" });
const order = ["aaa", "realistic", "cartoon", "anime", "3d-print"];
const place = (p: Guide) => (order.indexOf(p.name) + 1 || order.length + 1);

export const sorted = (all: Guide[]) => [...all].sort((a, b) => place(a) - place(b));
export const profileName = (all: Guide[], name: string) => all.find((p) => p.name === name)?.title || name;

/** The one used last, while it is still there. */
export const remembered = {
  get: (all: Guide[]) => (all.find((p) => p.name === localStorage.getItem("profile")) ?? all[0])?.name ?? null,
  set: (name: string | null) => { if (name) localStorage.setItem("profile", name); },
};

export function ProfileCards({ all, chosen, onChoose }: { all: Guide[]; chosen: string | null; onChoose: (name: string) => void }) {
  if (!all.length) return null;
  const about = all.find((p) => p.name === chosen)?.description;
  return (
    <fieldset className="profiles">
      <legend>Perfil</legend>
      <div>
        {all.map((p) => (
          <label key={p.name} className={pictures[`./profiles/${p.name}.webp`] ? "" : "plain"}>
            <input type="radio" name="profile" required checked={p.name === chosen} onChange={() => onChoose(p.name)} />
            {pictures[`./profiles/${p.name}.webp`] && <img src={pictures[`./profiles/${p.name}.webp`]} alt="" />}
            <span>{p.title || p.name}</span>
          </label>
        ))}
      </div>
      <p className="note">{about ?? "Escolhe o aspeto do modelo."}</p>
    </fieldset>
  );
}
