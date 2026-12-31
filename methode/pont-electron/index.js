// Le banc : l'application Electron se laisse interroger ligne par ligne, sans rien montrer, comme `Banc.swift` pour un cœur en Swift
// et `pont-tauri` pour une app Tauri. Lancée avec `--banc`, elle n'a ni icône dans le Dock, ni focus ; à elle de créer ses fenêtres
// cachées (`show: !essai()`). Sans `--banc`, rien d'ici n'agit.
//
//     message <json>   {commande, args, num} : comme si l'interface l'avait demandée ; la réponse sort par « reponse <json> »
//     neuf             revenir aux données fictives de départ
//     fenetre          la taille, la plus petite taille, les feux sur macOS, et ce qui se voit à l'écran, ou s'y est vu (rien, attendu)
//     interface        la première fenêtre ouverte : l'adresse de sa page, ce qu'elle a demandé depuis son ouverture, son texte
//     apart            les autres fenêtres, cachées elles aussi : l'adresse de leur page, leurs mesures, leur texte, leurs demandes
//     temoin           le texte d'une page témoin, sans rien de l'application : vide, c'est le poste qui n'affiche aucune page
//
// Chaque ordre fini se dit par « ok <n> » : l'essai attend cet accusé, jamais un délai.
//
// À appeler une fois, avant le premier `ipcMain.handle` : `banc({neuf})`. Une demande du banc entre par le gestionnaire que l'app a
// donné à `ipcMain.handle`, avec pour envoyeur la page principale : même canal, mêmes arguments, mêmes vérifications. Un canal sans
// réponse (`ipcMain.on`, que la page appelle par `ipcRenderer.send`) reçoit la demande de même, et le banc rend null. Des `args` en
// liste sont les arguments un par un, pour un canal qui en prend plusieurs. Une demande d'une page se note au passage, côté app.
//
// Pendant l'essai, ce qui viendrait à l'écran est retenu, et dit comme vu (M5) : une fenêtre que le cœur montre (`show()`,
// `focus()`…), un dialogue du système, une page ou un fichier ouvert dans une autre app (`shell`). Rien de cela n'agit : l'écran de la
// personne reste à elle. Un dialogue retenu ne répond jamais.
const { app, BrowserWindow, ipcMain, dialog, shell } = require("electron");
const { execFileSync } = require("child_process");
const crypto = require("crypto");
const fs = require("fs");
const os = require("os");
const path = require("path");
const readline = require("readline");

const TEMOIN = "témoin";
/// Une page qui ne répond pas ne bloque pas l'essai : elle passe pour vide, et l'essai redemande.
const PAGE_MUETTE = 2000;

/// L'app est-elle lancée par un essai ? Ses fenêtres se créent alors cachées, sans focus.
const essai = () => process.argv.includes("--banc");

const gestionnaires = new Map();
/// Ce que chaque page a demandé, par fenêtre (son numéro chez Electron).
const demandes = new Map();
/// Les fenêtres vues à l'écran après chaque ordre, même reparties depuis : un passage bref compte aussi.
const vues = new Map();
/// Ce que le cœur a voulu montrer depuis le dernier ordre, retenu ; `regarder` le range dans `vues` sous cet ordre.
let retenus = [];
let temoin = null;
let lance = false;

function dire(mot, d) { process.stdout.write(d === undefined ? `${mot}\n` : `${mot} ${JSON.stringify(d)}\n`); }

/// Les fenêtres de l'app, sans la page témoin.
const fenetres = () => BrowserWindow.getAllWindows().filter((w) => w !== temoin && !w.isDestroyed()).sort((a, b) => a.id - b.id);
/// La fenêtre principale : la première ouverte.
const principale = () => fenetres()[0];

