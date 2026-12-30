import { useEffect, useRef, useState } from "react";
import { api, crafts, statusText, type Model } from "./api";
import { Picture, References, useReferences } from "./images";
import { TitleBar } from "./TitleBar";

/** What something new is made of: one character for a skeleton, any number of models for an animation. */
export type Begin = { craft: "rig" | "animation"; from: string[] };

/** Only what is finished can be used, and what has a skeleton comes first where it matters. */
export const usable = (models: Model[], craft: "rig" | "animation") =>
  models.filter((m) => m.stats && m.status !== "working" && (m.craft === "model" || (craft === "animation" && m.craft === "rig")));

export function Picker({ models, chosen, several, onChange }: { models: Model[]; chosen: string[]; several: boolean; onChange: (ids: string[]) => void }) {
  return (
    <div className="picker">
      {models.map((m) => (
        <label key={m.id}>
          <input
            type={several ? "checkbox" : "radio"} name="from" checked={chosen.includes(m.id)}
            onChange={() => onChange(!several ? [m.id] : chosen.includes(m.id) ? chosen.filter((c) => c !== m.id) : [...chosen, m.id])}
          />
          <span className="shot"><Picture id={m.id} file="preview.png" version={m.updated} alt="" /></span>
          <span className="name">{m.name}</span>
          {m.craft === "rig" && <span className="has">Com esqueleto</span>}
        </label>
      ))}
    </div>
  );
}

const texts = {
  rig: {
    title: "Novo rig", which: "Que personagem?", none: "Ainda não há personagens acabadas na Biblioteca. Cria primeiro uma, com dois braços e duas pernas.",
    ask: "Alguma coisa a ter em conta? (opcional)", hint: "O capacete não se mexe, a capa deve dobrar, a boca abre pouco.", start: "Criar esqueleto",
    note: "Todas as personagens ficam com o mesmo esqueleto e os mesmos nomes de bones, com olhos, pálpebras, maxilar e lábios. Assim, uma animação serve em todas.",
  },
  animation: {
    title: "Nova animação", which: "Que objetos entram?", none: "Ainda não há modelos acabados na Biblioteca. Cria primeiro os objetos que queres animar.",
    ask: "O que acontece?", hint: "O soldado entra a andar, para ao pé da mesa, acena e a caneca cai ao chão.", start: "Começar a animar",
    note: "Para andar ou gesticular, uma personagem precisa de esqueleto. Faz-lhe primeiro um em Rigging.",
  },
};

export function Compose({ begin, models, busy, onMade, onClose }: { begin: Begin; models: Model[]; busy: boolean; onMade: (model: Model) => void; onClose: () => void }) {
  const { craft } = begin;
  const say = texts[craft];
  const dialog = useRef<HTMLDialogElement>(null);
  const [from, setFrom] = useState(begin.from);
  const [name, setName] = useState<string>();
  const [text, setText] = useState("");
  const [problem, setProblem] = useState("");
  const [sending, setSending] = useState(false);
  const references = useReferences(setProblem);
  useEffect(() => dialog.current?.showModal(), []);

  const all = usable(models, craft);
  const first = all.find((m) => m.id === from[0]);
  // A rig is called after its character until the user says otherwise.
  const called = name ?? (craft === "rig" ? first?.name ?? "" : "");
  const ready = from.length > 0 && called.trim() && (craft === "rig" || text.trim());

  const make = async (e: React.FormEvent) => {
    e.preventDefault();
    setSending(true);
    setProblem("");
    try {
      onMade(await api.createFrom(craft, called, text, references.items.map((i) => i.data), from));
    } catch (e) {
      setProblem(String(e));
      setSending(false);
    }
  };

  return (
    <dialog ref={dialog} className="new" onClose={onClose} aria-labelledby="compose-title">
      <form onSubmit={make} onPaste={references.onPaste}>
        <h2 id="compose-title">{say.title}</h2>
        <fieldset className="field">
          <legend>{say.which}</legend>
          {all.length ? <Picker models={all} chosen={from} several={craft === "animation"} onChange={setFrom} /> : <p className="note">{say.none}</p>}
        </fieldset>
        <p className="note">{say.note}</p>
        <label>
          Nome
          <input autoComplete="off" value={called} maxLength={80} onChange={(e) => setName(e.target.value)} placeholder={craft === "rig" ? "Soldado" : "Chegada ao acampamento"} />
        </label>
        <label>
          {say.ask}
          <textarea rows={craft === "rig" ? 2 : 4} value={text} onChange={(e) => setText(e.target.value)} placeholder={say.hint} />
        </label>
        {craft === "animation" && (
          <div className="field">
            <span>Imagens de referência</span>
            <References of={references} />
          </div>
        )}
        {busy && <p className="note">Há outro trabalho em curso. Este pode começar quando ele acabar.</p>}
        {problem && <p className="problem" role="alert">{problem}</p>}
        <footer>
          <button type="button" className="quiet" onClick={() => dialog.current?.close()}>Cancelar</button>
          <button className="main" disabled={busy || sending || !ready}>{say.start}</button>
        </footer>
      </form>
      <TitleBar />
    </dialog>
  );
}

