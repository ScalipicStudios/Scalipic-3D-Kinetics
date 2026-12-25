import { useEffect, useRef, useState } from "react";
import { api } from "./api";

export type Reference = { key: number; url: string; data: string };
let next = 0;

/** Claude sees nothing finer than this, and smaller images get there sooner. */
const LONGEST = 1568;

/** References of a model that is there already. */
export const again = (id: string, files: string[]) => Promise.all(files.map(async (f) => shrink(new File([await api.file(id, f)], f))));

async function shrink(file: File): Promise<Reference> {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, LONGEST / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(bitmap.width * scale));
  canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  const pen = canvas.getContext("2d")!;
  pen.fillStyle = "#fff";
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const url = canvas.toDataURL("image/jpeg", 0.9);
  return { key: next++, url, data: url.slice(url.indexOf(",") + 1) };
}

export function useReferences(onProblem: (text: string) => void, first: Reference[] = []) {
  const [items, setItems] = useState(first);
  const add = async (files: Iterable<File>) => {
    for (const file of files) {
      if (!file.type.startsWith("image/")) continue;
      try {
        const image = await shrink(file);
        setItems((all) => (all.length < 8 ? [...all, image] : all));
      } catch {
        onProblem(`Não consegui ler ${file.name}.`);
      }
    }
  };
  return {
    items,
    add,
    remove: (key: number) => setItems((all) => all.filter((i) => i.key !== key)),
    clear: () => setItems([]),
    onPaste: (e: React.ClipboardEvent) => void add(e.clipboardData.files),
  };
}

export function References({ of, compact }: { of: ReturnType<typeof useReferences>; compact?: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  return (
    <div
      className={`references ${compact ? "compact" : ""} ${over ? "over" : ""}`}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); void of.add(e.dataTransfer.files); }}
    >
      {of.items.map((i) => (
        <button key={i.key} type="button" className="thumb" title="Retirar" aria-label="Retirar imagem" onClick={() => of.remove(i.key)}>
          <img src={i.url} alt="" />
        </button>
      ))}
      <button type="button" className="add" onClick={() => input.current?.click()}>
        {compact ? "Imagem" : of.items.length ? "Mais imagens" : "Escolher imagens, ou arrastar para aqui"}
      </button>
      <input ref={input} type="file" accept="image/*" multiple hidden onChange={(e) => { void of.add([...(e.target.files ?? [])]); e.target.value = ""; }} />
    </div>
  );
}

/** A picture kept with a model. `version` changes when the file does. */
export function Picture({ id, file, version, alt }: { id: string; file: string; version?: number; alt: string }) {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    let made: string | undefined;
    let gone = false;
    api.file(id, file).then((data) => {
      if (gone || !data.byteLength) return;
      made = URL.createObjectURL(new Blob([data]));
      setUrl(made);
    }, () => {});
    return () => { gone = true; if (made) URL.revokeObjectURL(made); setUrl(undefined); };
  }, [id, file, version]);
  return url ? <img src={url} alt={alt} /> : <span className="nothing" />;
}
