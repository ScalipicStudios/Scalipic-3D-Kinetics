import { useEffect, useRef, useState } from "react";
import { api, crafts, engineName, type EngineId, type Guide, type Message, type Model } from "./api";
import { Join, usable, type Begin } from "./Compose";
import { again, Picture, References, useReferences } from "./images";
import type { Start } from "./New";
import { profileName } from "./Profiles";
import { Viewer } from "./Viewer";

const length = (metres: number) => (metres >= 1 ? `${metres.toLocaleString("pt", { maximumFractionDigits: 2 })} m` : `${(metres * 100).toLocaleString("pt", { maximumFractionDigits: 1 })} cm`);

/** Steps that follow each other are shown together. */
function groups(messages: Message[]) {
  const all: Message[][] = [];
  for (const m of messages) {
    const last = all.at(-1);
    if (m.role === "step" && last?.[0].role === "step") last.push(m);
    else all.push([m]);
  }
  return all;
}

type Props = { model: Model; models: Model[]; onBegin: (begin: Begin) => void; profiles: Guide[]; onAgain: (start: Start) => void; busy: boolean; picture?: string; onBack: () => void; onGone: () => void };

export function Details({ model, models, onBegin, profiles, onAgain, busy, picture, onBack, onGone }: Props) {
  const working = model.status === "working";
  const [text, setText] = useState("");
  const [problem, setProblem] = useState("");
  const [waiting, setWaiting] = useState("");
  const [sure, setSure] = useState(false);
  const [more, setMore] = useState<string[]>([]);
  const [joining, setJoining] = useState(false);
  const references = useReferences(setProblem);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [model.messages.length, working]);

  // The files only change when a job ends or the user saves from Blender.
  const [version, setVersion] = useState(model.updated);
  useEffect(() => { if (!working) setVersion(model.updated); }, [working, model.updated]);

  const act = async (what: string, run: () => Promise<unknown>) => {
    setProblem("");
    setWaiting(what);
    try { await run(); return true; } catch (e) { setProblem(String(e)); return false; } finally { setWaiting(""); }
  };
  const send = async () => {
    if (!text.trim() || busy || waiting) return;
    if (await act("send", () => api.send(model.id, text, references.items.map((i) => i.data), more))) { setText(""); setMore([]); references.clear(); }
  };
  const { stats } = model;
  const [engines, setEngines] = useState<EngineId[]>([]);
  useEffect(() => { void api.settings().then((s) => setEngines((["unity", "unreal", "godot"] as const).filter((e) => s[e].mode !== "off"))); }, []);

  return (
    <div className="details">
      <section className={working ? "stage live" : "stage"} aria-label="Modelo">
        <header>
          <button type="button" className="quiet" onClick={onBack}>{crafts[model.craft].page}</button>
          <h1>{model.name}</h1>
          {model.profile && <span className="look">{profileName(profiles, model.profile)}</span>}
        </header>
        {working && picture ? <img className="seen" src={`data:image/png;base64,${picture}`} alt="O que o Claude está a ver no Blender" />
          : working && !stats ? <p className="stage-note">O Blender está a abrir ao lado. Podes ver o trabalho a avançar lá, e as imagens que o Claude tira aparecem aqui.</p>
          : <Viewer id={model.id} version={version} toon={!!profiles.find((p) => p.name === model.profile)?.toon} clips={stats?.clips} />}
        <footer>
          {stats && <p className="stats">{stats.size.map(length).join(" × ")}<span>{stats.triangles.toLocaleString("pt")} triângulos</span>{model.craft === "rig" && stats.bones > 0 && <span>{stats.bones} bones</span>}{stats.print && !stats.print.open && stats.print.groups < 2 && stats.print.base && <span>Pronto a imprimir, em STL</span>}</p>}
          <div className="tools">
            {sure ? (
              <>
                <span>Mover para a Reciclagem?</span>
                <button type="button" className="danger" onClick={async () => { if (await act("delete", () => api.remove(model.id))) onGone(); else setSure(false); }}>Mover</button>
                <button type="button" className="quiet" onClick={() => setSure(false)}>Manter</button>
              </>
            ) : (
              <>
                <button type="button" className="quiet" disabled={!!waiting || busy} onClick={() => act("open", () => api.openInBlender(model.id))}>{waiting === "open" ? "A abrir…" : "Abrir no Blender"}</button>
                <button type="button" className="quiet" disabled={!!waiting || busy} title="Guarda aqui o que mudaste à mão no Blender" onClick={() => act("save", () => api.saveFromBlender(model.id))}>{waiting === "save" ? "A guardar…" : "Guardar do Blender"}</button>
                {stats && engines.map((e) => (
                  <button key={e} type="button" className="quiet" disabled={!!waiting || busy} onClick={() => act(e, () => api.sendToEngine(model.id, e))}>{waiting === e ? "A enviar…" : `Enviar para o ${engineName[e]}`}</button>
                ))}
                {stats && model.craft === "model" && <button type="button" className="quiet" disabled={!!waiting || busy} title="Se for uma personagem com dois braços e duas pernas" onClick={() => onBegin({ craft: "rig", from: [model.id] })}>Criar esqueleto</button>}
                {stats && model.craft !== "animation" && <button type="button" className="quiet" disabled={!!waiting || busy} onClick={() => onBegin({ craft: "animation", from: [model.id] })}>Animar</button>}
                {model.craft === "model" && <button type="button" className="quiet" disabled={!!waiting || busy} onClick={() => act("again", async () => {
                  const asked = model.messages.filter((m) => m.role === "user");
                  const files = asked.flatMap((m) => m.images).slice(0, 8);
                  onAgain({ name: model.name, text: asked.map((m) => m.text).join("\n\n"), references: await again(model.id, files), profile: null });
                })}>Refazer noutro perfil</button>}
                <button type="button" className="quiet" onClick={() => act("folder", () => api.openFolder(model.id))}>Ficheiros</button>
                <button type="button" className="quiet" disabled={working} onClick={() => setSure(true)}>Apagar</button>
              </>
            )}
          </div>
        </footer>
      </section>

      <section className="talk" aria-label="Conversa">
        <div className="messages">
          {groups(model.messages).map((group, i, all) => {
            const [m] = group;
            if (m.role === "step") {
              const live = working && i === all.length - 1;
              return <ol key={i} className={live ? "steps live" : "steps"}>{group.map((s, j) => <li key={j}>{s.text}</li>)}</ol>;
            }
            return (
              <div key={i} className={`message ${m.role}`}>
                <p>{m.text}</p>
                {m.images.length > 0 && <div className="sent">{m.images.map((f) => <Picture key={f} id={model.id} file={f} alt="Imagem de referência" />)}</div>}
              </div>
            );
          })}
          <div ref={end} />
        </div>
        {problem && <p className="problem" role="alert">{problem}</p>}
        {working ? (
          <div className="busy">
            <span className="status working">{crafts[model.craft].working}</span>
            <button type="button" className="danger" disabled={waiting === "stop"} onClick={() => act("stop", api.stop)}>Parar</button>
          </div>
        ) : (
          <form className="ask" onPaste={references.onPaste} onSubmit={(e) => { e.preventDefault(); void send(); }}>
            <textarea
              aria-label="O que queres mudar?" rows={3} value={text} onChange={(e) => setText(e.target.value)}
              placeholder={model.status === "ready" ? "O que queres mudar?" : "Diz como continuar"}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void send(); } }}
            />
            {more.length > 0 && <p className="joined">Entram na cena: {more.map((id) => models.find((m) => m.id === id)?.name).join(", ")}</p>}
            {model.craft === "animation" && <button type="button" className="quiet" disabled={busy} onClick={() => setJoining(true)}>Juntar objetos</button>}
            <div className="row">
              <References of={references} compact />
              <button className="main" disabled={busy || !!waiting || !text.trim()}>Enviar</button>
            </div>
          </form>
        )}
        {joining && <Join models={usable(models, "animation").filter((m) => !model.from.includes(m.id))} chosen={more} onChoose={setMore} onClose={() => setJoining(false)} />}
      </section>
    </div>
  );
}
