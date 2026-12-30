const { invoke } = window.__TAURI__.core;
const page = document.getElementById("page");

/** Makes an element. Texts are never read as HTML. */
function el(tag, props = {}, ...inside) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...inside.filter((i) => i !== null));
  return e;
}
const button = (text, run, className = "") => el("button", { type: "button", textContent: text, className, onclick: run });
const show = (...parts) => page.replaceChildren(...parts.filter(Boolean));

/** One thing at a time, and what went wrong is said on the page. */
async function run(e, busy, work) {
  const pressed = e.currentTarget, before = pressed.textContent;
  page.querySelector(".problem")?.remove();
  const all = [...page.querySelectorAll("button, input")];
  all.forEach((b) => { b.disabled = true; });
  pressed.textContent = busy;
  try { await work(); } catch (problem) {
    all.forEach((b) => { b.disabled = false; });
    pressed.textContent = before;
    page.querySelector("footer").before(el("p", { className: "problem", role: "alert", textContent: String(problem) }));
  }
}
function check(title, note, checked = false) {
  const input = el("input", { type: "checkbox", checked });
  return { input, label: el("label", { className: "check" }, input, el("span", {}, title, note ? el("span", { className: "note", textContent: note }) : null)) };
}

/** The headings, lists and paragraphs of the terms. */
function termsText(text) {
  const box = el("div", { className: "terms", tabIndex: 0, role: "region", ariaLabel: "Termos e condições" });
  for (const line of text.split(/\r?\n/).slice(1).filter((l) => l.trim())) {
    if (line.startsWith("## ")) box.append(el("h2", { textContent: line.slice(3) }));
    else if (line.startsWith("- ")) {
      if (box.lastChild?.tagName !== "UL") box.append(el("ul"));
      box.lastChild.append(el("li", { textContent: line.slice(2) }));
    } else box.append(el("p", { textContent: line }));
  }
  return box;
}

function termsPage(info) {
  const yes = check("Li e aceito os termos e condições");
  const next = button(info.installed ? "Aceitar" : "Aceitar e continuar", () => installPage(info), "main");
  next.disabled = true;
  yes.input.onchange = () => { next.disabled = !yes.input.checked; };
  show(
    el("h1", { textContent: "Termos e condições" }),
    info.installed ? el("p", { textContent: `Já tens a versão ${info.installed}. Para continuares a usar a app, aceita os termos.` }) : null,
    termsText(info.terms),
    yes.label,
    el("footer", {}, button("Não aceito", () => (info.installed ? declinePage(info) : invoke("close")), "left"), next),
  );
}

function declinePage(info) {
  show(
    el("h1", { textContent: "Desinstalar a app?" }),
    el("p", { textContent: "Sem aceitares os termos, não podes usar a app, e ela é desinstalada. Os teus modelos e configurações ficam no computador." }),
    el("footer", {},
      button("Voltar aos termos", () => termsPage(info)),
      button("Não aceito, desinstalar", (e) => run(e, "A desinstalar…", async () => {
        await invoke("start_uninstall", { settings: false, models: false });
        gonePage();
      }), "danger")),
  );
}

function gonePage() {
  document.body.classList.add("gone");
  show(el("h1", { textContent: "Foi desinstalado" }), el("p", { textContent: "Obrigado por teres experimentado." }), el("footer", {}, button("Fechar", () => invoke("close"), "main")));
}

function installPage(info) {
  const update = info.installed;
  const dir = el("input", { value: info.dir, spellcheck: false, ariaLabel: "Pasta" });
  const desktop = check("Criar atalho no ambiente de trabalho", "", true);
  show(
    el("h1", { textContent: update ? (update === info.version ? "Reinstalar" : "Atualizar") : "Instalar" }),
    el("p", { textContent: update ? `Tens a versão ${update}. Vais instalar a ${info.version}. Os teus modelos e configurações ficam como estão.` : "Descreves um objeto, e o Claude modela-o no Blender à tua frente." }),
    el("div", { className: "path" }, dir, button("Escolher", async () => { const chosen = await invoke("choose"); if (chosen) dir.value = chosen; })),
    desktop.label,
    el("p", { className: "note", textContent: "Instala só para ti. Não precisa de administrador." }),
    el("footer", {},
      update ? button("Desinstalar", () => uninstallPage(info), "left") : null,
      button("Cancelar", () => invoke("close")),
      button(update ? "Continuar" : "Instalar", (e) => run(e, "A instalar…", async () => {
        await invoke("start_install", { dir: dir.value.trim(), desktop: desktop.input.checked, accepted: true });
        donePage(await invoke("info"));
      }), "main")),
  );
}

function donePage(info) {
  const missing = info.needs.some((n) => !n.found);
  show(
    el("h1", { textContent: "Está instalado" }),
    el("p", { textContent: missing ? "Para modelar, ainda precisas do que está a amarelo:" : "Tens tudo o que a app precisa para modelar:" }),
    el("ul", {}, ...info.needs.map((n) => el("li", { className: n.found ? "found" : "" },
      el("span", {}, el("strong", { textContent: n.name }), el("span", { className: "note", textContent: `, ${n.why}` })),
      n.found ? el("span", { className: "note", textContent: "Encontrado" }) : button("Obter", () => invoke("open_link", { link: n.link }), "link")))),
    el("p", { className: "note", textContent: "O Blender portátil, com o addon e o servidor MCP, vem com a app. Ela descarrega-o quando a abres pela primeira vez: cerca de 430 MB." }),
    el("footer", {},
      missing ? button("Verificar outra vez", (e) => run(e, "A verificar…", async () => donePage(await invoke("info"))), "left") : null,
      button("Fechar", () => invoke("close")),
      button("Abrir a app", (e) => run(e, "A abrir…", () => invoke("launch")), "main")),
  );
}

function uninstallPage(info) {
  const settings = check("Apagar também as configurações", "Inclui os agents, skills e perfis que mudaste ou criaste.");
  const models = check("Apagar também os meus modelos", info.models ?? "");
  show(
    el("h1", { textContent: "Desinstalar" }),
    el("p", { textContent: "A app sai do computador. Os teus modelos e configurações ficam, a não ser que escolhas o contrário." }),
    settings.label,
    info.models ? models.label : null,
    el("p", { className: "note", textContent: "O que apagares aqui vai para a Reciclagem." }),
    el("footer", {},
      button("Cancelar", () => invoke("close")),
      button("Desinstalar", (e) => run(e, "A desinstalar…", async () => {
        await invoke("start_uninstall", { settings: settings.input.checked, models: models.input.checked });
        gonePage();
      }), "danger")),
  );
}

invoke("info").then((info) => (info.uninstall ? uninstallPage : info.terms ? termsPage : installPage)(info),
  (problem) => show(el("p", { className: "problem", textContent: String(problem) }), el("footer", {}, button("Fechar", () => invoke("close")))));
