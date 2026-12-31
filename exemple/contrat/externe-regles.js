// L'effet des actions qui sortent de l'app, simulé : la règle reçoit en quatrième l'issue choisie (externe.json). Rien ne part.
Object.assign(window.REGLES, {
  "envoi.ouvrir": (f, a, m) => { m.envoi = { etat: "saisie", vers: null, part: 0, erreur: null }; },
  "envoi.fermer": (f, a, m) => { f.arreter("envoi"); m.envoi = null; },
  "compte.connecter": (f, a, m, issue) => {
    const refus = { "mot de passe refusé": "refuse", "compte expiré": "expire", "pas de réseau": "reseau" }[issue];
    if (refus) return refus;
    m.compte = { courriel: a.courriel };
  },
  "envoi.lancer": (f, a, m, issue) => {
    if (issue === "adresse refusée") return "adresse";
    m.envoi = { etat: "en cours", vers: a.vers, part: 0, erreur: null };
    // Une étape ne suppose rien : l'envoi a pu être fermé entre-temps.
    const etape = (ms, e) => f.plusTard("envoi", ms, (n) => { if (n.envoi) Object.assign(n.envoi, e); });
    etape(700, { part: 40 });
    if (issue === "coupure en route") etape(1600, { etat: "échoué", erreur: "reseau" });
    else { etape(1400, { part: 80 }); etape(2100, { etat: "envoyé", part: 100 }); }
  },
  "dictee.commencer": (f, a, m, issue) => {
    if (issue === "micro refusé") return "micro";
    m.dictee = { secondes: 0 };
    for (const s of [1, 2, 3, 4, 5]) f.plusTard("dictee", s * 1000, (n) => { if (n.dictee) n.dictee.secondes = s; });
  },
  "dictee.arreter": (f, a, m) => {
    if (!m.dictee) return "rien";
    f.arreter("dictee");
    m.dictee = null;
    const dictees = (f.dictees = (f.dictees || 0) + 1);
    m.taches.push({ id: "d" + dictees, titre: "Rappeler le plombier (dictée)", liste: m.ecran.liste || m.listes[0].id, note: "", priorite: "normale", echeance: null, faiteLe: null });
  },
});
