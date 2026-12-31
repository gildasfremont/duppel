// La traduction du lien de cette app vers la forme de la méthode, et retour (voir methode/faux-mac.js). Elle ne sert qu'à l'essai.
window.LIEN = {
  entrant(m) {
    const geste = { get: "lire", watch: "suivre", do: "faire", unwatch: "oublier" }[m.type];
    if (geste === "faire") return { geste, action: m.name, args: m.data, num: m.id };
    if (geste === "oublier") return { geste, num: m.id };
    if (geste) return { geste, objet: m.name, params: m.data, num: m.id };
    return m;
  },
  rendre: (r) => window.depuisLeCoeur(r.erreur ? { id: r.num, ok: false, reason: r.erreur.code } : { id: r.num, ok: true, result: r.valeur }),
};
