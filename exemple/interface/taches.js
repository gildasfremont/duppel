// L'interface de l'app de tâches. Elle montre des objets et demande des actions ; ce qu'elles font, seul le cœur le sait.
const $ = (id) => document.getElementById(id);
const el = (balise, attributs = {}, ...enfants) => {
  const e = document.createElement(balise);
  for (const [k, v] of Object.entries(attributs)) {
    if (k.startsWith("on")) e[k] = v;
    else if (v !== false && v !== null && v !== undefined) e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...enfants.filter((x) => x !== null && x !== false));
  return e;
};
const bouton = (nom, onclick, attributs = {}) => el("button", { type: "button", onclick, ...attributs }, nom);
const vu = {};
const OBJETS = ["ecran", "historique", "listes", "taches", "ouverte", "recherche", "modale", "confirmation", "supprimee", "fenetre", "semaine"];
const PHRASES = { invalide: "Il manque un nom.", introuvable: "Cette tâche n'existe plus." };
const faire = (action, args) => pont.faire(action, args).catch((e) => { refus = PHRASES[e.code] || "L'app n'a pas pu le faire."; calques(); });

const jour = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const enDate = (j) => new Date(j + "T12:00:00");
const enClair = (j) => {
  const n = Math.round((enDate(j) - enDate(jour(new Date()))) / 864e5);
  return { "-1": "hier", 0: "aujourd'hui", 1: "demain" }[n] || enDate(j).toLocaleDateString("fr", { day: "numeric", month: "long" });
};
const tache = (id) => vu.taches.find((t) => t.id === id);
// Deux objets changés par une même action arrivent l'un après l'autre : entre les deux, l'un peut nommer ce que l'autre n'a pas encore.
const nomDe = (id) => (vu.listes.find((l) => l.id === id) || { nom: "" }).nom;
const ordre = (a, b) => !!a.faiteLe - !!b.faiteLe || (a.echeance || "9").localeCompare(b.echeance || "9");

function cote() {
  const entree = (nom, initiale, n, ici, onclick, attributs) => el("button", { type: "button", onclick, title: nom, "aria-pressed": ici === null ? null : String(ici), "data-initiale": initiale, ...attributs }, el("span", {}, nom), n ? el("small", {}, String(n)) : null);
  $("cote").replaceChildren(
    entree("Calendrier", "▦", 0, vu.ecran.vue === "calendrier", () => faire("ecran.aller", { vue: "calendrier" })), el("hr"),
    ...vu.listes.map((l) => entree(l.nom, l.nom[0], vu.taches.filter((t) => t.liste === l.id && !t.faiteLe).length, vu.ecran.liste === l.id, () => faire("ecran.aller", { vue: "liste", liste: l.id }), { "data-liste": l.id })), el("hr"),
    entree("Nouvelle liste…", "+", 0, null, () => faire("modale.ouvrir", { genre: "liste" })));
}
function haut() {
  $("reculer").disabled = !vu.historique.retour;
  $("avancer").disabled = !vu.historique.avance;
  $("titre").textContent = vu.recherche.texte ? "Recherche" : vu.ecran.vue === "liste" ? nomDe(vu.ecran.liste) : "Calendrier";
  if (document.activeElement !== $("chercher")) $("chercher").value = vu.recherche.texte;
}
const ligne = (t, ou) => el("div", { class: "tache" + (t.faiteLe ? " faite" : "") + (vu.ouverte && vu.ouverte.id === t.id ? " choisie" : ""), "data-tache": t.id },
  bouton(t.faiteLe ? "✓" : "", () => faire("tache.cocher", { id: t.id }), { class: "rond", role: "checkbox", "aria-checked": String(!!t.faiteLe), "aria-label": "Faite : " + t.titre }),
  bouton(t.titre, () => faire(vu.ouverte && vu.ouverte.id === t.id ? "tache.fermer" : "tache.ouvrir", vu.ouverte && vu.ouverte.id === t.id ? {} : { id: t.id }), { class: "ouvrir" }),
  t.priorite === "haute" ? el("small", { class: "retard" }, "!") : null,
  t.echeance ? el("small", { class: !t.faiteLe && t.echeance < jour(new Date()) ? "retard" : "" }, enClair(t.echeance)) : null,
  ou ? el("small", {}, nomDe(t.liste)) : null,
  bouton("⋯", (e) => ouvrirMenu(t.id, e.currentTarget), { "aria-label": "Autres actions : " + t.titre, "aria-haspopup": "menu" }));

