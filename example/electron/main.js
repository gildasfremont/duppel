// The example app built with Electron: the same interface and the same contract as the Swift one, with a core in JavaScript.
//
//     electron .                                                the app
//     electron . --banc --data <taches.json> --time <ISO 8601>  hidden, on made-up data, at a frozen time
//
// One channel per object and per action (ipcMain.handle), named as in the contract, as in any Electron app. An object that
// changes goes out to every window, on a channel named after it.
const { app, BrowserWindow, ipcMain, shell } = require("electron");
const fs = require("fs");
const path = require("path");
const duppel = require("../../methode/pont-electron");
const { Tasks, Rejected, WATCHED, ACTIONS } = require("./coeur");

const option = (name) => { const i = process.argv.indexOf(name); return i >= 0 ? process.argv[i + 1] : undefined; };
const data = option("--data") && JSON.parse(fs.readFileSync(option("--data"), "utf8"));
const time = option("--time");
if (duppel.essai() && (!data || !time)) {
  console.error("--banc needs --data and --time");
  process.exit(64);
}

/// The first day of the week, from the system's language: 1 for Sunday, 2 for Monday. The object is ambient, and no check judges
/// it.
const firstDay = () => { try { return (new Intl.Locale(app.getLocale()).getWeekInfo?.().firstDay % 7) + 1 || 2; } catch { return 2; } };

let core;
const page = (name) => path.join(__dirname, "interface", name);

/// Run an action, then send again whatever it changed. A rejected action changes nothing.
function act(action) {
  const before = WATCHED.map((o) => JSON.stringify(core.read(o)));
  const result = action(core);
  WATCHED.forEach((o, i) => {
    const v = core.read(o);
    if (JSON.stringify(v) === before[i]) return;
    if (o === "detached") syncWindows(v);
    for (const w of BrowserWindow.getAllWindows()) w.webContents.send(o, v);
  });
  return result;
}

/// The separate windows follow the core, and decide nothing: a deleted task leaves the list, so its window closes.
const detached = new Map();
function syncWindows(list) {
  const wanted = list.map((x) => x.id);
  for (const [id, w] of detached) if (!wanted.includes(id)) { detached.delete(id); w.destroy(); }
  for (const id of wanted.filter((id) => !detached.has(id))) {
    const w = makeWindow({ title: "Task", width: 400, height: 440, minWidth: 300, minHeight: 300 });
    detached.set(id, w);
    w.loadFile(page("tache.html"), { query: { id } });
    // Closed by the person: the core learns of it, and the list follows.
    w.on("close", () => act((t) => t["task.closeDetached"]({ id })));
  }
}

/// On macOS, the interface runs under the title bar, with the traffic lights on top. Elsewhere, the window keeps its frame. During
/// a check, no window shows.
function makeWindow(o) {
  return new BrowserWindow({
    ...o, useContentSize: true, show: !duppel.essai(),
    ...(process.platform === "darwin" ? { titleBarStyle: "hiddenInset" } : {}),
    webPreferences: { preload: path.join(__dirname, "preload.js") },
  });
}

/// A contract error goes out as an error whose message is its code; an error of any other kind stays what it is.
const reply = (f) => (_, args = {}) => {
  try { return f(args ?? {}) ?? null; } catch (e) { throw e instanceof Rejected ? new Error(e.message) : e; }
};

duppel.banc({ neuf: () => act((t) => t.reset()) });

app.whenReady().then(() => {
  core = new Tasks(data, time, firstDay());
  for (const o of WATCHED) ipcMain.handle(o, reply(() => core.read(o)));
  ipcMain.handle("holidays", reply(({ year }) => Tasks.holidays(year)));
  for (const a of ACTIONS.filter((a) => a !== "task.openDetached")) ipcMain.handle(a, reply((args) => act((t) => t[a](args))));
  // A window that is already open comes back to the front, outside a check.
  ipcMain.handle("task.openDetached", reply(({ id }) => {
    if (act((t) => t["task.openDetached"]({ id })) && !duppel.essai()) detached.get(id)?.focus();
  }));
  // The browser comes to the front: this action takes over the screen, so no check runs it.
  ipcMain.handle("help.open", reply(() => { shell.openExternal("https://example.com/help"); }));

  const w = makeWindow({ title: "Tasks", width: 1080, height: 700, minWidth: 620, minHeight: 440 });
  const full = () => act((t) => { t.fullScreen = w.isFullScreen(); });
  w.on("enter-full-screen", full);
  w.on("leave-full-screen", full);
  w.loadFile(page("index.html"));
});

app.on("window-all-closed", () => app.quit());
