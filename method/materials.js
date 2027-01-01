// Translucent materials (frosted glass, Liquid Glass) as the app shows them in its window, that is, as macOS's WebKit draws
// them, whatever the test page's browser. Two cases, which the app chooses:
//   · it asks macOS for the material (`-apple-visual-effect`, a private setting): here, its recipe, measured on the real Mac;
//   · it writes its blur in CSS (`backdrop-filter`): here, that same CSS, minus what Chrome draws and WebKit doesn't.
// materials.py rewrites the files as it serves them (`-apple-visual-effect` becomes `--apple-visual-effect`, which a browser
// can read), and paints these materials into the screenshots the tools take, where the hidden browser draws none.
"use strict";
(() => {
  // [filter, grey tint (0 to 255), tint opacity], light then dark. Measured on macOS 27.2, virtual display, against 20 colours
  // and an image. Measure again with each new macOS.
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
  // The glass bends the image towards its centre, on a band along the edge: [deflection, band width], in points.
  const DEVIE = (nom) => (nom.startsWith("glass") ? [nom.endsWith("clear") ? 60 : 50, 20] : null);
  // Except `clear`, the glass adapts to what it covers. Its blurred image is mixed with another, far blurrier, more where it
  // lightens (in light mode) or where it darkens (in dark mode): [small blur, large blur, share if it lightens, if it darkens].
  // Then lightness follows a curve, nine values from black to white, and colour is added back, multiplied by the last number.
  const COURANT = [[5.4, 17.4, 0.88, 0.54, [134, 150, 167, 182, 199, 211, 228, 241, 254], 0.947], [5.7, 19.6, 0.5, 0.76, [32, 61, 84, 108, 120, 138, 137, 150, 136], 1.037]];
  const MELE = (nom, sombre) => (!nom.startsWith("glass") || nom.endsWith("clear") ? null
    : (nom.endsWith("subdued") ? [[6.2, 17, 0.88, 0.52, [133, 146, 161, 175, 188, 201, 215, 228, 240], 0.932], [6.6, 17.7, 0.53, 0.77, [20, 52, 77, 100, 114, 131, 131, 144, 129], 1.081]] : COURANT)[+sombre]);
  /// This mix as an SVG filter, from the result `d`. A blur fades at the edge: opacity is set back to one there.
  const melange = ([petit, grand, monte, baisse, courbe, k]) => {
    const plein = '<feComponentTransfer in="$"><feFuncA type="discrete" tableValues="1 1"/></feComponentTransfer>';
    const part = (k, r) => `<feComposite in="g" in2="p" operator="arithmetic" k1="0" k2="${k}" k3="${1 - k}" k4="0" result="${r}"/>`;
    const flou = (s, r) => `<feGaussianBlur in="d" stdDeviation="${s}" result="${r}0"/>` + plein.replace("$", r + "0").replace("Transfer in", `Transfer result="${r}" in`);
    return flou(petit, "p") + flou(grand, "g") + part(monte, "m") + part(baisse, "b") + `<feBlend in="m" in2="b" mode="${monte > baisse ? "lighten" : "darken"}" result="v"/>`
      + `<feColorMatrix in="v" values="${(".2126 .7152 .0722 0 0 ").repeat(3)}0 0 0 1 0"/><feComponentTransfer result="t">${["R", "G", "B"].map((c) => `<feFunc${c} type="table" tableValues="${courbe.map((y, n) => ((y / 255 + k * (1 - n / 8)) / 2).toFixed(4)).join(" ")}"/>`).join("")}</feComponentTransfer>`
      + `<feComposite in="t" in2="v" operator="arithmetic" k1="0" k2="2" k3="${k}" k4="${-k}"/>`;
  };
  const VAR = "--apple-visual-effect", PREFIXE = "-apple-system-", CHROME = "chrome" in window;

  // The tint goes into the filter: the background the app gives the element stays its own, laid over the material as on the real Mac.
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

  // --- Where they are: the elements targeted by the rules that mention them, and those that carry one themselves.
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
      // A hover or a focus can change from one moment to the next: the computed style says whether it counts.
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
    // During a screenshot, the page changes only through the tools: a new analysis would undo what they set.
    if (fige) return;
    for (const f of [feuille, parVerre]) if (!f.isConnected) document.documentElement.append(f);
    document.querySelectorAll("[data-essai-hote]").forEach((h) => { if (!h.nextElementSibling || h.nextElementSibling !== h.pour) h.remove(); });
    for (const [e, ps] of concernes()) for (const p of e.pour ? [] : ps) {
      const att = OU[p], avait = e.getAttribute(att), cs = getComputedStyle(e, p || null);
      const nom = cs.getPropertyValue(VAR).trim().replace(/^["']|["']$/g, "");
      let voulu = null;
      if (nom && nom !== "none") {
        voulu = nom.startsWith(PREFIXE) && RECETTES[nom.slice(PREFIXE.length)] ? nom.slice(PREFIXE.length) : null;
        if (!voulu && !inconnues.has(nom)) { inconnues.add(nom); console.warn(`Düppel can't show “${nom}”`); }
      } else {
        // WebKit draws nothing of a filter that goes through url(), not even the rest: Chrome would show it.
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
  // In WebKit, glass fills the element's whole layer, which reaches to the end of its shadow, its outline and any children that
  // stick out; a blur stops at the element. Measured: a shadow reaches 1.4 times its blur. [left, top, right, bottom] extra.
  // The edge Düppel gives the glass is not a shadow of the app's: counting it would change the element at each analysis.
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
  /// This glass, larger than its element, sits right behind it, at its stacking level; the element's shadow and background stay on top.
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

  // --- The glass's deflection, on screen. Only Chrome can apply it to what is behind an element; it needs one map per size.
  const arrondi = (e, cs = getComputedStyle(e)) => { const b = Math.min(e.offsetWidth, e.offsetHeight) / 2, r = cs.borderTopLeftRadius; return Math.min(b, r.includes("%") ? (parseFloat(r) / 100) * b * 2 : parseFloat(r) || 0); };
  /// The displacement at point (x, y) of a glass of this size: a circular arc, measured on the real Mac.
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

  // --- In a screenshot taken by the tools: materials.py captures what is behind, filters it, and returns it as a background.
  let prises = [], sombre = false;
  // The rule that gives material no. i its filtered image as its lowest background, under those the app gives it.
  const regleFond = (i, url, dx, dy, w, h, vraie) => {
    const { e, p, verre } = prises[i];
    const cs = getComputedStyle(e, p || null), b = e.getBoundingClientRect(), k = p ? 1 : b.width / e.offsetWidth || 1;
    const images = cs.backgroundImage === "none" ? [] : morceaux(cs.backgroundImage);
    const de = (nom, couleur, fond) => { const l = morceaux(cs[nom]); return [...images.map((_, n) => l[n % l.length]), couleur ?? l[l.length - 1], fond].join(", "); };
    e.setAttribute("data-essai-prise" + p.slice(2), i);
    const s = `:root [data-essai-prise${p.slice(2)}="${i}"]${p}`;
    let t = `${s} { transition: none !important; -webkit-backdrop-filter: none !important; backdrop-filter: none !important; background-color: transparent !important;
      background-image: ${[...images, `linear-gradient(${cs.backgroundColor}, ${cs.backgroundColor})`, `url(${url})`].join(", ")} !important;
      background-size: ${de("backgroundSize", "auto", `${w / k}px ${h / k}px`)} !important; background-position: ${de("backgroundPosition", "0 0", `${dx / k}px ${dy / k}px`)} !important;
      background-repeat: ${de("backgroundRepeat", "repeat", "no-repeat")} !important; background-origin: ${de("backgroundOrigin", "border-box", "border-box")} !important;
      background-clip: ${de("backgroundClip", null, "border-box")} !important; background-attachment: ${de("backgroundAttachment", "scroll", "scroll")} !important; }\n`;
    // A glass's edge is already in the image macOS drew: only its shadow remains, outside.
    if (vraie && verre) t += `:where([data-essai-prise${p.slice(2)}="${i}"])${p} { box-shadow: ${OMBRE}; }\n${s}[data-essai-hote] { box-shadow: ${OMBRE} !important; }\n`;
    return t;
  };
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
      // A material inside another sees only the inside of that one, not the page: in WebKit, nothing is drawn there.
      prises = prises.filter((x) => !prises.some((y) => y.e !== x.e && !y.p && y.e.contains(x.e)));
      prises.sort((a, b) => (a.e === b.e ? 0 : a.e.compareDocumentPosition(b.e) & 4 ? -1 : 1));
      if (prises.length) { capture.textContent = "[data-essai-cache], [data-essai-cache] *, [data-essai-cache]::before, [data-essai-cache]::after { visibility: hidden !important; transition: none !important; }\n"; document.documentElement.append(capture); }
      return (fige = prises.length > 0) ? prises.length : 0;
    },
    /// Shows only what is behind material no. i; returns its position and its filter.
    isoler(i) {
      const { e, p, f, verre, mele, nom, css } = prises[i], b = e.getBoundingClientRect(), tous = document.createElement("style"), cacher = new Set([e, ...(e.pour ? [e.pour] : []), ...prises.slice(i + 1).map((x) => x.e).filter((x) => !x.contains(e))]);
      tous.textContent = "* { pointer-events: auto !important; }";
      document.documentElement.append(tous);
      // A page made inert under a dialog can no longer be found: it is made inert again right after.
      const inertes = [...document.querySelectorAll("[inert]")];
      inertes.forEach((o) => o.removeAttribute("inert"));
      document.querySelectorAll("dialog:modal").forEach((o) => { if (!o.contains(e)) cacher.add(o); });
      for (let x = 1; x < 12; x += 2) for (let y = 1; y < 12; y += 2)
        { const l = document.elementsFromPoint(b.left + (b.width * x) / 12, b.top + (b.height * y) / 12); l.slice(0, Math.max(l.indexOf(e), 0)).forEach((o) => { if (!e.contains(o) && !o.contains(e)) cacher.add(o); }); }
      tous.remove();
      inertes.forEach((o) => o.setAttribute("inert", ""));
      // A pseudo-element's position can't be read: the position of the element carrying it is used, unless it states its own.
      for (const o of cacher) o.setAttribute("data-essai-cache", "");
      return { x: b.left, y: b.top, w: b.width, h: b.height, pseudo: !!p, filtre: f, mele, nom, css, sombre, k: p ? 1 : b.width / e.offsetWidth || 1, rayon: getComputedStyle(e, p || null).borderRadius, verre: verre && !p ? { devie: verre, r: arrondi(e), w: e.offsetWidth, h: e.offsetHeight } : null };
    },
    /// The filtered image becomes the element's lowest background, under those the app gives it.
    poser(i, url, dx, dy, w, h, vraie) { return MATIERES.poserTous([[i, url, dx, dy, w, h, vraie]]); },
    /// Several at once, in order: the sheet is written once, which spares a style computation per material.
    poserTous(l) {
      document.querySelectorAll("[data-essai-cache]").forEach((x) => x.removeAttribute("data-essai-cache"));
      capture.textContent += l.map((a) => regleFond(...a)).join("");
      return Promise.all(l.map(([, url]) => new Promise((r) => { const im = new Image(); im.onload = im.onerror = () => r(); im.src = url; })));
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