// Le filtre d'une liste n'appartient qu'à l'interface : des onglets, dont celui qui est choisi ne fait rien.
let filtre = "toutes";
const onglets = () => el("div", { class: "rang onglets", role: "tablist", "aria-label": "Filtre" },
  ...[["toutes", "Toutes"], ["afaire", "À faire"]].map(([f, nom]) => bouton(nom, () => { if (filtre !== f) { filtre = f; centre(); } }, { role: "tab", "aria-selected": String(filtre === f) })));
function centre() {
  const c = $("centre"), y = c.scrollTop, q = vu.recherche.texte.trim().toLowerCase();
  if (vu.ecran.vue === "calendrier" && !q) c.replaceChildren(...calendrier());
  else {
    const l = vu.taches.filter((t) => (q ? t.titre.toLowerCase().includes(q) : t.liste === vu.ecran.liste && (filtre === "toutes" || !t.faiteLe))).sort(ordre);
    c.replaceChildren(...(q ? [] : [onglets()]), ...(l.length ? l.map((t) => ligne(t, q)) : [el("div", { class: "vide" }, q ? "Aucune tâche ne contient ces mots." : "Cette liste est vide.",
      q ? bouton("Effacer la recherche", () => faire("recherche.ecrire", { texte: "" })) : bouton("Ajouter une première tâche", () => faire("modale.ouvrir", { genre: "tache" })))]));
  }
  c.scrollTop = y;
}
const feries = {};
function calendrier() {
  const [a, m] = vu.ecran.mois.split("-").map(Number), premier = new Date(a, m - 1, 1, 12);
  if (!feries[a]) { feries[a] = []; pont.lire("feries", { annee: a }).then((f) => { feries[a] = f.jours; centre(); }).catch(() => {}); }
  const vers = (n) => () => faire("ecran.mois", { mois: jour(new Date(a, m - 1 + n, 1, 12)).slice(0, 7) });
  const debut = new Date(premier);
  debut.setDate(1 - ((premier.getDay() - (vu.semaine.premierJour - 1) + 7) % 7));
  const jours = Array.from({ length: 42 }, (_, i) => { const d = new Date(debut); d.setDate(debut.getDate() + i); return d; });
  return [
    el("div", { class: "rang", style: "margin-bottom:10px" }, bouton("‹", vers(-1), { "aria-label": "Mois précédent" }), bouton("›", vers(1), { "aria-label": "Mois suivant" }),
      el("b", {}, premier.toLocaleDateString("fr", { month: "long", year: "numeric" })), bouton("Aujourd'hui", () => faire("ecran.mois", { mois: jour(new Date()).slice(0, 7) }), { disabled: jour(new Date()).slice(0, 7) === vu.ecran.mois })),
    el("div", { class: "mois" }, ...jours.slice(0, 7).map((d) => el("div", { class: "nom" }, d.toLocaleDateString("fr", { weekday: "short" }))),
      ...jours.map((d) => {
        const j = jour(d), ferie = feries[a].find((f) => f.date === j);
        return el("div", { class: (d.getMonth() !== m - 1 ? "ailleurs " : "") + (j === jour(new Date()) ? "auj" : ""), "data-jour": j }, el("b", {}, String(d.getDate())), ferie ? el("small", {}, ferie.nom) : null,
          ...vu.taches.filter((t) => t.echeance === j).map((t) => bouton(t.titre, () => faire("tache.ouvrir", { id: t.id }), { class: "jour", title: t.titre, "data-tache": t.id, disabled: !!vu.ouverte && vu.ouverte.id === t.id })));
      })),
  ];
}
// La priorité est un choix : des boutons radio, dont celui qui est coché ne demande rien.
function priorites(t) {
  const priorite = (p, nom) => bouton(nom, () => t.priorite !== p && faire("tache.prioriser", { id: t.id, priorite: p }), { role: "radio", "aria-checked": String(t.priorite === p) });
  return el("div", { class: "champ" }, "Priorité", el("div", { class: "rang", role: "radiogroup", "aria-label": "Priorité" }, priorite("basse", "Basse"), priorite("normale", "Normale"), priorite("haute", "Haute")));
}
// Une tâche dans sa propre fenêtre : son adresse dit laquelle, et elle suit les mêmes objets que la fenêtre principale.
const SUJET = new URLSearchParams(location.search).get("id");
function seule() {
  const t = tache(SUJET);
  if (!t) return $("seule").replaceChildren(el("p", { class: "champ" }, PHRASES.introuvable));
  document.title = t.titre;
  $("seule").replaceChildren(el("h1", {}, t.titre),
    el("div", { class: "champ" }, nomDe(t.liste) + (t.echeance ? `, pour ${enClair(t.echeance)}` : "")),
    ...(t.note ? [el("p", {}, t.note)] : []),
    bouton(t.faiteLe ? "✓ Faite" : "Marquer comme faite", () => faire("tache.cocher", { id: t.id }), { role: "checkbox", "aria-checked": String(!!t.faiteLe) }),
    priorites(t));
}
function detail() {
  const t = vu.ouverte && tache(vu.ouverte.id);
  $("detail").hidden = !t;
  $("app").classList.toggle("ouvert", !!t);
  if (!t) { $("detail").replaceChildren(); return; }
  $("detail").replaceChildren(...[el("div", { class: "rang" }, bouton("Fermer", () => faire("tache.fermer"))), el("h2", {}, t.titre),
    el("div", { class: "champ" }, nomDe(t.liste) + (t.echeance ? `, pour ${enClair(t.echeance)}` : "") + (t.faiteLe ? ", faite" : "")),
    t.note ? el("p", {}, t.note) : null,
    priorites(t),
    el("div", { class: "rang" }, bouton("Ouvrir à part", () => faire("tache.ouvrirAPart", { id: t.id }))),
    el("div", { class: "rang" }, bouton("Modifier…", () => faire("modale.ouvrir", { genre: "tache", id: t.id })), bouton("Supprimer…", () => faire("confirmation.ouvrir", { id: t.id })))].filter(Boolean));
}
function barre() {
  $("barre").replaceChildren(...[bouton("Nouvelle tâche", () => faire("modale.ouvrir", { genre: "tache" }), { class: "fort" }),
    ...(vu.supprimee ? [el("span", {}, `« ${vu.supprimee.titre} » supprimée`), bouton("Annuler", () => faire("suppression.annuler")), bouton("✕", () => faire("suppression.oublier"), { "aria-label": "Fermer ce message" })] : [])]);
}

