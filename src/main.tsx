import "@fontsource-variable/anybody/standard.css";
import "@fontsource-variable/instrument-sans";
import { useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, statusText, type Guide, type Model, type Setup } from "./api";
import { Connections } from "./Connections";
import { Details } from "./Details";
import { Guides } from "./Guides";
import { Picture } from "./images";
import { New, type Start } from "./New";
import { profileName, sorted } from "./Profiles";
import { Options } from "./Options";
import { TitleBar } from "./TitleBar";
import { KitBar, UpdateBar } from "./Updates";
import "./style.css";

const pages = { library: "Biblioteca", profiles: "Perfis", agents: "Agents", skills: "Skills", connections: "MCP Connections", options: "Configurações" };

function App() {
  const [page, setPage] = useState<keyof typeof pages>("library");
  const [models, setModels] = useState<Model[]>();
  const [setup, setSetup] = useState<Setup>();
  const [open, setOpen] = useState<string>();
  const [making, setMaking] = useState<Start | "new">();
  const [profiles, setProfiles] = useState<Guide[]>([]);
  const [only, setOnly] = useState<string>();
  const [pictures, setPictures] = useState<Record<string, string>>({});

  const put = useCallback((model: Model) => {
    setModels((all = []) => [model, ...all.filter((m) => m.id !== model.id)].sort((a, b) => b.updated - a.updated));
    if (model.status !== "working") setPictures(({ [model.id]: _, ...rest }) => rest);
  }, []);
  useEffect(() => {
    const listeners = [api.onModel(put), api.onPicture((p) => setPictures((all) => ({ ...all, [p.model]: p.data })))];
    void api.list().then(setModels);
    return () => listeners.forEach((l) => void l.then((stop) => stop()));
  }, [put]);

  const check = useCallback(() => void api.setup().then(setSetup), []);
  // Asked again when the user comes back from changing something.
  useEffect(() => { if (page !== "library") return; check(); void api.guides("profiles").then((all) => setProfiles(sorted(all))); }, [page, check]);

  const busy = !!models?.some((m) => m.status === "working");
  const looks = [...new Set(models?.flatMap((m) => m.profile ?? []))];
  const shownOnly = looks.includes(only ?? "") ? only : undefined;
  const shown = models?.find((m) => m.id === open);
  const details = () => {
    if (!shown) return null;
    const gone = () => { setModels((all) => all?.filter((m) => m.id !== shown.id)); setOpen(undefined); };
    return <Details key={shown.id} model={shown} busy={busy} picture={pictures[shown.id]} profiles={profiles} onBack={() => setOpen(undefined)} onGone={gone} onAgain={(start) => { setOpen(undefined); setMaking(start); }} />;
  };
  return (
    <>
    <TitleBar>
    <span className="brand" data-tauri-drag-region>Scalipic 3D Kinetics</span>
    <nav aria-label="Páginas">
      {(Object.keys(pages) as (keyof typeof pages)[]).map((p) => (
        <button key={p} type="button" aria-current={p === page ? "page" : undefined} onClick={() => { setOpen(undefined); setPage(p); }}>{pages[p]}</button>
      ))}
    </nav>
    </TitleBar>
    <div className="content" key={shown?.id ?? page}>
    {!shown && <KitBar onReady={check} />}
    {!shown && <UpdateBar busy={busy} />}
    {shown ? details() : page === "agents" || page === "skills" || page === "profiles" ? <Guides key={page} kind={page} /> : page === "connections" ? <Connections /> : page === "options" ? <Options onChange={() => void api.setup().then(setSetup)} /> : (
    <main className="library">
      <header>
        <h1>Biblioteca</h1>
        <button type="button" className="main" onClick={() => setMaking("new")}>Novo modelo</button>
      </header>
      {setup?.problems.map((p) => <p key={p} className="problem" role="alert">{p}</p>)}
      {models?.length === 0 && (
        <div className="empty">
          <p>Descreve um objeto, junta imagens se tiveres, e o Claude modela-o no Blender à tua frente.</p>
          <button type="button" className="main" onClick={() => setMaking("new")}>Criar o primeiro modelo</button>
        </div>
      )}
      {looks.length > 1 && (
        <div className="filter" role="group" aria-label="Mostrar">
          <button type="button" aria-pressed={!shownOnly} onClick={() => setOnly(undefined)}>Todos</button>
          {looks.map((p) => <button key={p} type="button" aria-pressed={shownOnly === p} onClick={() => setOnly(p)}>{profileName(profiles, p)}</button>)}
        </div>
      )}
      <ul>
        {models?.filter((m) => !shownOnly || m.profile === shownOnly).map((m) => (
          <li key={m.id}>
            <button type="button" className="model" onClick={() => setOpen(m.id)}>
              <span className="picture">
                {pictures[m.id] ? <img src={`data:image/png;base64,${pictures[m.id]}`} alt="" /> : <Picture id={m.id} file="preview.png" version={m.status === "working" ? 0 : m.updated} alt="" />}
              </span>
              <span className="name">{m.name}</span>
              <span className={`status ${m.status}`}>{statusText[m.status]}</span>
              {m.profile && <span className="look">{profileName(profiles, m.profile)}</span>}
            </button>
          </li>
        ))}
      </ul>
      {making && <New busy={busy} profiles={profiles} start={making === "new" ? undefined : making} onClose={() => setMaking(undefined)} onMade={(m) => { put(m); setMaking(undefined); setOpen(m.id); }} />}
    </main>
    )}
    </div>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
