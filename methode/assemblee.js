// La fenêtre d'une application dont le Swift assemble les pages (plusieurs vues web côte à côte, ou l'une sur l'autre). Aucune
// page ne contient les autres : c'est ici que Düppel refait la fenêtre, chaque page dans son cadre, à la place que la vraie
// fenêtre lui donnait. Cette page hôte n'est pas de l'app : elle se fabrique d'après la fiche (`fenetreFaite`) et le relevé.
//
// Le relevé (`RELEVE.places`) dit, pour chaque lieu et chaque taille de fenêtre relevés, en plein écran ou non, les pages
// présentes : [{lieu, taille: [l, h], pleinEcran, pages: [{page, sujet?, cadre: [x, y, l, h], z, visible}]}]. Les places de
// l'instant se cherchent par l'état : les lieux du relevé dont les objets nommés par `selon` valent ce qu'ils valent ici, à
// cette taille (« objet? » : seulement qu'il soit là ou non). Entre deux tailles relevées, ou après une action qui mène où aucun lieu relevé ne mène, la place n'est pas
// connue : les plus proches servent, et `PLACES.verifiees` le dit. Rien n'est inventé.
(() => {
  const A = window.ASSEMBLEE, R = window.RELEVE, F = window.FAUX_MAC;
  if (!A || !R || !F) return;
  const toutes = R.places || [];
  const dit = (v) => JSON.stringify(v ?? null);
  const cle = (p) => p.page + (p.sujet != null ? "|" + p.sujet : "");
  const src = (p) => A.pages[p.page] + (p.sujet != null ? "?sujet=" + encodeURIComponent(p.sujet) : "");
  const plein = () => (A.pleinEcran ? !!F.monde[A.pleinEcran.objet]?.[A.pleinEcran.champ] : false);
  // « objet » : sa valeur compte ; « objet? » : seulement qu'il soit là ou vide (une tâche ouverte, laquelle qu'elle soit).
  const valeurs = (m) => (A.selon || []).map((o) => dit(o.endsWith("?") ? m[o.slice(0, -1)] != null : m[o]));
  const etat = (m) => valeurs(m).join();
  // L'épreuve : la page la plus haute, laissée présente et visible sur toute la fenêtre, comme un calque oublié.
  const casse = window.CASSE_PAGE && toutes.flatMap((x) => x.pages).reduce((a, b) => (b.z > a.z ? b : a), { z: -Infinity });
  window.PLACES = { verifiees: true, pourquoi: "", lieux: [] };

  function choisir() {
    const l = innerWidth, h = innerHeight, p = plein(), ici = etat(F.monde);
    const memes = Object.keys(R.lieux).filter((x) => etat(R.lieux[x]) === ici);
    const formes = toutes.filter((x) => !!x.pleinEcran === p);
    const justes = formes.filter((x) => memes.includes(x.lieu) && x.taille[0] === l && x.taille[1] === h);
    if (justes.length && justes.every((x) => dit(x.pages) === dit(justes[0].pages)))
      return { pages: justes[0].pages, verifiees: true, pourquoi: "", lieux: justes.map((x) => x.lieu) };
    const taille = `${l}×${h}${p ? " en plein écran" : ""}`;
    const pourquoi = justes.length
      ? `les lieux ${justes.map((x) => x.lieu).join(", ")} sont dans le même état, à ${taille}, et leurs places diffèrent : elles dépendent d'un objet que « selon » ne nomme pas`
      : !memes.length ? "aucun lieu du relevé n'est dans cet état : la place des pages après cette action n'a pas été relevée"
      : !formes.length ? `rien n'a été relevé ${p ? "en plein écran" : "en fenêtre"}`
      : `la taille ${taille} n'a pas été relevée dans cet état`;
    // Au plus près : d'abord l'état (combien d'objets de « selon » diffèrent), puis la taille, puis le nom du lieu, pour que le
    // choix ne dépende pas de l'ordre où le relevé range ses lieux.
    const v = valeurs(F.monde), ecart = (x) => valeurs(R.lieux[x.lieu] || {}).filter((y, k) => y !== v[k]).length;
    const loin = (x) => [ecart(x), Math.abs(x.taille[0] - l) + Math.abs(x.taille[1] - h)];
    const avant = (a, b) => { const [p, q] = [loin(a), loin(b)]; return p[0] - q[0] || p[1] - q[1] || (a.lieu < b.lieu ? -1 : a.lieu > b.lieu ? 1 : 0); };
    const g = formes.length ? formes : toutes, x = g.length ? g.reduce((a, b) => (avant(b, a) < 0 ? b : a)) : null;
    return { pages: x ? x.pages : [], verifiees: false, pourquoi, lieux: x ? [x.lieu] : [] };
  }

  const cadres = new Map();
  function placer() {
    const c = choisir();
    const pages = casse ? [...c.pages.filter((p) => cle(p) !== cle(casse)), { ...casse, cadre: [0, 0, innerWidth, innerHeight], visible: true }] : c.pages;
    window.PLACES = { verifiees: c.verifiees, pourquoi: c.pourquoi, lieux: c.lieux };
    const voulus = new Set(pages.map(cle));
    for (const [k, f] of cadres) if (!voulus.has(k)) { f.remove(); cadres.delete(k); }
    for (const p of pages) {
      let f = cadres.get(cle(p));
      if (!f) {
        f = document.createElement("iframe");
        f.id = "page-" + cle(p).replace(/[^\w-]/g, "-");
        f.name = cle(p);
        f.title = p.page;
        f.src = src(p);
        cadres.set(cle(p), f);
        document.body.append(f);
      }
      const [x, y, l, h] = p.cadre;
      Object.assign(f.style, { left: x + "px", top: y + "px", width: l + "px", height: h + "px", zIndex: String(p.z), visibility: p.visible ? "visible" : "hidden" });
    }
  }
  // Comme SwiftUI : l'état change, la fenêtre se refait aussitôt ; la fenêtre change de taille, de même.
  const rafraichir = F.rafraichir.bind(F);
  F.rafraichir = () => { rafraichir(); placer(); };
  addEventListener("resize", placer);
  placer();
})();
