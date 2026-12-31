// The bench: the Electron app lets itself be queried line by line, without showing anything, like `Banc.swift` for a Swift core
// and `pont-tauri` for a Tauri app. Launched with `--banc`, it has no Dock icon and no focus; it is up to the app to create its
// windows hidden (`show: !essai()`). Without `--banc`, nothing here does anything.
//
//     message <json>   {commande, args, num}: as if the interface had asked; the reply comes out as "reponse <json>"
//     neuf             go back to the starting made-up data
//     fenetre          the size, the minimum size, the traffic lights on macOS, and what is visible on screen, or was (nothing, expected)
//     interface        the first window opened: its page's URL, what it has asked since it opened, its text
//     apart            the other windows, hidden too: their page's URL, their measurements, their text, their requests
//     temoin           the text of a control page, with nothing of the app: empty means this computer shows no page at all
//
// Each finished command is acknowledged with "ok <n>": the test waits for this acknowledgement, never for a delay.
//
// Call once, before the first `ipcMain.handle`: `banc({neuf})`. A request from the bench comes in through the handler the app gave
// to `ipcMain.handle`, with the main page as sender: same channel, same arguments, same checks. A channel without a reply
// (`ipcMain.on`, which the page calls with `ipcRenderer.send`) receives the request likewise, and the bench returns null. `args`
// given as a list are the arguments one by one, for a channel that takes several. A page's request is noted on the way, on the app side.
//
// During the test, whatever would come on screen is held back, and reported as seen (M5): a window the core shows (`show()`,
// `focus()`…), a system dialog, a page or file opened in another app (`shell`). None of it takes effect: the person's screen stays
// theirs. A held-back dialog never answers.
const { app, BrowserWindow, ipcMain, dialog, shell } = require("electron");
const { execFileSync } = require("child_process");
const crypto = require("crypto");
const fs = require("fs");
const os = require("os");
const path = require("path");
const readline = require("readline");

const TEMOIN = "control";
/// A page that doesn't respond doesn't block the test: it counts as empty, and the test asks again.
const PAGE_MUETTE = 2000;

/// Was the app launched by a test? Its windows are then created hidden, without focus.
const essai = () => process.argv.includes("--banc");

const gestionnaires = new Map();
/// What each page asked, by window (its number in Electron).
const demandes = new Map();
/// The windows seen on screen after each command, even if gone since: a brief appearance counts too.
const vues = new Map();
/// What the core tried to show since the last command, held back; `regarder` files it in `vues` under that command.
let retenus = [];
let temoin = null;
let lance = false;

function dire(mot, d) { process.stdout.write(d === undefined ? `${mot}\n` : `${mot} ${JSON.stringify(d)}\n`); }

/// The app's windows, without the control page.
const fenetres = () => BrowserWindow.getAllWindows().filter((w) => w !== temoin && !w.isDestroyed()).sort((a, b) => a.id - b.id);
/// The main window: the first opened.
const principale = () => fenetres()[0];

/// Electron doesn't say where a window's traffic lights are: on macOS, `feux.m` measures them on the real window. It is compiled
/// once per computer, next to `invisible.m` (`navigateur.py`). Outside macOS, or without Apple's tools, nothing: the traffic
/// lights are taken from the recording, and the output says so.
let natif;
function mesureur() {
  if (natif !== undefined || process.platform !== "darwin") return natif;
  natif = null;
  try {
    const source = path.join(__dirname, "feux.m");
    const nom = crypto.createHash("sha256").update(fs.readFileSync(source)).digest("hex").slice(0, 12) + ".node";
    const dossier = path.join(os.tmpdir(), `duppel-invisible-${os.userInfo().username}`);
    fs.mkdirSync(dossier, { recursive: true, mode: 0o700 });
    if (fs.statSync(dossier).uid !== process.getuid()) throw new Error(`${dossier} belongs to someone else`);
    const fait = path.join(dossier, nom);
    if (!fs.existsSync(fait)) {
      // Built alongside, then moved in one go: several tests can start at the same time.
      const brouillon = `${fait}.${process.pid}`;
      execFileSync("/usr/bin/xcrun", ["clang", "-fobjc-arc", "-framework", "AppKit", "-bundle", "-undefined", "dynamic_lookup", source, "-o", brouillon], { stdio: "ignore", timeout: 60000 });
      fs.renameSync(brouillon, fait);
    }
    const m = { exports: {} };
    process.dlopen(m, fait);
    natif = m.exports;
  } catch (x) {
    console.error(`traffic lights can't be measured on this computer (${x.message}): taken from the recording`);
  }
  return natif;
}