/// Electron ne dit pas où sont les feux d'une fenêtre : sur macOS, `feux.m` les mesure sur la vraie fenêtre. Il se compile une fois
/// par poste, à côté de `invisible.m` (`navigateur.py`). Hors de macOS, ou sans les outils d'Apple, rien : les feux sont repris du
/// relevé, et la sortie le dit.
let natif;
function mesureur() {
  if (natif !== undefined || process.platform !== "darwin") return natif;
  natif = null;
  try {
    const source = path.join(__dirname, "feux.m");
    const nom = crypto.createHash("sha256").update(fs.readFileSync(source)).digest("hex").slice(0, 12) + ".node";
    const dossier = path.join(os.tmpdir(), `duppel-invisible-${os.userInfo().username}`);
    fs.mkdirSync(dossier, { recursive: true, mode: 0o700 });
    if (fs.statSync(dossier).uid !== process.getuid()) throw new Error(`${dossier} est à quelqu'un d'autre`);
    const fait = path.join(dossier, nom);
    if (!fs.existsSync(fait)) {
      // À côté, puis déplacé d'un coup : plusieurs essais peuvent s'ouvrir en même temps.
      const brouillon = `${fait}.${process.pid}`;
      execFileSync("/usr/bin/xcrun", ["clang", "-fobjc-arc", "-framework", "AppKit", "-bundle", "-undefined", "dynamic_lookup", source, "-o", brouillon], { stdio: "ignore", timeout: 60000 });
      fs.renameSync(brouillon, fait);
    }
    const m = { exports: {} };
    process.dlopen(m, fait);
    natif = m.exports;
  } catch (x) {
    console.error(`les feux ne se mesurent pas sur ce poste (${x.message}) : repris du relevé`);
  }
  return natif;
}

function mesures(w) {
  const [l, h] = w.getContentSize(), [L, H] = w.getSize(), [ml, mh] = w.getMinimumSize();
  const feux = mesureur()?.feux(w.getNativeWindowHandle());
  // La plus petite taille est celle de la fenêtre entière, barre de menus comprise (sous Linux) : on en retire ce qui n'est pas la
  // page.
  return { taille: [l, h], tailleMin: [ml - (L - l), mh - (H - h)], ...(feux ? { feux } : { nonMesures: ["feux"] }) };
}

/// L'adresse d'une page : son URL entière ; l'essai la rapporte aux fichiers de l'interface.
const adresse = (w) => w.webContents.getURL();

function texte(w) {
  const muette = new Promise((oui) => setTimeout(() => oui(""), PAGE_MUETTE));
  const lu = w.webContents.executeJavaScript("document.body ? document.body.innerText : ''", true).then((t) => (typeof t === "string" ? t : "")).catch(() => "");
  return Promise.race([lu, muette]);
}

/// La demande entre par le gestionnaire que l'app a donné pour ce canal, envoyée par la page principale.
async function message(m) {
  const w = principale(), f = gestionnaires.get(m.commande), ecouteurs = ipcMain.listeners(m.commande);
  if (!w) return;
  if (!f && !ecouteurs.length) return dire("reponse", { num: m.num, erreur: { code: `aucun gestionnaire pour « ${m.commande} »` } });
  const cadre = w.webContents.mainFrame;
  const e = { sender: w.webContents, senderFrame: cadre, frameId: cadre.routingId, processId: cadre.processId, duBanc: true, reply() {}, returnValue: undefined };
  const args = Array.isArray(m.args) ? m.args : [m.args ?? {}];
  try {
    // Un canal sans réponse : chaque écouteur, dans l'ordre où l'app les a posés ; la page n'attend rien.
    const v = f ? await f(e, ...args) : (ecouteurs.forEach((g) => g(e, ...args)), null);
    dire("reponse", { num: m.num, valeur: v === undefined ? null : v });
  } catch (x) {
    // Le message d'une erreur est le code du refus.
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
    d.vues = [...vues].map(([f, o]) => `${f}, après « ${o} »`);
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
      // Le texte d'abord : une page qui vient de s'ouvrir n'a encore ni adresse, ni demandes.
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
    return dire("temoin", { attendu: TEMOIN, texte: t === TEMOIN ? t : "", etat: t === TEMOIN ? "chargée" : "en chargement" });
  }
  console.error(`ordre inconnu : ${ordre}`);
}

/// Chaque fenêtre visible, nommée, et l'ordre après lequel elle est apparue.
function regarder(ordre) {
  for (const r of retenus.splice(0)) if (!vues.has(r)) vues.set(r, [...ordre].slice(0, 80).join(""));
  for (const w of fenetres().filter((x) => x.isVisible())) {
    const [l, h] = w.getSize(), [x, y] = w.getPosition();
    const nom = `fenêtre ${w.id} « ${w.getTitle()} » ${l}×${h} en ${x},${y}`;
    if (!vues.has(nom)) vues.set(nom, [...ordre].slice(0, 80).join(""));
  }
}

