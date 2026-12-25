// Installs without a window, looks at what is there, and uninstalls. Only for machines without the app.
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const windows = process.platform === "win32";
const setup = resolve(process.argv[2]);
const dir = join(mkdtempSync(join(tmpdir(), "kinetics ")), "Scalipic 3D Kinetics");
const local = windows ? process.env.LOCALAPPDATA : join(homedir(), ".local/share");
const note = join(local, "com.scalipic.kinetics3d.setup/installed.json");
const menu = windows ? join(process.env.APPDATA, "Microsoft/Windows/Start Menu/Programs/Scalipic 3D Kinetics.lnk") : join(local, "applications/scalipic-3d-kinetics.desktop");
const app = join(dir, windows ? "scalipic-3d-kinetics.exe" : "scalipic-3d-kinetics");
const remover = join(dir, windows ? "uninstall.exe" : "uninstall");
const listed = () => { try { execFileSync("reg", ["query", "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Scalipic3DKinetics"], { stdio: "ignore" }); return true; } catch { return false; } };
const must = (fine, what) => { if (!fine) { console.error("FAILED:", what); process.exit(1); } console.log("ok:", what); };

must(!existsSync(note), "nothing is installed yet");
execFileSync(setup, ["--silent", "--dir", dir], { stdio: "inherit" });
must(existsSync(app) && existsSync(remover), "the app and its uninstaller are there");
must(existsSync(menu), "the app is in the menu");
if (windows) must(listed(), "Windows lists the app");
else execFileSync("desktop-file-validate", [menu], { stdio: "inherit" });
execFileSync(setup, ["--silent", "--dir", dir], { stdio: "inherit" });
must(existsSync(app), "installing again works");
execFileSync(setup, ["--update"], { stdio: "inherit" });
must(existsSync(app) && existsSync(menu), "updating keeps the app where it is");

const mine = join(dir, "mine.txt");
writeFileSync(mine, "of the user");
execFileSync(remover, ["--uninstall", "--silent"], { stdio: "inherit" });
for (let i = 0; i < 40 && existsSync(note); i++) await sleep(500);
must(!existsSync(app) && !existsSync(remover), "the programs are gone");
must(!existsSync(menu) && !existsSync(note), "the menu entry is gone");
if (windows) must(!listed(), "Windows doesn't list it any more");
must(existsSync(mine), "a file of the user in that folder stays");
