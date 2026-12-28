import { useEffect, useState } from "react";
import { api, type Kit, type Update } from "./api";

function useUpdate() {
  const [version, setVersion] = useState("");
  const [update, setUpdate] = useState<Update>({ state: "idle" });
  useEffect(() => {
    const listener = api.onUpdate(setUpdate);
    void api.updateState().then(([v, u]) => { setVersion(v); setUpdate(u); });
    return () => void listener.then((stop) => stop());
  }, []);
  return { version, update };
}

/** Shown on every page once a new version waits to be installed. */
export function UpdateBar({ busy }: { busy: boolean }) {
  const { update } = useUpdate();
  const [problem, setProblem] = useState("");
  if (update.state !== "ready") return null;
  return (
    <div className="update" role="status">
      <p>{problem || (busy ? `A versão ${update.version} está pronta. Podes atualizar quando o modelo acabar.` : `A versão ${update.version} está pronta a instalar.`)}</p>
      <button type="button" className="main" disabled={busy} onClick={() => api.applyUpdate().catch((e) => setProblem(String(e)))}>Atualizar e reiniciar</button>
    </div>
  );
}

/** Shown while the app gets its own Blender, the first time. */
export function KitBar({ onReady }: { onReady: () => void }) {
  const [kit, setKit] = useState<Kit>({ state: "ready" });
  useEffect(() => {
    const listener = api.onKit((k) => { setKit(k); if (k.state === "ready") onReady(); });
    void api.kitState().then(setKit);
    return () => void listener.then((stop) => stop());
  }, [onReady]);
  if (kit.state === "ready") return null;
  if (kit.state === "failed") return (
    <div className="update" role="alert">
      <p>{kit.text}</p>
      <button type="button" className="main" onClick={() => void api.prepareKit()}>Tentar outra vez</button>
    </div>
  );
  return (
    <div className="update kit" role="status">
      <p>{kit.text}</p>
      {kit.percent !== null && <span>{kit.percent}%</span>}
      <progress max={100} value={kit.percent ?? undefined} aria-label={kit.text} />
    </div>
  );
}

export function Updates({ on, onSwitch }: { on: boolean; onSwitch: (on: boolean) => void }) {
  const { version, update } = useUpdate();
  const busy = update.state === "checking" || update.state === "downloading";
  const text = {
    idle: "", checking: "A procurar…", current: "Tens a versão mais recente.",
    downloading: "version" in update ? `A descarregar a versão ${update.version}…` : "",
    ready: "version" in update ? `A versão ${update.version} está pronta a instalar.` : "",
    failed: "text" in update ? update.text : "",
  }[update.state];
  return (
    <section className="updates">
      <h2>Atualizações</h2>
      <label><input type="checkbox" checked={on} onChange={(e) => onSwitch(e.target.checked)} />Descarregar versões novas e instalá-las ao fechar a app</label>
      <div>
        <button type="button" className="quiet" disabled={busy} onClick={() => void api.checkUpdate()}>Procurar agora</button>
        <span className="note" role="status">{text || `Versão ${version}`}</span>
      </div>
    </section>
  );
}