function mesures(w) {
  const [l, h] = w.getContentSize(), [L, H] = w.getSize(), [ml, mh] = w.getMinimumSize();
  const feux = mesureur()?.feux(w.getNativeWindowHandle());
  // The minimum size is the whole window's, menu bar included (on Linux): what isn't the page is taken off.
  return { taille: [l, h], tailleMin: [ml - (L - l), mh - (H - h)], ...(feux ? { feux } : { nonMesures: ["feux"] }) };
}

/// A page's address: its full URL; the test maps it to the interface's files.
const adresse = (w) => w.webContents.getURL();

function texte(w) {
  const muette = new Promise((oui) => setTimeout(() => oui(""), PAGE_MUETTE));
  const lu = w.webContents.executeJavaScript("document.body ? document.body.innerText : ''", true).then((t) => (typeof t === "string" ? t : "")).catch(() => "");
  return Promise.race([lu, muette]);
}

/// The request comes in through the handler the app gave for this channel, sent by the main page.
async function message(m) {
  const w = principale(), f = gestionnaires.get(m.commande), ecouteurs = ipcMain.listeners(m.commande);
  if (!w) return;
  if (!f && !ecouteurs.length) return dire("reponse", { num: m.num, erreur: { code: `no handler for “${m.commande}”` } });
  const cadre = w.webContents.mainFrame;
  const e = { sender: w.webContents, senderFrame: cadre, frameId: cadre.routingId, processId: cadre.processId, duBanc: true, reply() {}, returnValue: undefined };
  const args = Array.isArray(m.args) ? m.args : [m.args ?? {}];
  try {
    // A channel without a reply: each listener, in the order the app added them; the page waits for nothing.
    const v = f ? await f(e, ...args) : (ecouteurs.forEach((g) => g(e, ...args)), null);
    dire("reponse", { num: m.num, valeur: v === undefined ? null : v });
  } catch (x) {
    // An error's message is the error code.
    dire("reponse", { num: m.num, erreur: { code: x instanceof Error ? x.message : String(x) } });
  }
}

async function obeir(l, neuf) {
  const i = l.indexOf(" "), ordre = i < 0 ? l : l.slice(0, i), reste = i < 0 ? "" : l.slice(i + 1);
  if (ordre === "message") return message(JSON.parse(reste || "{}"));
  if (ordre === "neuf") return neuf();
  if (ordre === "fenetre") {
    const w = principale(), d = w ? mesures(w) : {};
    d.visibles = fenetres().filter((x) => x.isVisible()).length;
    d.devant = fenetres().some((x) => x.isFocused());
    d.vues = [...vues].map(([f, o]) => `${f}, after “${o}”`);
    return dire("fenetre", d);
  }
  if (ordre === "interface") {
    const w = principale();
    if (w) dire("interface", { adresse: adresse(w), messages: demandes.get(w.id) ?? [], texte: await texte(w), emboitees: 0, cadres: [] });
    return;
  }
  if (ordre === "apart") {
    const p = principale(), dites = [];
    for (const w of fenetres().filter((x) => x !== p)) {
      // The text first: a page that has just opened has neither URL nor requests yet.
      const t = await texte(w);
      dites.push({ ...mesures(w), adresse: adresse(w), messages: demandes.get(w.id) ?? [], texte: t });
    }
    dites.sort((a, b) => (a.adresse < b.adresse ? -1 : a.adresse > b.adresse ? 1 : 0));
    return dire("apart", { fenetres: dites });
  }
  if (ordre === "temoin") {
    if (!temoin) {
      temoin = new BrowserWindow({ show: false, focusable: false, webPreferences: { javascript: false } });
      temoin.loadURL(`data:text/html;charset=utf-8,<title>${encodeURIComponent(TEMOIN)}</title>`).catch(() => {});
    }
    const t = temoin.webContents.isLoading() ? "" : temoin.getTitle();
    return dire("temoin", { attendu: TEMOIN, texte: t === TEMOIN ? t : "", etat: t === TEMOIN ? "loaded" : "en chargement" });
  }
  console.error(`ordre inconnu : ${ordre}`);
}

