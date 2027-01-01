// The window of an app whose pages Swift composes (several web views side by side, or one on top of another). No page
// contains the others: this is where Düppel rebuilds the window, each page in its frame, where the real window put it.
// This host page is not part of the app: it is built from the manifest (`composedWindow`) and the recording.
//
// The recording (`RECORDING.placements`) gives, for each recorded scene and window size, full screen or not, the pages present:
// [{scene, size: [w, h], fullScreen, pages: [{page, sujet?, cadre: [x, y, w, h], z, visible}]}]. The current placements are
// found by state: the recorded scenes whose objects named in `dependsOn` have the values they have here, at this size ("objet?":
// only whether it is there or not). Between two recorded sizes, or after an action that leads where no recorded scene leads,
// the placement is not known: the closest ones are used, and `PLACEMENTS.verified` says so. Nothing is made up.
(() => {
  const C = window.COMPOSED, R = window.RECORDING, F = window.FAUX_MAC;
  if (!C || !R || !F) return;
  const all = R.placements || [];
  const said = (v) => JSON.stringify(v ?? null);
  const key = (p) => p.page + (p.sujet != null ? "|" + p.sujet : "");
  const src = (p) => C.pages[p.page] + (p.sujet != null ? "?sujet=" + encodeURIComponent(p.sujet) : "");
  const isFullScreen = () => (C.fullScreen ? !!F.monde[C.fullScreen.object]?.[C.fullScreen.field] : false);
  // "objet": its value counts; "objet?": only whether it is there or null (an open task, whichever it is).
  const values = (m) => (C.dependsOn || []).map((o) => said(o.endsWith("?") ? m[o.slice(0, -1)] != null : m[o]));
  const state = (m) => values(m).join();
  // The mutation run: the topmost page, left present and visible over the whole window, like a forgotten layer.
  const broken = window.PAGE_BREAK && all.flatMap((x) => x.pages).reduce((a, b) => (b.z > a.z ? b : a), { z: -Infinity });
  window.PLACEMENTS = { verified: true, why: "", scenes: [] };

  function choose() {
    const w = innerWidth, h = innerHeight, p = isFullScreen(), here = state(F.monde);
    const same = Object.keys(R.scenes).filter((x) => state(R.scenes[x]) === here);
    const shapes = all.filter((x) => !!x.fullScreen === p);
    const exact = shapes.filter((x) => same.includes(x.scene) && x.size[0] === w && x.size[1] === h);
    if (exact.length && exact.every((x) => said(x.pages) === said(exact[0].pages)))
      return { pages: exact[0].pages, verified: true, why: "", scenes: exact.map((x) => x.scene) };
    const size = `${w}×${h}${p ? " full screen" : ""}`;
    const why = exact.length
      ? `the scenes ${exact.map((x) => x.scene).join(", ")} are in the same state, at ${size}, and their placements differ: they depend on an object that “dependsOn” doesn't name`
      : !same.length ? "no recorded scene is in this state: where the pages go after this action was not recorded"
      : !shapes.length ? `nothing was recorded ${p ? "full screen" : "windowed"}`
      : `the size ${size} was not recorded in this state`;
    // Closest first: the state (how many objects of “dependsOn” differ), then the size, then the scene's name, so that the
    // choice doesn't depend on the order in which the recording stores its scenes.
    const v = values(F.monde), apart = (x) => values(R.scenes[x.scene] || {}).filter((y, k) => y !== v[k]).length;
    const distance = (x) => [apart(x), Math.abs(x.size[0] - w) + Math.abs(x.size[1] - h)];
    const before = (a, b) => { const [p, q] = [distance(a), distance(b)]; return p[0] - q[0] || p[1] - q[1] || (a.scene < b.scene ? -1 : a.scene > b.scene ? 1 : 0); };
    const g = shapes.length ? shapes : all, x = g.length ? g.reduce((a, b) => (before(b, a) < 0 ? b : a)) : null;
    return { pages: x ? x.pages : [], verified: false, why, scenes: x ? [x.scene] : [] };
  }

  const frames = new Map();
  function place() {
    const c = choose();
    const pages = broken ? [...c.pages.filter((p) => key(p) !== key(broken)), { ...broken, cadre: [0, 0, innerWidth, innerHeight], visible: true }] : c.pages;
    window.PLACEMENTS = { verified: c.verified, why: c.why, scenes: c.scenes };
    const wanted = new Set(pages.map(key));
    for (const [k, f] of frames) if (!wanted.has(k)) { f.remove(); frames.delete(k); }
    for (const p of pages) {
      let f = frames.get(key(p));
      if (!f) {
        f = document.createElement("iframe");
        f.id = "page-" + key(p).replace(/[^\w-]/g, "-");
        f.name = key(p);
        f.title = p.page;
        f.src = src(p);
        frames.set(key(p), f);
        document.body.append(f);
      }
      const [x, y, w, h] = p.cadre;
      Object.assign(f.style, { left: x + "px", top: y + "px", width: w + "px", height: h + "px", zIndex: String(p.z), visibility: p.visible ? "visible" : "hidden" });
    }
  }
  // Like SwiftUI: the state changes, the window is rebuilt at once; the window is resized, likewise.
  const refresh = F.rafraichir.bind(F);
  F.rafraichir = () => { refresh(); place(); };
  addEventListener("resize", place);
  place();
})();
