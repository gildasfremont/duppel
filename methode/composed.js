// The window of an app whose pages Swift composes (several web views side by side, or one on top of another). No page
// contains the others: this is where Düppel rebuilds the window, each page in its frame, where the real window put it.
// This host page is not part of the app: it is built from the manifest (`composedWindow`) and the recording.
//
// The recording (`RECORDING.placements`) gives, for each recorded scene and window size, full screen or not, the pages present:
// [{scene, size: [w, h], fullScreen, pages: [{page, sujet?, cadre: [x, y, w, h], z, visible}]}]. The current placements are
// found by state: the recorded scenes whose objects named in `dependsOn` have the values they have here, at this size ("objet?":
// only whether it is there or not). Between two recorded sizes, or after an action that leads where no recorded scene leads,
// the placement is not known: the closest ones are used, and `PLACES.verifiees` says so. Nothing is made up.
(() => {
  const A = window.ASSEMBLEE, R = window.RECORDING, F = window.FAUX_MAC;
  if (!A || !R || !F) return;
  const toutes = R.placements || [];
  const dit = (v) => JSON.stringify(v ?? null);
  const cle = (p) => p.page + (p.sujet != null ? "|" + p.sujet : "");
  const src = (p) => A.pages[p.page] + (p.sujet != null ? "?sujet=" + encodeURIComponent(p.sujet) : "");
  const plein = () => (A.fullScreen ? !!F.monde[A.fullScreen.object]?.[A.fullScreen.field] : false);
  // "objet": its value counts; "objet?": only whether it is there or null (an open task, whichever it is).
  const valeurs = (m) => (A.dependsOn || []).map((o) => dit(o.endsWith("?") ? m[o.slice(0, -1)] != null : m[o]));
  const etat = (m) => valeurs(m).join();
  // The mutation run: the topmost page, left present and visible over the whole window, like a forgotten layer.
  const casse = window.CASSE_PAGE && toutes.flatMap((x) => x.pages).reduce((a, b) => (b.z > a.z ? b : a), { z: -Infinity });
  window.PLACES = { verifiees: true, pourquoi: "", lieux: [] };

  function choisir() {
    const l = innerWidth, h = innerHeight, p = plein(), ici = etat(F.monde);
    const memes = Object.keys(R.scenes).filter((x) => etat(R.scenes[x]) === ici);
    const formes = toutes.filter((x) => !!x.fullScreen === p);
    const justes = formes.filter((x) => memes.includes(x.scene) && x.size[0] === l && x.size[1] === h);
    if (justes.length && justes.every((x) => dit(x.pages) === dit(justes[0].pages)))
      return { pages: justes[0].pages, verifiees: true, pourquoi: "", lieux: justes.map((x) => x.scene) };
    const taille = `${l}×${h}${p ? " full screen" : ""}`;
    const pourquoi = justes.length
      ? `the scenes ${justes.map((x) => x.scene).join(", ")} are in the same state, at ${taille}, and their placements differ: they depend on an object that “dependsOn” doesn't name`
      : !memes.length ? "no recorded scene is in this state: where the pages go after this action was not recorded"
      : !formes.length ? `nothing was recorded ${p ? "full screen" : "windowed"}`
      : `the size ${taille} was not recorded in this state`;
    // Closest first: the state (how many objects of “dependsOn” differ), then the size, then the scene's name, so that the
    // choice doesn't depend on the order in which the recording stores its scenes.
    const v = valeurs(F.monde), ecart = (x) => valeurs(R.scenes[x.scene] || {}).filter((y, k) => y !== v[k]).length;
    const loin = (x) => [ecart(x), Math.abs(x.size[0] - l) + Math.abs(x.size[1] - h)];
    const avant = (a, b) => { const [p, q] = [loin(a), loin(b)]; return p[0] - q[0] || p[1] - q[1] || (a.scene < b.scene ? -1 : a.scene > b.scene ? 1 : 0); };
    const g = formes.length ? formes : toutes, x = g.length ? g.reduce((a, b) => (avant(b, a) < 0 ? b : a)) : null;
    return { pages: x ? x.pages : [], verifiees: false, pourquoi, lieux: x ? [x.scene] : [] };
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
  // Like SwiftUI: the state changes, the window is rebuilt at once; the window is resized, likewise.
  const rafraichir = F.rafraichir.bind(F);
  F.rafraichir = () => { rafraichir(); placer(); };
  addEventListener("resize", placer);
  placer();
})();
