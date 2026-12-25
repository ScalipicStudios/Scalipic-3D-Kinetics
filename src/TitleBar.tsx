import { getCurrentWindow } from "@tauri-apps/api/window";
import { useEffect, useState, type ReactNode } from "react";

const shapes = {
  minimize: "M1 5.5h9",
  maximize: "M1.5 1.5h8v8h-8z",
  restore: "M1.5 3.5h6v6h-6zM3.5 3.5v-2h6v6h-2",
  close: "M1.5 1.5l8 8M9.5 1.5l-8 8",
};

function WindowButton({ shape, name, run }: { shape: keyof typeof shapes; name: string; run: () => Promise<void> }) {
  return (
    <button type="button" className={shape} aria-label={name} title={name} onClick={() => void run()}>
      <svg width="11" height="11" viewBox="0 0 11 11" fill="none" stroke="currentColor" aria-hidden="true"><path d={shapes[shape]} /></svg>
    </button>
  );
}

/** In the place of the bar of the system: moves the window, and double click maximizes it. */
export function TitleBar({ children }: { children?: ReactNode }) {
  const app = getCurrentWindow();
  const [full, setFull] = useState(false);
  useEffect(() => {
    const look = () => void app.isMaximized().then(setFull);
    look();
    const listener = app.onResized(look);
    return () => void listener.then((stop) => stop());
  }, []);
  return (
    <div className="titlebar" data-tauri-drag-region>
      {children}
      <div className="window-buttons" role="group" aria-label="Janela">
        <WindowButton shape="minimize" name="Minimizar" run={() => app.minimize()} />
        <WindowButton shape={full ? "restore" : "maximize"} name={full ? "Restaurar" : "Maximizar"} run={() => app.toggleMaximize()} />
        <WindowButton shape="close" name="Fechar" run={() => app.close()} />
      </div>
    </div>
  );
}
