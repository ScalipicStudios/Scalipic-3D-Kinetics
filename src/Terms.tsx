import { useEffect, useState, type ReactNode } from "react";
import { api } from "./api";
import { TitleBar } from "./TitleBar";

type Part = { kind: "h2" | "p"; text: string } | { kind: "ul"; items: string[] };

/** The headings, lists and paragraphs of the terms, without their title. */
function parts(text: string) {
  const all: Part[] = [];
  for (const line of text.split(/\r?\n/).slice(1).filter((l) => l.trim())) {
    const last = all.at(-1);
    if (line.startsWith("## ")) all.push({ kind: "h2", text: line.slice(3) });
    else if (!line.startsWith("- ")) all.push({ kind: "p", text: line });
    else if (last?.kind === "ul") last.items.push(line.slice(2));
    else all.push({ kind: "ul", items: [line.slice(2)] });
  }
  return all;
}

/** Nothing of the app is there until its terms are accepted, also after an update that came by itself. */
export function Terms({ children }: { children: ReactNode }) {
  const [text, setText] = useState<string | null>();
  const [yes, setYes] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  useEffect(() => void api.terms().then(setText, (e) => { setText(""); setProblem(String(e)); }), []);
  if (text === null) return children;

  const run = (work: () => Promise<void>) => {
    setBusy(true);
    setProblem("");
    work().catch((e) => setProblem(String(e))).finally(() => setBusy(false));
  };
  return (
    <>
      <TitleBar><span className="brand" data-tauri-drag-region>Scalipic 3D Kinetics</span></TitleBar>
      <div className="content">
        {text !== undefined && (leaving ? (
          <main className="terms leaving">
            <h1>Desinstalar a app?</h1>
            <p>Sem aceitares os termos, não podes usar a app. Ela fecha e é desinstalada. Os teus modelos e configurações ficam no computador.</p>
            {problem && <p className="problem" role="alert">{problem}</p>}
            <footer>
              <button type="button" className="quiet" disabled={busy} onClick={() => setLeaving(false)}>Voltar aos termos</button>
              <button type="button" className="danger" disabled={busy} onClick={() => run(api.declineTerms)}>Não aceito, desinstalar</button>
            </footer>
          </main>
        ) : (
          <main className="terms">
            <h1>Termos e condições</h1>
            <p>Para usares a app, lê e aceita os termos.</p>
            <div className="text" tabIndex={0} role="region" aria-label="Termos e condições">
              {parts(text).map((p, i) => p.kind === "ul" ? <ul key={i}>{p.items.map((t) => <li key={t}>{t}</li>)}</ul> : <p.kind key={i}>{p.text}</p.kind>)}
            </div>
            {problem && <p className="problem" role="alert">{problem}</p>}
            <footer>
              <label><input type="checkbox" checked={yes} onChange={(e) => setYes(e.target.checked)} />Li e aceito os termos e condições</label>
              <button type="button" className="quiet" disabled={busy} onClick={() => setLeaving(true)}>Não aceito</button>
              <button type="button" className="main" disabled={busy || !yes} onClick={() => run(async () => { await api.acceptTerms(); setText(null); })}>Aceitar</button>
            </footer>
          </main>
        ))}
      </div>
    </>
  );
}