/// Each visible window, named, and the command after which it appeared.
function regarder(ordre) {
  for (const r of retenus.splice(0)) if (!vues.has(r)) vues.set(r, [...ordre].slice(0, 80).join(""));
  for (const w of fenetres().filter((x) => x.isVisible())) {
    const [l, h] = w.getSize(), [x, y] = w.getPosition();
    const nom = `window ${w.id} “${w.getTitle()}” ${l}×${h} at ${x},${y}`;
    if (!vues.has(nom)) vues.set(nom, [...ordre].slice(0, 80).join(""));
  }
}

/// Note what a page asked: one argument is noted alone, several as a list.
function noter(e, canal, args) {
  const w = BrowserWindow.fromWebContents(e.sender);
  if (!w) return;
  if (!demandes.has(w.id)) demandes.set(w.id, []);
  demandes.get(w.id).push({ commande: canal, args: args.length > 1 ? args : args.length ? args[0] ?? null : null });
}

/// Whatever would come on screen, held back during the test and reported as seen.
function retenir() {
  const nom = (w) => `window ${w.id} “${w.getTitle()}”`;
  for (const g of ["show", "showInactive", "focus", "moveTop"]) {
    BrowserWindow.prototype[g] = function () { if (this !== temoin) retenus.push(`${nom(this)} : ${g}(), retenu`); };
  }
  const titre = (a) => { const o = a.find((x) => x && typeof x === "object" && !(x instanceof BrowserWindow)) || {}; return o.title || o.message || ""; };
  for (const g of ["showMessageBox", "showOpenDialog", "showSaveDialog", "showErrorBox", "showCertificateTrustDialog"]) {
    if (!dialog[g]) continue;
    dialog[g] = (...a) => { retenus.push(`dialog ${g} “${String(titre(a) || a[0] || "").slice(0, 60)}”, held back`); return new Promise(() => {}); };
    const sync = `${g}Sync`;
    if (dialog[sync]) dialog[sync] = (...a) => { retenus.push(`dialog ${sync} “${String(titre(a)).slice(0, 60)}”, held back`); return undefined; };
  }
  dialog.showErrorBox = (t) => { retenus.push(`dialog showErrorBox “${String(t).slice(0, 60)}”, held back`); };
  for (const g of ["openExternal", "openPath", "showItemInFolder"]) {
    shell[g] = (x) => { retenus.push(`shell.${g}(“${String(x).slice(0, 60)}”), held back`); return g === "showItemInFolder" ? undefined : Promise.resolve(g === "openPath" ? "" : undefined); };
  }
}

/// The bench, as an extension of the app. `neuf`: go back to the starting state, and tell the pages again.
function banc({ neuf }) {
  if (!essai() || lance) return;
  lance = true;
  retenir();
  // Keep each handler, and note on the way what the pages ask.
  const handle = ipcMain.handle.bind(ipcMain);
  ipcMain.handle = (canal, f) => {
    gestionnaires.set(canal, f);
    handle(canal, (e, ...args) => { noter(e, canal, args); return f(e, ...args); });
  };
  // What a page sends without waiting for a reply (`ipcRenderer.send`) is noted too.
  app.on("web-contents-created", (_, wc) => wc.on("ipc-message", (e, canal, ...args) => noter({ sender: wc }, canal, args)));
  const removeHandler = ipcMain.removeHandler.bind(ipcMain);
  ipcMain.removeHandler = (canal) => { gestionnaires.delete(canal); removeHandler(canal); };
  // No Dock icon, no menu, no focus.
  if (process.platform === "darwin") app.setActivationPolicy?.("accessory");
  app.whenReady().then(async () => {
    app.dock?.hide();
    // Compiled before being ready: no command waits for the compilation.
    mesureur();
    // Ready when the app has opened its main window: its handlers are then in place.
    await new Promise((oui) => setImmediate(oui));
    if (!fenetres().length) await new Promise((oui) => app.once("browser-window-created", () => setImmediate(oui)));
    dire("pret");
    // One command after another: the next is read only once this one is finished.
    const lignes = readline.createInterface({ input: process.stdin })[Symbol.asyncIterator]();
    (async () => {
      for (let n = 1; ; n++) {
        const { value: l, done } = await lignes.next();
        if (done) break;
        try { await obeir(l, neuf); } catch (x) { console.error(x); }
        regarder(l);
        dire(`ok ${n}`);
      }
      // The test has gone: the hidden app doesn't outlive it.
      app.exit(0);
    })();
  });
}

module.exports = { banc, essai };