/// Noter ce qu'une page a demandé : un argument se note seul, plusieurs en liste.
function noter(e, canal, args) {
  const w = BrowserWindow.fromWebContents(e.sender);
  if (!w) return;
  if (!demandes.has(w.id)) demandes.set(w.id, []);
  demandes.get(w.id).push({ commande: canal, args: args.length > 1 ? args : args.length ? args[0] ?? null : null });
}

/// Ce qui viendrait à l'écran, retenu pendant l'essai et dit comme vu.
function retenir() {
  const nom = (w) => `fenêtre ${w.id} « ${w.getTitle()} »`;
  for (const g of ["show", "showInactive", "focus", "moveTop"]) {
    BrowserWindow.prototype[g] = function () { if (this !== temoin) retenus.push(`${nom(this)} : ${g}(), retenu`); };
  }
  const titre = (a) => { const o = a.find((x) => x && typeof x === "object" && !(x instanceof BrowserWindow)) || {}; return o.title || o.message || ""; };
  for (const g of ["showMessageBox", "showOpenDialog", "showSaveDialog", "showErrorBox", "showCertificateTrustDialog"]) {
    if (!dialog[g]) continue;
    dialog[g] = (...a) => { retenus.push(`dialogue ${g} « ${String(titre(a) || a[0] || "").slice(0, 60)} », retenu`); return new Promise(() => {}); };
    const sync = `${g}Sync`;
    if (dialog[sync]) dialog[sync] = (...a) => { retenus.push(`dialogue ${sync} « ${String(titre(a)).slice(0, 60)} », retenu`); return undefined; };
  }
  dialog.showErrorBox = (t) => { retenus.push(`dialogue showErrorBox « ${String(t).slice(0, 60)} », retenu`); };
  for (const g of ["openExternal", "openPath", "showItemInFolder"]) {
    shell[g] = (x) => { retenus.push(`shell.${g}(« ${String(x).slice(0, 60)} »), retenu`); return g === "showItemInFolder" ? undefined : Promise.resolve(g === "openPath" ? "" : undefined); };
  }
}

/// Le banc, en extension de l'app. `neuf` : revenir à l'état de départ, et le redire aux pages.
function banc({ neuf }) {
  if (!essai() || lance) return;
  lance = true;
  retenir();
  // Retenir chaque gestionnaire, et noter au passage ce que les pages demandent.
  const handle = ipcMain.handle.bind(ipcMain);
  ipcMain.handle = (canal, f) => {
    gestionnaires.set(canal, f);
    handle(canal, (e, ...args) => { noter(e, canal, args); return f(e, ...args); });
  };
  // Ce qu'une page envoie sans attendre de réponse (`ipcRenderer.send`) se note aussi.
  app.on("web-contents-created", (_, wc) => wc.on("ipc-message", (e, canal, ...args) => noter({ sender: wc }, canal, args)));
  const removeHandler = ipcMain.removeHandler.bind(ipcMain);
  ipcMain.removeHandler = (canal) => { gestionnaires.delete(canal); removeHandler(canal); };
  // Ni icône dans le Dock, ni menu, ni focus.
  if (process.platform === "darwin") app.setActivationPolicy?.("accessory");
  app.whenReady().then(async () => {
    app.dock?.hide();
    // Compilé avant d'être prête : aucun ordre n'attend la compilation.
    mesureur();
    // Prête quand l'app a ouvert sa fenêtre principale : ses gestionnaires sont alors posés.
    await new Promise((oui) => setImmediate(oui));
    if (!fenetres().length) await new Promise((oui) => app.once("browser-window-created", () => setImmediate(oui)));
    dire("pret");
    // Un ordre après l'autre : le suivant n'est lu qu'une fois celui-ci fini.
    const lignes = readline.createInterface({ input: process.stdin })[Symbol.asyncIterator]();
    (async () => {
      for (let n = 1; ; n++) {
        const { value: l, done } = await lignes.next();
        if (done) break;
        try { await obeir(l, neuf); } catch (x) { console.error(x); }
        regarder(l);
        dire(`ok ${n}`);
      }
      // L'essai est parti : l'app cachée ne lui survit pas.
      app.exit(0);
    })();
  });
}

module.exports = { banc, essai };