/** More objects for an animation that is there already. */
export function Join({ models, chosen, onChoose, onClose }: { models: Model[]; chosen: string[]; onChoose: (ids: string[]) => void; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [ids, setIds] = useState(chosen);
  useEffect(() => dialog.current?.showModal(), []);
  return (
    <dialog ref={dialog} className="new" onClose={onClose} aria-labelledby="join-title">
      <form onSubmit={(e) => { e.preventDefault(); onChoose(ids); dialog.current?.close(); }}>
        <h2 id="join-title">Juntar objetos</h2>
        {models.length ? <Picker models={models} chosen={ids} several onChange={setIds} /> : <p className="note">Todos os objetos acabados da Biblioteca já estão nesta animação.</p>}
        <footer>
          <button type="button" className="quiet" onClick={() => dialog.current?.close()}>Cancelar</button>
          <button className="main" disabled={!models.length}>Juntar</button>
        </footer>
      </form>
      <TitleBar />
    </dialog>
  );
}

/** The library, or only the rigs or animations. */
export function Works({ craft, models, pictures, onOpen, onNew }: { craft: "rig" | "animation"; models?: Model[]; pictures: Record<string, string>; onOpen: (id: string) => void; onNew: () => void }) {
  const own = models?.filter((m) => m.craft === craft);
  return (
    <>
      <header>
        <h1>{crafts[craft].page}</h1>
        <button type="button" className="main" onClick={onNew}>{texts[craft].title}</button>
      </header>
      {own?.length === 0 && (
        <div className="empty">
          <p>{craft === "rig"
            ? "Escolhe uma personagem e o Claude dá-lhe um esqueleto, com olhos e boca. É sempre o mesmo, por isso qualquer animação serve em todas."
            : "Junta objetos da Biblioteca, conta o que acontece, e o Claude anima a cena. Cada objeto fica também com a sua animação em separado."}</p>
          <button type="button" className="main" onClick={onNew}>{craft === "rig" ? "Criar o primeiro rig" : "Criar a primeira animação"}</button>
        </div>
      )}
      <ul>{own?.map((m) => <li key={m.id}><Card model={m} picture={pictures[m.id]} onOpen={onOpen} note={facts(m)} /></li>)}</ul>
    </>
  );
}

const facts = ({ craft, stats }: Model) => {
  if (!stats) return undefined;
  if (craft === "rig") return stats.bones ? `${stats.bones} bones` : undefined;
  return stats.length ? `${stats.length.toLocaleString("pt", { maximumFractionDigits: 1 })} s` : undefined;
};

export function Card({ model: m, picture, note, onOpen }: { model: Model; picture?: string; note?: string; onOpen: (id: string) => void }) {
  return (
    <button type="button" className="model" onClick={() => onOpen(m.id)}>
      <span className="picture">
        {picture ? <img src={`data:image/png;base64,${picture}`} alt="" /> : <Picture id={m.id} file="preview.png" version={m.status === "working" ? 0 : m.updated} alt="" />}
      </span>
      <span className="name">{m.name}</span>
      <span className={`status ${m.status}`}>{m.status === "working" ? crafts[m.craft].working : statusText[m.status]}</span>
      {note && <span className="look">{note}</span>}
    </button>
  );
}
