// L'effet de chaque action de l'app sur le faux Mac. Une règle change le monde (`m`), et rend un code quand elle refuse. Ce
// qu'elle doit retenir et qu'aucun objet ne dit (d'où l'on vient, la tâche effacée) se garde sur `f`, jamais à côté : chaque essai a
// son faux Mac. Elle imite le vrai cœur au plus court ; ce qu'elle ferait de travers se voit dans methode/faux_mac.py.
window.REGLES = (() => {
  const tache = (m, id) => m.taches.find((t) => t.id === id);
  const liste = (m, id) => m.listes.some((l) => l.id === id);
  const memoire = (f) => (f.memoire ||= { avant: [], apres: [], prochain: 1 });
  const ici = (m) => ({ vue: m.ecran.vue, liste: m.ecran.liste });
  const aller = (f, m, e) => {
    const { avant, apres } = memoire(f);
    Object.assign(m.ecran, e);
    Object.assign(m, { historique: { retour: avant.length > 0, avance: apres.length > 0 }, recherche: { texte: "" }, ouverte: null });
  };
  const quitter = (f, m, e) => { const h = memoire(f); h.avant.push(ici(m)); h.apres = []; aller(f, m, e); };
  return {
    "ecran.aller": (f, a, m) => {
      if (!["liste", "calendrier"].includes(a.vue)) return "invalide";
      if (a.vue === "liste" && !liste(m, a.liste)) return "introuvable";
      const e = { vue: a.vue, liste: a.vue === "liste" ? a.liste : null };
      if (e.vue !== m.ecran.vue || e.liste !== m.ecran.liste) quitter(f, m, e);
    },
    "ecran.mois": (f, a, m) => { if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(a.mois)) return "invalide"; m.ecran.mois = a.mois; },
    "historique.reculer": (f, a, m) => { const h = memoire(f); if (!h.avant.length) return "rien"; h.apres.push(ici(m)); aller(f, m, h.avant.pop()); },
    "historique.avancer": (f, a, m) => { const h = memoire(f); if (!h.apres.length) return "rien"; h.avant.push(ici(m)); aller(f, m, h.apres.pop()); },
    "recherche.ecrire": (f, a, m) => { m.recherche.texte = a.texte; },
    "tache.ouvrir": (f, a, m) => { if (!tache(m, a.id)) return "introuvable"; m.ouverte = { id: a.id }; },
    "tache.fermer": (f, a, m) => { m.ouverte = null; },
    "tache.ouvrirAPart": (f, a, m) => { if (!tache(m, a.id)) return "introuvable"; if (!m.aPart.some((x) => x.id === a.id)) m.aPart.push({ id: a.id }); },
    "tache.fermerAPart": (f, a, m) => { if (!m.aPart.some((x) => x.id === a.id)) return "introuvable"; m.aPart = m.aPart.filter((x) => x.id !== a.id); },
    "tache.cocher": (f, a, m) => { const t = tache(m, a.id); if (!t) return "introuvable"; t.faiteLe = t.faiteLe ? null : f.releve.heure; },
    "tache.deplacer": (f, a, m) => { const t = tache(m, a.id); if (!t || !liste(m, a.liste)) return "introuvable"; t.liste = a.liste; },
    "tache.prioriser": (f, a, m) => { const t = tache(m, a.id); if (!t) return "introuvable"; if (!["basse", "normale", "haute"].includes(a.priorite)) return "invalide"; t.priorite = a.priorite; },
    "modale.ouvrir": (f, a, m) => { if (!["tache", "liste"].includes(a.genre)) return "invalide"; if (a.id && !tache(m, a.id)) return "introuvable"; m.modale = { genre: a.genre, id: a.id || null }; },
    "modale.fermer": (f, a, m) => { m.modale = null; },
    "tache.creer": (f, a, m) => {
      if (!a.titre.trim()) return "invalide";
      if (!liste(m, a.liste)) return "introuvable";
      m.taches.push({ id: "n" + memoire(f).prochain++, titre: a.titre.trim(), liste: a.liste, note: "", priorite: "normale", echeance: a.echeance || null, faiteLe: null });
      m.modale = null;
    },
    "tache.modifier": (f, a, m) => {
      const t = tache(m, a.id);
      if (!t) return "introuvable";
      if (!a.titre.trim()) return "invalide";
      if (!liste(m, a.liste)) return "introuvable";
      Object.assign(t, { titre: a.titre.trim(), liste: a.liste, note: a.note || "", echeance: a.echeance || null });
      m.modale = null;
    },
    "liste.creer": (f, a, m) => {
      if (!a.nom.trim()) return "invalide";
      const l = { id: "n" + memoire(f).prochain++, nom: a.nom.trim() };
      m.listes.push(l); m.modale = null;
      quitter(f, m, { vue: "liste", liste: l.id });
    },
    "confirmation.ouvrir": (f, a, m) => { if (!tache(m, a.id)) return "introuvable"; m.confirmation = { id: a.id }; },
    "confirmation.fermer": (f, a, m) => { m.confirmation = null; },
    "tache.supprimer": (f, a, m) => {
      const t = tache(m, a.id);
      if (!t) return "introuvable";
      memoire(f).supprimee = [m.taches.indexOf(t), t];
      m.taches = m.taches.filter((x) => x !== t);
      Object.assign(m, { supprimee: { titre: t.titre }, confirmation: null, modale: null });
      if (m.ouverte && m.ouverte.id === a.id) m.ouverte = null;
      m.aPart = m.aPart.filter((x) => x.id !== a.id);
    },
    "suppression.annuler": (f, a, m) => { if (!m.supprimee) return "rien"; const [i, t] = memoire(f).supprimee; m.taches.splice(i, 0, t); m.supprimee = null; },
    "suppression.oublier": (f, a, m) => { m.supprimee = null; },
  };
})();
