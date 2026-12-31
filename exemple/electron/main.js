// L'app d'exemple faite avec Electron : la même interface et le même contrat que celle en Swift, un cœur en JavaScript.
//
//     electron .                                                   l'application
//     electron . --banc --donnees <taches.json> --heure <ISO 8601>  cachée, sur des données fictives, à une heure figée
//
// Un canal par objet et par action (ipcMain.handle), à son nom au contrat, comme dans une app Electron ordinaire. Un objet qui
// change part à toutes les fenêtres, sur un canal à son nom.
const { app, BrowserWindow, ipcMain, shell } = require("electron");
const fs = require("fs");
const path = require("path");
const duppel = require("../../methode/pont-electron");
const { Taches, Refus, SUIVIS, ACTIONS } = require("./coeur");

const option = (nom) => { const i = process.argv.indexOf(nom); return i >= 0 ? process.argv[i + 1] : undefined; };
const donnees = option("--donnees") && JSON.parse(fs.readFileSync(option("--donnees"), "utf8"));
const heure = option("--heure");
if (duppel.essai() && (!donnees || !heure)) {
  console.error("--banc demande --donnees et --heure");
  process.exit(64);
}

/// Le premier jour de la semaine, selon la langue du système : 1 pour dimanche, 2 pour lundi. L'objet est ambiant, un essai ne le
/// juge pas.
const premierJour = () => { try { return (new Intl.Locale(app.getLocale()).getWeekInfo?.().firstDay % 7) + 1 || 2; } catch { return 2; } };

let coeur;
const page = (nom) => path.join(__dirname, "interface", nom);

/// Jouer une action, puis redire ce qu'elle a changé. Une action refusée ne change rien.
function agir(action) {
  const avant = SUIVIS.map((o) => JSON.stringify(coeur.lire(o)));
  const rendu = action(coeur);
  SUIVIS.forEach((o, i) => {
    const v = coeur.lire(o);
    if (JSON.stringify(v) === avant[i]) return;
    if (o === "aPart") accorder(v);
    for (const w of BrowserWindow.getAllWindows()) w.webContents.send(o, v);
  });
  return rendu;
}

/// Les fenêtres à part suivent le cœur, et ne décident de rien : une tâche supprimée quitte la liste, donc sa fenêtre se ferme.
const aPart = new Map();
function accorder(liste) {
  const voulues = liste.map((x) => x.id);
  for (const [id, w] of aPart) if (!voulues.includes(id)) { aPart.delete(id); w.destroy(); }
  for (const id of voulues.filter((id) => !aPart.has(id))) {
    const w = fenetre({ title: "Tâche", width: 400, height: 440, minWidth: 300, minHeight: 300 });
    aPart.set(id, w);
    w.loadFile(page("tache.html"), { query: { id } });
    // Fermée par la personne : le cœur l'apprend, et la liste suit.
    w.on("close", () => agir((t) => t["tache.fermerAPart"]({ id })));
  }
}

/// Sur macOS, l'interface passe sous la barre de titre, les feux par-dessus. Ailleurs, la fenêtre garde son cadre. Pendant un essai,
/// aucune fenêtre ne se montre.
function fenetre(o) {
  return new BrowserWindow({
    ...o, useContentSize: true, show: !duppel.essai(),
    ...(process.platform === "darwin" ? { titleBarStyle: "hiddenInset" } : {}),
    webPreferences: { preload: path.join(__dirname, "preload.js") },
  });
}

/// Un refus du contrat part comme une erreur dont le message est son code ; l'erreur d'un autre genre reste ce qu'elle est.
const repondre = (f) => (_, args = {}) => {
  try { return f(args ?? {}) ?? null; } catch (e) { throw e instanceof Refus ? new Error(e.message) : e; }
};

duppel.banc({ neuf: () => agir((t) => t.remettreANeuf()) });

app.whenReady().then(() => {
  coeur = new Taches(donnees, heure, premierJour());
  for (const o of SUIVIS) ipcMain.handle(o, repondre(() => coeur.lire(o)));
  ipcMain.handle("feries", repondre(({ annee }) => Taches.feries(annee)));
  for (const a of ACTIONS.filter((a) => a !== "tache.ouvrirAPart")) ipcMain.handle(a, repondre((args) => agir((t) => t[a](args))));
  // Une fenêtre déjà ouverte revient devant, hors d'un essai.
  ipcMain.handle("tache.ouvrirAPart", repondre(({ id }) => {
    if (agir((t) => t["tache.ouvrirAPart"]({ id })) && !duppel.essai()) aPart.get(id)?.focus();
  }));
  // Le navigateur passe devant : cette action prend l'écran, aucun essai ne la joue.
  ipcMain.handle("aide.ouvrir", repondre(() => { shell.openExternal("https://example.com/aide"); }));

  const w = fenetre({ title: "Tâches", width: 1080, height: 700, minWidth: 620, minHeight: 440 });
  const plein = () => agir((t) => { t.pleinEcran = w.isFullScreen(); });
  w.on("enter-full-screen", plein);
  w.on("leave-full-screen", plein);
  w.loadFile(page("index.html"));
});

app.on("window-all-closed", () => app.quit());