// --- Les calques : la modale et la confirmation sont des objets du contrat ; le menu ⋯ n'appartient qu'à l'interface. Ce qu'un
// calque couvre est inerte : ni la souris, ni le clavier, ni un lecteur d'écran n'y vont.
let menu = null, refus = "", boite = null, boiteDe = "";
function ouvrirMenuEn(id, x, y) {
  menu = { id, x: Math.max(8, Math.min(x, innerWidth - 208)), y: Math.min(y, innerHeight - 226), sous: false };
  calques();
}
const ouvrirMenu = (id, pres) => { const r = pres.getBoundingClientRect(); ouvrirMenuEn(id, r.right - 200, r.bottom + 4); };
const fermerMenu = () => { menu = null; calques(); };
function vueDuMenu() {
  const t = tache(menu.id), puis = (action, args) => () => { fermerMenu(); faire(action, args); };
  const deplier = () => { if (!menu.sous) { menu.sous = true; calques(); } };
  // Le sous-menu s'ouvre du côté où il tient.
  const x = menu.x + 404 <= innerWidth ? menu.x + 202 : menu.x - 202;
  const autres = vu.listes.filter((l) => l.id !== t.liste);
  return [el("div", { class: "derriere", onclick: fermerMenu }),
    el("div", { class: "menu", role: "menu", style: `left:${menu.x}px;top:${menu.y}px` },
      bouton("Modifier…", puis("modale.ouvrir", { genre: "tache", id: t.id }), { role: "menuitem" }),
      bouton("Déplacer vers ›", deplier, { role: "menuitem", "aria-haspopup": "menu", "aria-expanded": String(menu.sous), onmouseenter: deplier }),
      bouton("Ouvrir à part", puis("tache.ouvrirAPart", { id: t.id }), { role: "menuitem" }),
      bouton("Aide", puis("aide.ouvrir"), { role: "menuitem" }),
      bouton("Supprimer…", puis("confirmation.ouvrir", { id: t.id }), { role: "menuitem" })),
    menu.sous ? el("div", { class: "menu", role: "menu", style: `left:${Math.max(4, x)}px;top:${Math.min(menu.y + 34, innerHeight - 40 * autres.length - 12)}px` },
      ...autres.map((l) => bouton(l.nom, puis("tache.deplacer", { id: t.id, liste: l.id }), { role: "menuitem" }))) : null].filter(Boolean);
}
function vueDeLaModale() {
  const t = vu.modale.id && tache(vu.modale.id), champ = (nom, e) => el("label", { class: "champ" }, nom, e);
  const fin = (nom) => el("div", { class: "rang fin" }, bouton("Annuler", () => faire("modale.fermer")), el("button", { type: "submit", class: "fort" }, nom));
  const faute = el("p", { class: "faute", role: "alert" });
  let corps, envoyer;
  if (vu.modale.genre === "liste") {
    const nom = el("input", { type: "text" });
    corps = [el("h2", {}, "Nouvelle liste"), champ("Nom", nom), faute, fin("Créer")];
    envoyer = () => faire("liste.creer", { nom: nom.value });
  } else {
    const titre = el("input", { type: "text", value: t ? t.titre : "" }), date = el("input", { type: "date", value: (t && t.echeance) || "" }), note = el("textarea", { rows: "3" }, t ? t.note : "");
    const liste = el("select", {}, ...vu.listes.map((l) => el("option", { value: l.id }, l.nom)));
    liste.value = t ? t.liste : vu.ecran.liste || vu.listes[0].id;
    corps = [el("h2", {}, t ? "Modifier la tâche" : "Nouvelle tâche"), champ("Titre", titre), champ("Liste", liste), champ("Échéance", date), t ? champ("Note", note) : null, faute,
      t ? el("div", { class: "rang" }, bouton("Supprimer…", () => faire("confirmation.ouvrir", { id: t.id }))) : null, fin(t ? "Enregistrer" : "Créer")];
    envoyer = () => { const a = { titre: titre.value, liste: liste.value, echeance: date.value || null }; return t ? faire("tache.modifier", { id: t.id, note: note.value, ...a }) : faire("tache.creer", a); };
  }
  return el("div", { class: "voile" }, el("form", { class: "boite", role: "dialog", "aria-modal": "true", novalidate: true, onsubmit: (e) => { e.preventDefault(); refus = ""; envoyer(); } }, ...corps));
}
const vueDeLaConfirmation = () => el("div", { class: "voile" }, el("div", { class: "boite", role: "alertdialog", "aria-modal": "true" },
  el("h2", {}, "Supprimer cette tâche ?"), el("p", {}, `« ${tache(vu.confirmation.id).titre} »`),
  el("div", { class: "rang fin" }, bouton("Garder", () => faire("confirmation.fermer")), bouton("Supprimer", () => faire("tache.supprimer", { id: vu.confirmation.id }), { class: "danger" }))));

