import { useCallback, useEffect, useState } from "react";
import { api, type Guide, type GuideKind } from "./api";

const words = {
  profiles: { title: "Perfis", one: "perfil", fresh: "Novo perfil", about: "O aspeto e o fim de cada modelo. Escolhes um ao criar o modelo, e a equipa toda trabalha para ele." },
  agents: { title: "Agents", one: "agente", fresh: "Novo agente", about: "A equipa que trabalha em cada modelo. Todos os que estão aqui entram em todas as sessões." },
  skills: { title: "Skills", one: "skill", fresh: "Nova skill", about: "As técnicas da equipa. Todas as que estão aqui entram em todas as sessões." },
};
const template = (name: string, kind: GuideKind) => `---\nname: ${name}\n${kind === "profiles" ? `title: ${name}\n` : ""}description: Para que serve e quando deve ser usado.\n---\n\nEscreve aqui como o Claude deve trabalhar.\n`;

export function Guides({ kind }: { kind: GuideKind }) {
  const say = words[kind];
  const [all, setAll] = useState<Guide[]>([]);
  const [open, setOpen] = useState<string>();
  const [text, setText] = useState("");
  const [saved, setSaved] = useState("");
  const [name, setName] = useState<string>();
  const [asking, setAsking] = useState<"delete" | "restore">();
  const [problem, setProblem] = useState("");

  const refresh = useCallback(() => api.guides(kind).then(setAll), [kind]);
  useEffect(() => { void refresh(); }, [refresh]);
  const act = async (run: () => Promise<unknown>) => {
    setProblem("");
    try { await run(); await refresh(); return true; } catch (e) { setProblem(String(e)); return false; }
  };
  const show = (guide: string) => act(async () => {
    const found = await api.readGuide(kind, guide);
    setOpen(guide); setText(found); setSaved(found); setAsking(undefined); setName(undefined);
  });
  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    const wanted = (name ?? "").trim();
    if (all.some((g) => g.name === wanted)) return setProblem("Já existe um com este nome.");
    if (await act(() => api.saveGuide(kind, wanted, template(wanted, kind)))) await show(wanted);
  };
  const shown = all.find((g) => g.name === open);
  const changed = text !== saved;

  return (
    <div className="page">
      <header>
        <h1>{say.title}</h1>
        <button type="button" className="main" onClick={() => { setName(""); setProblem(""); }}>{say.fresh}</button>
      </header>
      <p className="about">{say.about}</p>
      {name !== undefined && (
        <form className="line" onSubmit={create}>
          <input autoFocus aria-label="Nome" placeholder="nome-com-hifenes" value={name} onChange={(e) => setName(e.target.value)} />
          <button className="main" disabled={!name.trim()}>Criar</button>
          <button type="button" className="quiet" onClick={() => setName(undefined)}>Cancelar</button>
        </form>
      )}
      {problem && <p className="problem" role="alert">{problem}</p>}
      <div className="guides">
        <ul>
          {all.map((g) => (
            <li key={g.name} className={g.name === open ? "open" : ""}>
              <button type="button" className="guide" disabled={changed && g.name !== open} onClick={() => show(g.name)}>
                <span className="name">{g.title || g.name}</span>
                <span className="note">{g.description}</span>
              </button>
            </li>
          ))}
        </ul>
        {shown ? (
          <section className="editor" aria-label={shown.name}>
            <textarea spellCheck={false} aria-label={`Texto de ${shown.name}`} value={text} onChange={(e) => setText(e.target.value)} />
            <footer>
              {asking ? (
                <>
                  <span>{asking === "delete" ? "Mover para a Reciclagem?" : "Voltar ao texto original? O atual vai para a Reciclagem."}</span>
                  <button type="button" className="danger" onClick={async () => {
                    const gone = asking === "delete";
                    if (await act(() => (gone ? api.deleteGuide : api.restoreGuide)(kind, shown.name))) { if (gone) { setOpen(undefined); setSaved(text); } else await show(shown.name); }
                    setAsking(undefined);
                  }}>{asking === "delete" ? "Mover" : "Repor"}</button>
                  <button type="button" className="quiet" onClick={() => setAsking(undefined)}>Manter</button>
                </>
              ) : (
                <>
                  <button type="button" className="quiet" onClick={() => setAsking("delete")}>Apagar</button>
                  {shown.original && <button type="button" className="quiet" onClick={() => setAsking("restore")}>Repor original</button>}
                  <span className="space" />
                  {changed && <button type="button" className="quiet" onClick={() => setText(saved)}>Desfazer</button>}
                  <button type="button" className="main" disabled={!changed} onClick={async () => { if (await act(() => api.saveGuide(kind, shown.name, text))) setSaved(text); }}>{changed ? "Guardar" : "Guardado"}</button>
                </>
              )}
            </footer>
          </section>
        ) : <p className="note pick">Escolhe {kind === "skills" ? "uma skill" : `um ${say.one}`} para ler ou mudar o texto.</p>}
      </div>
    </div>
  );
}
