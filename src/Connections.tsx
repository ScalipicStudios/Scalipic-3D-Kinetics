import { useCallback, useEffect, useState } from "react";
import { api, engineName, type Connection, type EngineId, type Mode, type Settings, type State } from "./api";

type Id = "blender" | EngineId;
const modes: [Mode, string][] = [["auto", "Automático"], ["manual", "Manual"], ["off", "Desligado"]];
const what: Record<Id, Record<Mode, string>> = {
  blender: { auto: "A app abre o Blender quando o Claude precisa dele.", manual: "Só trabalha com o Blender que abriste em \"Abrir no Blender\".", off: "Não se modela. A biblioteca continua a funcionar." },
  unity: { auto: "Cada modelo pronto vai logo para o projeto, em FBX.", manual: "Envias tu, no botão \"Enviar para o Unity\" do modelo.", off: "Nada é enviado." },
  unreal: { auto: "Cada modelo pronto vai logo para o projeto, em FBX.", manual: "Envias tu, no botão \"Enviar para o Unreal\" do modelo.", off: "Nada é enviado." },
  godot: { auto: "Cada modelo pronto vai logo para o projeto, em GLB.", manual: "Envias tu, no botão \"Enviar para o Godot\" do modelo.", off: "Nada é enviado." },
};
const help: Record<Id, string> = {
  blender: "O addon MCP for Blender tem de estar instalado. A app trata da ligação.",
  unity: "Instala o pacote MCP for Unity no projeto, abre Window > MCP for Unity e inicia o servidor HTTP. O endereço está nessa janela.",
  unreal: "Precisa do Unreal 5.8 ou mais recente. Em Edit > Plugins ativa Unreal MCP e All Toolsets, e liga o servidor em Editor Preferences > Model Context Protocol.",
  godot: "Precisa do Node.js. O servidor abre com o comando em baixo, e o Godot importa o modelo quando voltas ao editor.",
};
const stateName = { connected: "Ligado", waiting: "Em espera", missing: "Sem ligação", off: "Desligado", checking: "A verificar" };

export function Connections() {
  const [settings, setSettings] = useState<Settings>();
  const [states, setStates] = useState<Partial<Record<Id, State>>>({});
  const [problem, setProblem] = useState("");

  const check = useCallback(async (id: Id) => {
    setStates((all) => ({ ...all, [id]: undefined }));
    const state = await api.checkConnection(id === "blender" ? null : id);
    setStates((all) => ({ ...all, [id]: state }));
  }, []);
  const ids: Id[] = ["blender", "unity", "unreal", "godot"];
  useEffect(() => {
    void api.settings().then(setSettings);
    for (const id of ["blender", "unity", "unreal", "godot"] as Id[]) void check(id);
  }, [check]);

  const change = async (id: Id, part: Partial<Connection>) => {
    if (!settings) return;
    const next = { ...settings, [id]: { ...settings[id], ...part } };
    setSettings(next);
    setProblem("");
    try { await api.saveSettings(next); await check(id); } catch (e) { setProblem(String(e)); }
  };

  return (
    <div className="page">
      <header>
        <h1>MCP Connections</h1>
        <button type="button" className="quiet" onClick={() => ids.forEach((id) => void check(id))}>Verificar tudo</button>
      </header>
      <p className="about">O Blender faz os modelos. Os motores de jogo recebem-nos já prontos.</p>
      {problem && <p className="problem" role="alert">{problem}</p>}
      {settings && ids.map((id) => {
        const with_ = settings[id];
        const state = states[id];
        const seen = state?.state ?? "checking";
        return (
          <section key={id} className="connection" aria-labelledby={`c-${id}`}>
            <div>
              <h2 id={`c-${id}`}>{id === "blender" ? "Blender" : engineName[id]}</h2>
              <p className={`link ${seen}`}>{stateName[seen]}</p>
              {state && state.state !== "off" && state.text !== stateName[seen] && <p className="note">{state.text.replace("Ligado, com", "Com")}</p>}
            </div>
            <div className="fields">
              <fieldset className="modes">
                <legend>Execução</legend>
                {modes.map(([mode, name]) => (
                  <label key={mode}><input type="radio" name={`mode-${id}`} checked={with_.mode === mode} onChange={() => change(id, { mode })} />{name}</label>
                ))}
              </fieldset>
              <p className="note">{what[id][with_.mode]}</p>
              {with_.mode !== "off" && (
                <>
                  {id === "blender"
                    ? <PathField label="Programa" value={with_.server} empty="O Blender portátil da app" onSave={(server) => change(id, { server })} />
                    : <>
                        <PathField label="Servidor MCP" value={with_.server} empty="Endereço ou comando" onSave={(server) => change(id, { server })} plain />
                        <PathField label="Pasta do projeto" value={with_.project} empty="Escolhe o projeto que recebe os modelos" onSave={(project) => change(id, { project })} folder />
                      </>}
                  <p className="note">{help[id]}</p>
                </>
              )}
            </div>
          </section>
        );
      })}
    </div>
  );
}

type Field = { label: string; value: string; empty: string; onSave: (value: string) => void; folder?: boolean; plain?: boolean };

/** Saved when the user leaves it or presses Enter. */
export function PathField({ label, value, empty, onSave, folder = false, plain }: Field) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  const save = (next: string) => { if (next.trim() !== value) onSave(next.trim()); };
  return (
    <label className="path">
      <span>{label}</span>
      <input value={text} placeholder={empty} spellCheck={false} onChange={(e) => setText(e.target.value)} onBlur={() => save(text)} onKeyDown={(e) => { if (e.key === "Enter") save(text); }} />
      {!plain && <button type="button" className="quiet" onClick={async (e) => { e.preventDefault(); const path = await api.choose(folder); if (path) save(path); }}>Escolher</button>}
    </label>
  );
}