function calques() {
  // La modale ne se redessine que si elle change : ce qu'on y a tapé reste.
  const de = JSON.stringify(vu.modale), neuve = de !== boiteDe && !!vu.modale;
  if (de !== boiteDe) { boiteDe = de; refus = ""; boite = vu.modale ? vueDeLaModale() : null; }
  if (menu && !tache(menu.id)) menu = null;
  if (boite) boite.querySelector(".faute").textContent = refus;
  const aConfirmer = !!vu.confirmation && !!tache(vu.confirmation.id);
  if ($("app")) $("app").inert = !!(boite || aConfirmer || menu);
  if (boite) boite.inert = aConfirmer;
  // Faite de plusieurs pages, l'interface montre la modale et la confirmation là où se trouve `calques`, et le menu là où il
  // s'ouvre (`menus`, s'il a sa place à lui).
  const menus = $("menus");
  if (menus) menus.replaceChildren(...(menu ? vueDuMenu() : []));
  if ($("calques")) $("calques").replaceChildren(...[boite, aConfirmer ? vueDeLaConfirmation() : null].filter(Boolean), ...(menu && !menus ? vueDuMenu() : []));
  // Une modale qui s'ouvre se remplit tout de suite.
  if (neuve && $("calques") && !aConfirmer) boite.querySelector("input").focus();
}

if ($("haut")) {
  $("reculer").onclick = () => faire("historique.reculer");
  $("avancer").onclick = () => faire("historique.avancer");
  $("chercher").oninput = (e) => faire("recherche.ecrire", { texte: e.target.value });
}
function dessiner() {
  // Rien ne se dessine à moitié : l'interface attend d'avoir tout reçu une première fois. Chaque page dessine ce qu'elle a.
  if (OBJETS.some((o) => !(o in vu))) return;
  document.body.classList.toggle("plein", vu.fenetre.pleinEcran);
  for (const [id, f] of [["cote", cote], ["haut", haut], ["centre", centre], ["detail", detail], ["barre", barre], ["seule", seule]]) if ($(id)) f();
  calques();
}
// Une action peut changer plusieurs objets, qui arrivent l'un après l'autre : on dessine une fois, quand ils sont tous là.
let prevu = false;
const bientot = () => { if (!prevu) { prevu = true; setTimeout(() => { prevu = false; dessiner(); }); } };
for (const o of OBJETS) pont.suivre(o, (v) => { vu[o] = v; bientot(); });
