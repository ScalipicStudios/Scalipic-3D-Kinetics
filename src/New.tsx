import { TitleBar } from "./TitleBar";
import { useEffect, useRef, useState } from "react";
import { api, type Guide, type Model } from "./api";
import { References, useReferences, type Reference } from "./images";
import { ProfileCards, remembered } from "./Profiles";

/** What to start from, when a model is made again in another look. */
export type Start = { name: string; text: string; references: Reference[]; profile: string | null };

export function New({ busy, profiles, start, onMade, onClose }: { busy: boolean; profiles: Guide[]; start?: Start; onMade: (model: Model) => void; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [name, setName] = useState(start?.name ?? "");
  const [text, setText] = useState(start?.text ?? "");
  const [problem, setProblem] = useState("");
  const [sending, setSending] = useState(false);
  const references = useReferences(setProblem, start?.references);
  const [profile, setProfile] = useState(() => start ? start.profile : remembered.get(profiles));
  useEffect(() => dialog.current?.showModal(), []);

  const make = async (e: React.FormEvent) => {
    e.preventDefault();
    setSending(true);
    setProblem("");
    remembered.set(profile);
    try {
      onMade(await api.create(name, text, references.items.map((i) => i.data), profile));
    } catch (e) {
      setProblem(String(e));
      setSending(false);
    }
  };

  return (
    <dialog ref={dialog} className="new" onClose={onClose} aria-labelledby="new-title">
      <form onSubmit={make} onPaste={references.onPaste}>
        <h2 id="new-title">{start ? "Refazer noutro perfil" : "Novo modelo"}</h2>
        <label>
          Nome
          <input autoFocus autoComplete="off" value={name} maxLength={80} onChange={(e) => setName(e.target.value)} placeholder="Lanterna de mineiro" />
        </label>
        <ProfileCards all={profiles} chosen={profile} onChoose={setProfile} />
        <label>
          Como queres o modelo?
          <textarea rows={5} value={text} onChange={(e) => setText(e.target.value)} placeholder="Forma, tamanho, materiais, estilo, para que serve. Quanto mais concreto, mais perto fica." />
        </label>
        <div className="field">
          <span>Imagens de referência</span>
          <References of={references} />
        </div>
        {busy && <p className="note">Há outro modelo a ser feito. Este pode começar quando ele acabar.</p>}
        {problem && <p className="problem" role="alert">{problem}</p>}
        <footer>
          <button type="button" className="quiet" onClick={() => dialog.current?.close()}>Cancelar</button>
          <button className="main" disabled={busy || sending || !name.trim() || !text.trim()}>Começar a modelar</button>
        </footer>
      </form>
      {/* What is behind a dialog can't be clicked, and the window must still move and close. */}
      <TitleBar />
    </dialog>
  );
}
