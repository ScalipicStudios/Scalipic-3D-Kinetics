import { useCallback, useEffect, useState } from "react";
import { api, type Found, type Program, type ProgramKind, type Settings } from "./api";
import { PathField } from "./Connections";
import { Updates } from "./Updates";

const programs: { kind: ProgramKind; name: string; about: string }[] = [
  { kind: "claude", name: "Claude Code", about: "Usa a tua conta Claude. Nunca usa API keys." },
  { kind: "openclaude", name: "OpenClaude", about: "Usa o fornecedor e o modelo que configuraste nele." },
  { kind: "opencode", name: "OpenCode", about: "Usa o fornecedor e o modelo que configuraste nele." },
  { kind: "other", name: "Outro programa", about: "Tem de aceitar as mesmas opções do Claude Code." },
];

export function Options({ onChange }: { onChange: () => void }) {
  const [settings, setSettings] = useState<Settings>();
  const [found, setFound] = useState<Found[]>();
  const [problems, setProblems] = useState<string[]>();
  const [folder, setFolder] = useState("");

  const check = useCallback(async () => { const s = await api.setup(); setProblems(s.problems); setFolder(s.folder); }, []);
  const detect = useCallback(() => { setFound(undefined); void api.findPrograms().then(setFound); }, []);
  useEffect(() => { void api.settings().then(setSettings); detect(); void check(); }, [check, detect]);

  const change = (part: Partial<Program>) => settings && save({ ...settings, program: { ...settings.program, ...part } });
  const save = async (next: Settings) => {
    setSettings(next);
    try { await api.saveSettings(next); await check(); onChange(); } catch (e) { setProblems([String(e)]); }
  };
  if (!settings) return null;
  const { program } = settings;

  return (
    <div className="page">
      <header>
        <h1>Configurações</h1>
        <button type="button" className="quiet" disabled={!found} onClick={detect}>{found ? "Detetar outra vez" : "A detetar…"}</button>
      </header>
      <p className="about">Escolhe o programa que faz os modelos. A app corre o que tens instalado neste computador.</p>
      <fieldset className="programs">
        <legend className="unseen">Programa</legend>
        {programs.map(({ kind, name, about }) => {
          const here = found?.find((f) => f.kind === kind);
          const chosen = program.kind === kind;
          return (
            <div key={kind} className={chosen ? "program chosen" : "program"}>
              <label>
                <input type="radio" name="program" checked={chosen} onChange={() => change({ kind, path: "", model: "" })} />
                <span><span className="name">{name}</span><span className="note">{about}</span></span>
                {kind !== "other" && <span className="note where">{!found ? "A detetar…" : here?.path ? here.version ?? "Encontrado" : "Não encontrado"}</span>}
              </label>
              {chosen && (
                <div className="fields">
                  <PathField label="Onde está" value={program.path} empty={here?.path ?? "Escolhe o programa"} onSave={(path) => change({ path })} />
                  <PathField label="Modelo" value={program.model} empty={kind === "claude" ? "opus" : kind === "opencode" ? "O dele, ou fornecedor/modelo" : "O dele"} onSave={(model) => change({ model })} plain />
                </div>
              )}
            </div>
          );
        })}
      </fieldset>
      {problems?.map((p) => <p key={p} className="problem" role="alert">{p}</p>)}
      {problems?.length === 0 && <p className="fine">Está tudo pronto para modelar.</p>}
      {folder && <p className="note">Os modelos ficam em {folder}</p>}
      <Updates on={settings.updates} onSwitch={(updates) => save({ ...settings, updates })} />
    </div>
  );
}
