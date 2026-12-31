// Les matières translucides (verre dépoli, Liquid Glass) telles que l'app les montre dans sa fenêtre, c'est-à-dire telles que le
// WebKit de macOS les dessine, quel que soit le navigateur de la page d'essai. Deux cas, que l'app choisit :
//   · elle demande la matière à macOS (`-apple-visual-effect`, réglage privé) : ici, sa recette, mesurée sur le vrai ;
//   · elle écrit son flou en CSS (`backdrop-filter`) : ici, ce même CSS, moins ce que Chrome dessine et que WebKit ne dessine pas.
// matieres.py traduit les fichiers en les servant (`-apple-visual-effect` y devient `--apple-visual-effect`, qu'un navigateur
// sait lire), et peint ces matières dans les images prises par les outils, dont le navigateur caché ne dessine aucune.
"use strict";
(() => {
  // [filtre, voile gris (0 à 255), opacité du voile], en clair puis en sombre. Mesuré sur macOS 27.2, écran virtuel, contre 20 couleurs
  // et une image. À relire à chaque nouveau macOS.
  const RECETTES = {
    "blur-material-ultra-thin": [["blur(22.5px) contrast(0.6432) brightness(1.229) saturate(0.886)", 216, 0.207], ["blur(22.5px) contrast(1.007) brightness(0.9692) saturate(0.959)", 67.8, 0.4099]],
    "blur-material-thin": [["blur(30px) contrast(0.5931) brightness(1.222) saturate(1.311)", 255, 0.4289], ["blur(30px) contrast(0.6284) brightness(0.5819) saturate(1.51)", 194.2, 0.01995]],
    "blur-material": [["blur(30px) contrast(0.3151) brightness(1.448) saturate(1.791)", 255, 0.5421], ["blur(30px) contrast(0.383) brightness(0.8276) saturate(2.117)", 4.6, 0.4416]],
    "blur-material-thick": [["blur(45px) contrast(0.05) brightness(1.864) saturate(2.54)", 253, 0.2273], ["blur(45px) contrast(0.228) brightness(0.3651) saturate(3)", 24.4, 0.3027]],
    "blur-material-chrome": [["blur(22.5px) contrast(0.6206) brightness(1.629) saturate(0.8413)", 255, 0.6045], ["blur(22.5px) contrast(0.4666) brightness(0.513) saturate(2.136)", 206.8, 0.002146]],
    "glass-material": [["blur(6px) contrast(0.3363) brightness(1.512) saturate(1.979)", 254.5, 0.05271], ["blur(6px) contrast(0.5326) brightness(0.8915) saturate(2.324)", 247.3, 0.01516]],
    "glass-material-clear": [["blur(1.2px) contrast(0.7936) brightness(1.206) saturate(1.112)", 0, 0], ["blur(1.2px) contrast(0.7936) brightness(1.206) saturate(1.112)", 0, 0]],
    "glass-material-subdued": [["blur(14px) contrast(0.3174) brightness(1.436) saturate(2.213)", 252.9, 0.06606], ["blur(14px) contrast(0.5785) brightness(0.847) saturate(2.172)", 196.4, 0.007036]],
    "glass-material-media-controls": [["blur(6px) contrast(0.3131) brightness(1.538) saturate(1.978)", 0, 0], ["blur(6px) contrast(0.5326) brightness(0.8915) saturate(2.324)", 247.3, 0.01516]],
  };
  // Le verre dévie l'image vers son centre, sur une bande au bord : [déviation, largeur de la bande], en points.
  const DEVIE = (nom) => (nom.startsWith("glass") ? [nom.endsWith("clear") ? 60 : 50, 20] : null);
  // Sauf `clear`, le verre s'adapte à ce qu'il couvre. À son image floue s'en mêle une autre, bien plus floue, davantage là où elle
  // éclaircit (en clair) ou là où elle assombrit (en sombre) : [petit flou, grand flou, part si elle éclaircit, si elle assombrit].
  // Puis la clarté suit une courbe, neuf valeurs du noir au blanc, et la couleur s'y ajoute, multipliée par le dernier nombre.
  const COURANT = [[5.4, 17.4, 0.88, 0.54, [134, 150, 167, 182, 199, 211, 228, 241, 254], 0.947], [5.7, 19.6, 0.5, 0.76, [32, 61, 84, 108, 120, 138, 137, 150, 136], 1.037]];
  const MELE = (nom, sombre) => (!nom.startsWith("glass") || nom.endsWith("clear") ? null
    : (nom.endsWith("subdued") ? [[6.2, 17, 0.88, 0.52, [133, 146, 161, 175, 188, 201, 215, 228, 240], 0.932], [6.6, 17.7, 0.53, 0.77, [20, 52, 77, 100, 114, 131, 131, 144, 129], 1.081]] : COURANT)[+sombre]);
  /// Ce mélange en filtre SVG, à partir du résultat `d`. Un flou se perd au bord : l'opacité y est remise à un.
  const melange = ([petit, grand, monte, baisse, courbe, k]) => {
    const plein = '<feComponentTransfer in="$"><feFuncA type="discrete" tableValues="1 1"/></feComponentTransfer>';
    const part = (k, r) => `<feComposite in="g" in2="p" operator="arithmetic" k1="0" k2="${k}" k3="${1 - k}" k4="0" result="${r}"/>`;
    const flou = (s, r) => `<feGaussianBlur in="d" stdDeviation="${s}" result="${r}0"/>` + plein.replace("$", r + "0").replace("Transfer in", `Transfer result="${r}" in`);
    return flou(petit, "p") + flou(grand, "g") + part(monte, "m") + part(baisse, "b") + `<feBlend in="m" in2="b" mode="${monte > baisse ? "lighten" : "darken"}" result="v"/>`
      + `<feColorMatrix in="v" values="${(".2126 .7152 .0722 0 0 ").repeat(3)}0 0 0 1 0"/><feComponentTransfer result="t">${["R", "G", "B"].map((c) => `<feFunc${c} type="table" tableValues="${courbe.map((y, n) => ((y / 255 + k * (1 - n / 8)) / 2).toFixed(4)).join(" ")}"/>`).join("")}</feComponentTransfer>`
      + `<feComposite in="t" in2="v" operator="arithmetic" k1="0" k2="2" k3="${k}" k4="${-k}"/>`;
  };
  const VAR = "--apple-visual-effect", PREFIXE = "-apple-system-", CHROME = "chrome" in window;

  // Le voile se met dans le filtre : le fond que l'app donne à l'élément reste le sien, posé sur la matière comme dans le vrai.
  const filtre = ([f, gris, a]) => {
    if (!a) return f;
    const c = 1 / (1 + (2 * a * gris) / 255 / (1 - a));
    return `${f} contrast(${c.toFixed(4)}) brightness(${((1 - a) / c).toFixed(4)})`;
  };
  try { CSS.registerProperty({ name: VAR, syntax: "*", inherits: false }); } catch (x) {}
  const feuille = document.createElement("style"), parVerre = document.createElement("style"), capture = document.createElement("style");
  const OU = { "": "data-essai-matiere", "::before": "data-essai-matiere-avant", "::after": "data-essai-matiere-apres" };
  const regle = (sel, f) => `${sel} { -webkit-backdrop-filter: ${f} !important; backdrop-filter: ${f} !important; }\n`;
  const OMBRE = "0 8px 20px #0001, 0 0 0 .5px #0003", LISERE = "inset 0 1px .5px -.5px #fffb, inset 0 -1px .5px -.5px #fffb, inset 0 0 0 .5px #fff3, " + OMBRE;
  feuille.textContent = `[${OU[""]}="hote"] { -webkit-backdrop-filter: none !important; backdrop-filter: none !important; isolation: isolate; }\n` + Object.entries(OU).map(([p, att]) => regle(`[${att}="aucune"]${p}`, "none")
    + Object.entries(RECETTES).map(([n, l]) => regle(`[${att}="${n}"]${p}`, filtre(l[0])) + `@media (prefers-color-scheme: dark) { ${regle(`[${att}="${n}"]${p}`, filtre(l[1]))} }\n`
      + (DEVIE(n) ? `:where([${att}="${n}"])${p} { box-shadow: ${LISERE}; }\n` : "")).join("")).join("");

  // --- Où elles sont : les éléments que désignent les règles qui en parlent, et ceux qui en portent une eux-mêmes.
  let selecteurs = null, demande = 0, fige = false;
  const PARLE = /backdrop-filter|apple-visual-effect/;
  function lus() {
    const l = new Set(["", "::before", "::after"].map(() => '[style*="backdrop-filter"],[style*="apple-visual-effect"]'));
    const lire = (regles, parent) => {
      for (const r of regles) {
        let s = r.selectorText;
        if (s && parent) s = s.includes("&") ? s.replaceAll("&", `:is(${parent})`) : `:is(${parent}) :is(${s})`;
        if (s && PARLE.test(r.style.cssText)) l.add(s);
        if (r.cssRules) lire(r.cssRules, s || parent);
        if (r.styleSheet) dedans(r.styleSheet);
      }
    };
    const dedans = (f) => { if ([feuille, parVerre, capture].includes(f.ownerNode)) return; try { lire(f.cssRules, ""); } catch (x) {} };
    [...document.styleSheets, ...(document.adoptedStyleSheets || [])].forEach(dedans);
    return [...l];
  }
  function concernes() {
    const vus = new Map();
    for (const s of (selecteurs ||= lus())) {
      const pseudos = ["before", "after"].filter((p) => s.includes(":" + p)).map((p) => "::" + p);
      // Un survol ou un focus peut changer d'un instant à l'autre : c'est le style calculé qui dit s'il compte.
      const nu = s.replace(/::?(before|after)/g, "").replace(/:(hover|active|focus-visible|focus-within|focus)(?![\w-])/g, "").split(",").map((x) => x.trim() || "*").join(",");
      let l;
      try { l = document.querySelectorAll(nu); } catch (x) { l = document.querySelectorAll("*"); }
      for (const e of l) for (const p of pseudos.length ? ["", ...pseudos] : [""]) if (!vus.has(e) || !vus.get(e).includes(p)) vus.set(e, [...(vus.get(e) || []), p]);
    }
    for (const [p, att] of Object.entries(OU)) for (const e of document.querySelectorAll(`[${att}]`)) if (!(vus.get(e) || []).includes(p)) vus.set(e, [...(vus.get(e) || []), p]);
    return vus;
  }
  const morceaux = (t) => { const l = [""]; let n = 0; for (const c of t) { n += (c === "(") - (c === ")"); c === "," && !n ? l.push("") : (l[l.length - 1] += c); } return l.map((x) => x.trim()); };
  const inconnues = new Set();
  function analyser() {
    demande = 0;
    // Pendant une photo, la page ne change que par les outils : une analyse y défairait ce qu'ils posent.
    if (fige) return;
    for (const f of [feuille, parVerre]) if (!f.isConnected) document.documentElement.append(f);
    document.querySelectorAll("[data-essai-hote]").forEach((h) => { if (!h.nextElementSibling || h.nextElementSibling !== h.pour) h.remove(); });
    for (const [e, ps] of concernes()) for (const p of e.pour ? [] : ps) {
      const att = OU[p], avait = e.getAttribute(att), cs = getComputedStyle(e, p || null);
      const nom = cs.getPropertyValue(VAR).trim().replace(/^["']|["']$/g, "");
      let voulu = null;
      if (nom && nom !== "none") {
        voulu = nom.startsWith(PREFIXE) && RECETTES[nom.slice(PREFIXE.length)] ? nom.slice(PREFIXE.length) : null;
        if (!voulu && !inconnues.has(nom)) { inconnues.add(nom); console.warn(`Düppel ne sait pas montrer « ${nom} »`); }
      } else {
        // WebKit n'a rien à dessiner d'un filtre qui passe par url(), pas même le reste : Chrome, lui, le montrerait.
        if (avait) e.removeAttribute(att);
        if ((cs.backdropFilter || cs.webkitBackdropFilter || "").includes("url(")) voulu = "aucune";
      }
      if (!p) {
        const d = voulu && voulu !== "aucune" && DEVIE(voulu) && debord(e, cs), h = heberge(e, d, voulu, cs);
        if (h) { if (CHROME) devier(h, voulu); voulu = "hote"; }
      }
      if (voulu !== e.getAttribute(att)) voulu ? e.setAttribute(att, voulu) : e.removeAttribute(att);
      if (CHROME && !p) devier(e, voulu);
    }
  }
  // Dans WebKit, le verre remplit toute la couche de l'élément, qui va jusqu'au bout de son ombre, de son contour et des enfants qui
  // dépassent ; un flou, lui, s'arrête à l'élément. Mesuré : une ombre porte à 1,4 fois son flou. [gauche, haut, droite, bas] en plus.
  // Le liseré que Düppel donne au verre n'est pas une ombre de l'app : le compter ferait changer l'élément à chaque analyse.
  let lisere = null;
  const notre = () => {
    if (lisere) return lisere;
    const e = document.documentElement.appendChild(document.createElement("div"));
    e.style.cssText = `position:absolute;box-shadow:${LISERE}`;
    lisere = getComputedStyle(e).boxShadow;
    e.remove();
    return lisere;
  };
  function debord(e, cs) {
    const b = e.getBoundingClientRect(), d = [0, 0, 0, 0], plus = (...l) => l.forEach((v, n) => { d[n] = Math.max(d[n], v); });
    if (cs.boxShadow !== "none" && cs.boxShadow !== notre()) for (const o of morceaux(cs.boxShadow)) {
      if (o.includes("inset")) continue;
      const [x, y, flou, large] = o.replace(/[a-z-]+\([^)]*\)/g, "").match(/-?[\d.]+(?=px)/g).map(Number), t = 1.4 * flou + large;
      plus(t - x, t - y, t + x, t + y);
    }
    if (cs.outlineStyle !== "none") { const t = parseFloat(cs.outlineWidth) + parseFloat(cs.outlineOffset); plus(t, t, t, t); }
    if (cs.overflowX === "visible") for (const x of e.querySelectorAll("*")) { const c = x.getBoundingClientRect(); if (c.width && c.height) plus(b.left - c.left, b.top - c.top, c.right - b.right, c.bottom - b.bottom); }
    return Math.max(...d) >= 1 ? d.map((v) => Math.round(v * 2) / 2) : null;
  }
  /// Ce verre plus grand que son élément se pose juste derrière lui, à son rang ; l'ombre et le fond de l'élément restent dessus.
  function heberge(e, d, nom, cs) {
    let h = e.previousElementSibling?.pour === e ? e.previousElementSibling : null;
    if (!d) return void h?.remove();
    if (!h) {
      h = Object.assign(document.createElement("div"), { pour: e, ariaHidden: "true" });
      h.setAttribute("data-essai-hote", "");
      e.before(h);
    }
    const b = e.getBoundingClientRect(), z = cs.zIndex === "auto" ? 0 : cs.zIndex, taille = [b.width + d[0] + d[2], b.height + d[1] + d[3]];
    const style = (x, y) => `all: initial; position: absolute; display: block; pointer-events: none; z-index: ${z}; left: ${x}px; top: ${y}px; width: ${taille[0]}px; height: ${taille[1]}px; border-radius: ${cs.borderRadius}; opacity: ${cs.opacity};`;
    const la = h.getBoundingClientRect();
    if (Math.abs(la.left - b.left + d[0]) > 0.6 || Math.abs(la.top - b.top + d[1]) > 0.6 || Math.abs(la.width - taille[0]) > 0.6 || Math.abs(la.height - taille[1]) > 0.6) {
      h.style.cssText = style(0, 0);
      const o = h.getBoundingClientRect();
      h.style.cssText = style(b.left - d[0] - o.left, b.top - d[1] - o.top);
      h.style.boxShadow = LISERE;
    }
    if (h.getAttribute(OU[""]) !== nom) h.setAttribute(OU[""], nom);
    return h;
  }
  const plusTard = () => { demande ||= requestAnimationFrame(analyser); };

  // --- La déviation du verre, à l'écran. Chrome seul sait la faire sur ce qui est derrière un élément ; il lui en faut une carte par taille.
  const arrondi = (e, cs = getComputedStyle(e)) => { const b = Math.min(e.offsetWidth, e.offsetHeight) / 2, r = cs.borderTopLeftRadius; return Math.min(b, r.includes("%") ? (parseFloat(r) / 100) * b * 2 : parseFloat(r) || 0); };
  /// Le déplacement au point (x, y) d'un verre de cette taille : un arc de cercle, mesuré sur le vrai.
  const deplacement = (x, y, w, h, r, [fort, bande]) => {
    x -= w / 2; y -= h / 2;
    const qx = Math.abs(x) - (w / 2 - r), qy = Math.abs(y) - (h / 2 - r), mx = Math.max(qx, 0), my = Math.max(qy, 0), n = Math.hypot(mx, my);
    const u = Math.min(Math.max(1 + (n + Math.min(Math.max(qx, qy), 0) - r) / bande, 0), 1), D = fort * (1 - Math.sqrt(1 - u * u));
    if (!D) return [0, 0];
    const coin = qx > 0 && qy > 0;
    return [-(coin ? mx / n : +(qx > qy)) * Math.sign(x) * D, -(coin ? my / n : +(qx <= qy)) * Math.sign(y) * D];
  };
  const cartes = new Map(), tailles = window.ResizeObserver && new ResizeObserver(plusTard);
  let svg = null;
  function devier(e, nom) {
    const d = nom && RECETTES[nom] && DEVIE(nom), [w, h] = [e.offsetWidth, e.offsetHeight];
    if (!d || !w || !h) return void e.removeAttribute("data-essai-verre");
    tailles.observe(e);
    const r = Math.round(arrondi(e)), cle = `${nom}-${w}-${h}-${r}`;
    if (!cartes.has(cle)) {
      const t = document.createElement("canvas"), c = t.getContext("2d"), im = c.createImageData((t.width = w), (t.height = h));
      for (let y = 0, k = 0; y < h; y++) for (let x = 0; x < w; x++, k += 4) {
        const [dx, dy] = deplacement(x + 0.5, y + 0.5, w, h, r, d);
        im.data.set([Math.round(127.5 + (dx / d[0]) * 127.5), Math.round(127.5 + (dy / d[0]) * 127.5), 128, 255], k);
      }
      c.putImageData(im, 0, 0);
      svg ||= document.documentElement.appendChild(Object.assign(document.createElement("div"), { style: "position:absolute;width:0;height:0;overflow:hidden", ariaHidden: "true" }));
      for (const s of [0, 1]) svg.insertAdjacentHTML("beforeend", `<svg width="0" height="0"><filter id="essai-${cle}-${s}" color-interpolation-filters="sRGB" x="0" y="0" width="1" height="1"><feImage href="${t.toDataURL()}" x="0" y="0" width="${w}" height="${h}" preserveAspectRatio="none" result="c"/><feDisplacementMap in="SourceGraphic" in2="c" scale="${2 * d[0]}" xChannelSelector="R" yChannelSelector="G" result="d"/>${MELE(nom, s) ? melange(MELE(nom, s)) : ""}</filter></svg>`);
      cartes.set(cle, true);
      const s = `:root [data-essai-verre="${cle}"]`;
      const f = [0, 1].map((s) => `url(#essai-${cle}-${s})${MELE(nom, s) ? "" : " " + filtre(RECETTES[nom][s])}`);
      parVerre.textContent += regle(s, f[0]) + `@media (prefers-color-scheme: dark) { ${regle(s, f[1])} }\n`;
    }
    if (e.getAttribute("data-essai-verre") !== cle) e.setAttribute("data-essai-verre", cle);
  }

  // --- Dans une image prise par les outils : matieres.py photographie ce qui est derrière, le filtre, et le rend comme fond.
  let prises = [], sombre = false;
  window.MATIERES = {
    liste() {
      fige = false;
      analyser();
      sombre = matchMedia("(prefers-color-scheme: dark)").matches;
      prises = [];
      for (const [e, ps] of concernes()) for (const p of ps) {
        const cs = getComputedStyle(e, p || null), b = e.getBoundingClientRect(), nom = e.getAttribute(OU[p]);
        if ((p && cs.content === "none") || cs.visibility === "hidden" || !b.width || !b.height || b.bottom <= 0 || b.right <= 0 || b.top >= innerHeight || b.left >= innerWidth) continue;
        const f = RECETTES[nom] ? filtre(RECETTES[nom][+sombre]) : nom === "aucune" || nom === "hote" ? "none" : cs.backdropFilter || cs.webkitBackdropFilter || "none";
        if (f !== "none") {
          const mele = RECETTES[nom] && MELE(nom, sombre);
          prises.push({ e, p, nom: RECETTES[nom] ? nom : null, css: f, sombre, f: mele ? "" : f, mele, verre: RECETTES[nom] && DEVIE(nom) });
        }
      }
      // Une matière dans une autre ne voit que l'intérieur de celle-ci, pas la page : dans WebKit, il ne s'y dessine rien.
      prises = prises.filter((x) => !prises.some((y) => y.e !== x.e && !y.p && y.e.contains(x.e)));
      prises.sort((a, b) => (a.e === b.e ? 0 : a.e.compareDocumentPosition(b.e) & 4 ? -1 : 1));
      if (prises.length) { capture.textContent = "[data-essai-cache], [data-essai-cache] *, [data-essai-cache]::before, [data-essai-cache]::after { visibility: hidden !important; transition: none !important; }\n"; document.documentElement.append(capture); }
      return (fige = prises.length > 0) ? prises.length : 0;
    },
    /// Ne laisse voir que ce qui est derrière la matière n° i ; rend sa place et son filtre.
    isoler(i) {
      const { e, p, f, verre, mele, nom, css } = prises[i], b = e.getBoundingClientRect(), tous = document.createElement("style"), cacher = new Set([e, ...(e.pour ? [e.pour] : []), ...prises.slice(i + 1).map((x) => x.e).filter((x) => !x.contains(e))]);
      tous.textContent = "* { pointer-events: auto !important; }";
      document.documentElement.append(tous);
      // Une page rendue inerte sous une boîte de dialogue ne se laisse plus trouver : elle l'est de nouveau aussitôt après.
      const inertes = [...document.querySelectorAll("[inert]")];
      inertes.forEach((o) => o.removeAttribute("inert"));
      document.querySelectorAll("dialog:modal").forEach((o) => { if (!o.contains(e)) cacher.add(o); });
      for (let x = 1; x < 12; x += 2) for (let y = 1; y < 12; y += 2)
        { const l = document.elementsFromPoint(b.left + (b.width * x) / 12, b.top + (b.height * y) / 12); l.slice(0, Math.max(l.indexOf(e), 0)).forEach((o) => { if (!e.contains(o) && !o.contains(e)) cacher.add(o); }); }
      tous.remove();
      inertes.forEach((o) => o.setAttribute("inert", ""));
      // La place d'un pseudo-élément ne se lit pas : celle de l'élément qui le porte, sauf s'il dit la sienne.
      for (const o of cacher) o.setAttribute("data-essai-cache", "");
      return { x: b.left, y: b.top, w: b.width, h: b.height, filtre: f, mele, nom, css, sombre, k: p ? 1 : b.width / e.offsetWidth || 1, rayon: getComputedStyle(e, p || null).borderRadius, verre: verre && !p ? { devie: verre, r: arrondi(e), w: e.offsetWidth, h: e.offsetHeight } : null };
    },
    /// L'image filtrée devient le fond le plus bas de l'élément, sous ceux que l'app lui donne.
    poser(i, url, dx, dy, w, h, vraie) {
      const { e, p, verre } = prises[i];
      document.querySelectorAll("[data-essai-cache]").forEach((x) => x.removeAttribute("data-essai-cache"));
      const cs = getComputedStyle(e, p || null), b = e.getBoundingClientRect(), k = p ? 1 : b.width / e.offsetWidth || 1;
      const images = cs.backgroundImage === "none" ? [] : morceaux(cs.backgroundImage);
      const de = (nom, couleur, fond) => { const l = morceaux(cs[nom]); return [...images.map((_, n) => l[n % l.length]), couleur ?? l[l.length - 1], fond].join(", "); };
      e.setAttribute("data-essai-prise" + p.slice(2), i);
      const s = `:root [data-essai-prise${p.slice(2)}="${i}"]${p}`;
      capture.textContent += `${s} { transition: none !important; -webkit-backdrop-filter: none !important; backdrop-filter: none !important; background-color: transparent !important;
        background-image: ${[...images, `linear-gradient(${cs.backgroundColor}, ${cs.backgroundColor})`, `url(${url})`].join(", ")} !important;
        background-size: ${de("backgroundSize", "auto", `${w / k}px ${h / k}px`)} !important; background-position: ${de("backgroundPosition", "0 0", `${dx / k}px ${dy / k}px`)} !important;
        background-repeat: ${de("backgroundRepeat", "repeat", "no-repeat")} !important; background-origin: ${de("backgroundOrigin", "border-box", "border-box")} !important;
        background-clip: ${de("backgroundClip", null, "border-box")} !important; background-attachment: ${de("backgroundAttachment", "scroll", "scroll")} !important; }\n`;
      // Le liseré d'un verre est déjà dans l'image que macOS a dessinée : n'en reste que l'ombre, au-dehors.
      if (vraie && verre) capture.textContent += `:where([data-essai-prise${p.slice(2)}="${i}"])${p} { box-shadow: ${OMBRE}; }\n${s}[data-essai-hote] { box-shadow: ${OMBRE} !important; }\n`;
      return new Promise((r) => { const im = new Image(); im.onload = im.onerror = () => r(); im.src = url; });
    },
    finir() {
      capture.remove();
      for (const a of ["cache", "prise", "prisebefore", "priseafter"]) document.querySelectorAll(`[data-essai-${a}]`).forEach((x) => x.removeAttribute("data-essai-" + a));
      prises = [];
      fige = false;
      plusTard();
    },
    deplacement, melange,
  };

  const veiller = () => {
    analyser();
    new MutationObserver((l) => {
      if (l.some((m) => [...m.addedNodes, ...m.removedNodes, m.target].some((n) => /^(STYLE|LINK)$/.test(n.nodeName) || n.parentNode?.nodeName === "STYLE") && ![feuille, parVerre, capture].includes(m.target))) selecteurs = null;
      plusTard();
    }).observe(document, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["class", "style", "id", "hidden", "open", "href", "media", "disabled", "data-theme"] });
    addEventListener("load", (e) => { if (e.target.nodeName === "LINK" || e.target === document) { selecteurs = null; plusTard(); } }, true);
    for (const x of ["pointerover", "pointerdown", "pointerup", "focusin", "focusout"]) addEventListener(x, () => (selecteurs || []).length > 1 && plusTard(), true);
  };
  document.readyState === "loading" ? addEventListener("DOMContentLoaded", veiller) : veiller();
})();
