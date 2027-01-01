#!/usr/bin/env python3
"""The "interface" half: the real interface, tested with the mouse in WebKit in front of the fake Mac (in Chromium for an app
built with Electron). No Mac needed: on Linux as elsewhere. It knows no screen, no button, no click path; the interface can
change completely.

    python3 method/interface.py <app.json> [scene…]     every scene of the recording, or those
    python3 method/interface.py <app.json> --mutate     one deliberate break per rule: each one must be caught
    python3 method/interface.py <app.json> --serve      the interface alone in a browser; window.py shows it in a window and full screen
    … --parallel=<n>                                     how many windows at the same time

  R1. what offers itself to a click can be reached: neither covered nor outside the window. Scrolling may free it from a bar
      that can be seen, not from a transparent strip. A modal covers on purpose: the window is judged once the modal is closed;
  R2. a click has an effect: a request to the Mac, or the screen changes. A choice already made (the selected tab, the checked
      radio button, the page you are on) expects none;
  R3. what goes to the Mac is in the contract, and nothing leaves the interface;
  R4. no error, no missing file (outside the manifest's `served` paths), no empty scene, no text present in the page that
      isn't drawn, no program value on screen or in the names read by accessibility (null, undefined, NaN, [object Object],
      Invalid Date, a text variable left as it is, like {who}). An app that shows braces on purpose says so in its manifest
      (`accoladesVoulues`);
  R5. in a window, nothing lies under the Mac's traffic lights (red, orange, green). In full screen, they are gone.
R1, R4 and R5 apply in each window shape of the manifest; the clicks are played in those that ask for them (`clics`). What
appears after a click is tested in turn, up to that number of clicks in a row."""
import hashlib, html, json, mimetypes, multiprocessing, os, struct, sys, threading, time, zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

import materials, browser, font, preload, symbols
from manifest import FORMER, MADE_PAGE_BEFORE, Manifest, message_differences, options, read_json, recording_renamed

HERE = os.path.dirname(os.path.abspath(__file__))
# Two buttons of the same kind are enough: the hundredth row of a list says nothing more than the second. A button's kind is its
# place in the page (its parents) and its shape. Side by side, up to SIBLINGS, each counts as a kind: they are different controls;
# beyond that, it is a list. The same for the blocks that contain them, up to BLOCKS: a menu and its submenu look alike, and don't
# say the same thing.
PER_KIND = 2
SIBLINGS = 12
BLOCKS = 3
# The time a click is given to act, in seconds: only a click without effect waits for all of it.
PATIENCE = 3
# A text isn't drawn if its place, photographed, stays the same when it is erased: nothing seen there came from it. A pale text,
# which changes the photo even by a little, is drawn. The look is taken again after REDRAW seconds: a text drawn in the meantime
# was drawn late, a passing glitch reported apart, not a fault. Only what stays undrawn is one.
REDRAW = 1
# How many clicks a process plays before handing back: a scene that needs two hundred is shared among all of them.
PER_BATCH = 4

# The tools set in the page before it: what offers itself, what can be reached, what can be seen.
IN_PAGE = r"""window.ESSAI = (() => {
  const Q = 'button, a[href], select, summary, input, textarea, [role=button], [role=tab], [role=menuitem], [role=option], [role=switch], [role=checkbox], [role=link], [role=radio], [role=combobox], [tabindex="0"]';
  const DEJA_CHOISI = '[role=tab][aria-selected=true], [role=radio][aria-checked=true], input[type=radio]:checked, [aria-current]:not([aria-current=false])';
  // An interface can be made of a host page and nested pages (iframe): everything is judged in the whole window. A target in
  // a frame has as parents those of its page, then the frame and its own; its positions are brought back to the window. A frame
  // from another origin can't be read: it stays closed to the test.
  const css = (e) => e.ownerDocument.defaultView.getComputedStyle(e);
  const cadre = (d) => { try { return d.defaultView && d.defaultView.frameElement; } catch (x) { return null; } };
  const interieur = (f) => { try { return f.contentDocument; } catch (x) { return null; } };
  const parents = (e) => { const l = []; for (let p = e.parentElement || cadre(e.ownerDocument); p; p = p.parentElement || cadre(p.ownerDocument)) l.push(p); return l; };
  const cadres = (e) => parents(e).filter((p) => /^I?FRAME$/.test(p.tagName));
  const docs = () => { const l = [document]; for (let k = 0; k < l.length; k++) for (const f of l[k].querySelectorAll('iframe, frame')) { const d = interieur(f); if (d && d.documentElement) l.push(d); } return l; };
  const tous = (q) => docs().flatMap((d) => [...d.querySelectorAll(q)]);
  // Where a page's view starts, in the window: the sum of the frames that nest it.
  const decale = (d) => {
    let x = 0, y = 0;
    for (let f = cadre(d); f; f = cadre(f.ownerDocument)) { const r = f.getBoundingClientRect(), s = css(f); x += r.left + f.clientLeft + parseFloat(s.paddingLeft); y += r.top + f.clientTop + parseFloat(s.paddingTop); }
    return [x, y];
  };
  const ramene = (r, [x, y]) => ({ left: r.left + x, right: r.right + x, top: r.top + y, bottom: r.bottom + y, width: r.width, height: r.height });
  const boite = (e) => ramene(e.getBoundingClientRect(), decale(e.ownerDocument));
  // What is under the mouse at a point of the window, down into the frames.
  const auPoint = (x, y) => {
    for (let d = document, v = null; ;) {
      const [dx, dy] = decale(d), w = d.elementFromPoint(x - dx, y - dy);
      if (!w) return v;
      const dedans = /^I?FRAME$/.test(w.tagName) && interieur(w);
      if (!dedans || !dedans.documentElement) return w;
      d = dedans; v = w;
    }
  };
  const visible = (e) => {
    const r = e.getBoundingClientRect(), s = css(e);
    return r.width >= 4 && r.height >= 4 && s.visibility === 'visible' && [e, ...parents(e)].every((p) => Number(css(p).opacity) >= 0.05)
      && cadres(e).every((f) => { const b = f.getBoundingClientRect(); return b.width >= 4 && b.height >= 4 && css(f).visibility === 'visible'; });
  };
  const signe = (e) => [e.tagName, e.id, e.getAttribute('role') || '', [...e.attributes].map((a) => a.name).filter((n) => n.startsWith('data-')).sort().join(), String(e.getAttribute('class') || '')].join('|');
  const genre = (e) => {
    const rang = (f, max) => { const l = f.parentElement ? [...f.parentElement.children].filter((g) => signe(g) === signe(f)) : [f]; return l.length <= max ? ' ' + l.indexOf(f) : ''; };
    return [...parents(e).reverse().map((p) => signe(p) + rang(p, BLOCS)), signe(e) + rang(e, FRATRIE)].join(' > ');
  };
  const nomme = (v) => (v ? v.tagName.toLowerCase() + (v.id ? '#' + v.id : v.classList[0] ? '.' + v.classList[0] : '') : 'nothing');
  // A control's name, as one would refer to it: what accessibility reads, what is written on it, or its label.
  const etiquette = (e) => [...(e.labels || [])].flatMap((b) => [...b.childNodes].filter((n) => !n.contains(e))).map((n) => n.textContent).join(' ').trim();
  const appele = (e) => (e.getAttribute('aria-label') || e.title || etiquette(e) || (e.tagName === 'SELECT' ? '' : e.innerText) || e.placeholder || e.id || e.tagName).trim().replace(/\s+/g, ' ');
  const centre = (e) => { const r = boite(e); return [r.left + r.width / 2, r.top + r.height / 2]; };
  // What is really under the mouse, at the element's centre. Outside a frame's view, it is outside the window.
  const dessus = (e) => {
    const [x, y] = centre(e);
    if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) return { hors: true };
    for (let d = e.ownerDocument; cadre(d); d = cadre(d).ownerDocument) {
      const [dx, dy] = decale(d), w = d.defaultView;
      if (x < dx || y < dy || x > dx + w.innerWidth || y > dy + w.innerHeight) return { hors: true };
    }
    const v = auPoint(x, y);
    return { oui: !!v && (e.contains(v) || !!e.labels && [...e.labels].some((b) => b.contains(v))), par: nomme(v) };
  };
  // Bring the element into view by a scroll a person can make: an "overflow: hidden" block doesn't scroll with the mouse, even
  // if scrollIntoView can move it.
  const amener = (e) => {
    let d = dessus(e);
    for (const block of ['center', 'start', 'end']) {
      if (d.oui) break;
      const avant = parents(e).map((p) => [p, p.scrollTop, p.scrollLeft]);
      e.scrollIntoView({ block, inline: 'center', behavior: 'instant' });
      const fige = (p) => { const f = (q) => /hidden|clip/.test(css(q).overflow); const o = p.ownerDocument; return f(p) || (p === o.scrollingElement && !!o.body && f(o.body)); };
      for (const [p, t, l] of avant) if ((p.scrollTop !== t || p.scrollLeft !== l) && fige(p)) { p.scrollTop = t; p.scrollLeft = l; }
      d = dessus(e);
    }
    return d;
  };
  // Is the element cut by the edge of a scrolling block? Then what is in its place doesn't cover it.
  const coupe = (e) => {
    const [x, y] = centre(e);
    return parents(e).some((p) => { if (css(p).overflow === 'visible') return false; const r = boite(p); return x < r.left || x > r.right || y < r.top || y > r.bottom; });
  };
  // Can what covers the element be seen at that spot? A transparent strip swallows the click of a button that seems free. The
  // layer may be in the host page, above the frame.
  const peint = (e) => {
    const [x, y] = centre(e), siens = [e, ...cadres(e)];
    for (let v = auPoint(x, y); v && !siens.some((c) => v.contains(c)); v = v.parentElement || cadre(v.ownerDocument)) {
      const s = css(v), a = /^rgba\(.*, ([\d.]+)\)$/.exec(s.backgroundColor);
      if (Number(s.opacity) >= 0.5 && (!a || Number(a[1]) >= 0.5 || s.backgroundImage !== 'none' || /^(IMG|CANVAS|VIDEO)$/.test(v.tagName))) return true;
    }
    return false;
  };
  const places = () => tous('*').filter((e) => e.scrollTop || e.scrollLeft).map((e) => [e, e.scrollTop, e.scrollLeft]);
  const remettre = (l) => { for (const e of tous('*')) if (e.scrollTop || e.scrollLeft) { e.scrollTop = 0; e.scrollLeft = 0; } for (const [e, t, g] of l) { e.scrollTop = t; e.scrollLeft = g; } };
  const cibles = () => tous(Q).filter((e) =>
    !e.disabled && e.getAttribute('aria-disabled') !== 'true' && ![e, ...parents(e)].some((p) => p.matches('[inert], [aria-hidden=true]'))
    && [e, ...cadres(e)].every((p) => css(p).pointerEvents !== 'none') && visible(e));
  // A nested page still loading isn't a settled screen.
  // An animation that ends (a page fading in) isn't the settled screen yet; an endless animation doesn't prevent it.
  const prets = () => tous('iframe, frame').every((f) => { const d = interieur(f); return !d || !f.getAttribute('src') || (d.readyState === 'complete' && d.URL !== 'about:blank'); })
    && docs().every((d) => !d.getAnimations || d.getAnimations().every((a) => a.playState !== 'running' || !(a.effect && a.effect.getComputedTiming().endTime < Infinity)));
  const texte = (d, f) => { if (!d.body) return; const t = d.createTreeWalker(d.body, NodeFilter.SHOW_TEXT); for (let n; (n = t.nextNode());) if (!/^(SCRIPT|STYLE)$/.test(n.parentElement.tagName)) f(n); };
  let vise = null, ou = null, repos = null, ecran = null, recus = 0, tus = [];
  const unPeu = () => new Promise((r) => setTimeout(r, 25));
  return {
    offerts() {
      const l = places();
      const toutes = cibles();
      // First judge everything without moving anything: bringing a target into view moves its neighbours.
      const poses = toutes.map((e) => ({ ou: centre(e).map(Math.round), la: !!dessus(e).oui }));
      const pieges = toutes.map((e) => { const la = dessus(e); return !la.oui && !la.hors && !coupe(e) && !peint(e) ? la : null; });
      const r = toutes.map((e, k) => {
        const piege = !!pieges[k], d = pieges[k] || amener(e);
        // A "tabindex" on a plain block makes it reachable by keyboard: it isn't a promise of a click.
        const clavier = !e.matches(Q.replace(', [tabindex="0"]', ''));
        return { k, ...poses[k], atteint: !!d.oui, hors: !!d.hors, piege, par: d.par || '', clavier, liste: e.tagName === 'SELECT',
          genre: genre(e),
          nom: appele(e).slice(0, 60) };
      });
      remettre(l);
      return r;
    },
    /// The k-th target, brought under the mouse: where to click, in the window.
    viser(k) { const e = cibles()[k]; if (!e || !amener(e).oui) return null; vise = e; const [x, y] = centre(e); ou = { x, y }; repos = this.empreinte(); return ou; },
    /// Looking happens in the page, in a single request: a fingerprint is long, and a click needs about ten.
    /// `calme`: until `pareils` identical looks in a row, the frames loaded. `avant`: the screen, the mouse placed. `effet`:
    /// until a message goes out or the screen changes, then until it settles.
    async calme(auPlus = 3000, pareils = 3) {
      let avant = null, n = 0;
      for (const fin = performance.now() + auPlus; performance.now() < fin && n < pareils; await unPeu()) { const ici = this.empreinte(); n = ici === avant && prets() ? n + 1 : 0; avant = ici; }
      return avant;
    },
    async avant() {
      ecran = await this.calme(); recus = FAUX_MAC.recus.length;
      // The hover may have redrawn the target: the one under the mouse is what counts.
      const la = auPoint(ou.x, ou.y);
      vise = la && la.closest(Q) || vise;
      // A field already being typed in, a menu the hover has opened, a choice already made (the selected tab, the checked radio
      // button, the page you are on): the click has nothing left to do there. A checkbox and a toggle button change at each click.
      return (vise.matches('input, textarea') && vise === vise.ownerDocument.activeElement) || (vise.hasAttribute('aria-haspopup') && vise.getAttribute('aria-expanded') === 'true')
        || vise.matches(DEJA_CHOISI);
    },
    async effet(patience) {
      for (const fin = performance.now() + patience; performance.now() < fin && FAUX_MAC.recus.length === recus && this.empreinte() === ecran;) await unPeu();
      const ici = await this.calme();
      return { partis: FAUX_MAC.recus.slice(recus), change: ici !== ecran, deplie: ici !== repos, ecran: ici };
    },
    /// The time the interface takes to open: it has talked to the Mac, it shows something, and nothing moves any more.
    async ouverte(patience) {
      for (const fin = performance.now() + patience; performance.now() < fin && (!FAUX_MAC.recus.length || this.vide() || !prets());) await unPeu();
      await this.calme();
    },
    /// The screen as a fingerprint: what can be read on it, its states, its scrolls, and those of each frame. A plain button's
    /// focus isn't part of it: WebKit gives it on Linux and not on the Mac, and it would make a dead click pass for one that acts.
    empreinte() {
      const l = tous('*');
      return docs().map((d) => {
        const a = d.activeElement, saisit = a && a.matches('input, textarea, [contenteditable]');
        return (d === document ? '' : d.URL) + d.documentElement.className + d.documentElement.style.cssText + (d.body ? d.body.className + d.body.innerHTML.replace(/\d+:\d\d(:\d\d)?/g, '') : '')
          + [...d.querySelectorAll('input, textarea, select')].map((e) => e.value + e.checked).join() + (saisit ? 'saisie' + l.indexOf(a) : '');
      }).join('|') + places().map(([, t, g]) => Math.round(t) + '/' + Math.round(g)).join();
    },
    /// What can be seen (a text, an image, a target) in a rectangle of the window.
    sous([x0, y0, x1, y1]) {
      const l = new Set();
      const juge = (r, e, nom) => {
        const g = Math.max(r.left, x0), d = Math.min(r.right, x1), h = Math.max(r.top, y0), b = Math.min(r.bottom, y1);
        if (d - g < 1 || b - h < 1 || !visible(e)) return;
        const v = auPoint((g + d) / 2, (h + b) / 2);
        if (v && (e.contains(v) || v.contains(e) && css(e).pointerEvents === 'none')) l.add(nom.trim().replace(/\s+/g, ' ').slice(0, 60));
      };
      for (const doc of docs()) {
        const z = decale(doc);
        texte(doc, (n) => { if (!n.data.trim()) return; const r = doc.createRange(); r.selectNodeContents(n); for (const c of r.getClientRects()) juge(ramene(c, z), n.parentElement, n.data); });
      }
      for (const e of tous('img, svg, canvas, video')) juge(boite(e), e, nomme(e));
      for (const e of cibles()) juge(boite(e), e, e.getAttribute('aria-label') || e.innerText || nomme(e));
      return [...l];
    },
    /// A slip of the code that reaches the eyes or the ears: a missing value, or a text variable that didn't get its value,
    /// written as it is. [text, where]: where is "texte", or the attribute that gives the name read. In each page.
    pannes(accolades) {
      const panne = (s) => /^\s*null\s*$|\bundefined\b|\bNaN\b|\[object \w+\]|Invalid Date/.test(s) || (!accolades && /\{\{?\s*[A-Za-z_$][\w$.]*\s*\}\}?/.test(s));
      const l = new Map();
      for (const d of docs()) {
        texte(d, (n) => { if (visible(n.parentElement) && panne(n.data)) l.set(n.data.trim().slice(0, 60), 'texte'); });
        if (d.body) for (const e of d.body.querySelectorAll('[aria-label], [title], [placeholder], [alt]')) if (visible(e))
          for (const a of ['aria-label', 'title', 'placeholder', 'alt']) { const v = e.getAttribute(a); if (v && panne(v)) l.set(v.trim().slice(0, 60), a); }
      }
      return [...l];
    },
    /// Everything that can be read and clicked, with its place, even below the window: enough to say in words what changes from
    /// one version to the next. [kind, name, state, x, y, width, height]
    inventaire() {
      const l = [], net = (t) => t.trim().replace(/\s+/g, ' ').slice(0, 80);
      const pose = (genre, nom, etat, r) => l.push([genre, nom, etat, ...[r.left, r.top, r.width, r.height].map(Math.round)]);
      for (const e of tous(Q)) if (visible(e)) {
        const etat = [e.disabled || e.getAttribute('aria-disabled') === 'true' ? 'disabled' : '', e.checked || ['aria-checked', 'aria-selected', 'aria-pressed'].some((a) => e.getAttribute(a) === 'true') ? 'selected' : '',
          e.matches('input:not([type=checkbox]):not([type=radio]), textarea, select') && e.value ? 'contains "' + net(e.value) + '"' : ''].filter(Boolean).join(', ');
        pose(e.getAttribute('role') || e.tagName.toLowerCase(), appele(e).slice(0, 80), etat, boite(e));
      }
      for (const d of docs()) {
        const z = decale(d);
        texte(d, (n) => { const p = n.parentElement; if (!n.data.trim() || p.closest(Q) || !visible(p)) return; const r = d.createRange(); r.selectNodeContents(n); pose('texte', net(n.data), '', ramene(r.getBoundingClientRect(), z)); });
      }
      return l;
    },
    vide: () => docs().every((d) => !d.body || !d.body.innerText.trim()),
    /// The texts that should be visible, in each page: their place in the window, cropped by what cuts them, with nothing else
    /// on top. Two per kind are enough, as for clicks. [text, x, y, width, height]
    textes() {
      const l = [], genres = {};
      for (const d of docs()) texte(d, (n) => {
        const e = n.parentElement;
        if (!n.data.trim() || !visible(e) || [e, ...parents(e)].some((p) => p.matches('[aria-hidden=true]'))) return;
        const g = genre(e);
        if ((genres[g] || 0) >= PAR_GENRE) return;
        const r = d.createRange(); r.selectNodeContents(n);
        for (const c of [...r.getClientRects()].map((c) => ramene(c, decale(d)))) {
          let [x0, y0, x1, y1] = [Math.max(c.left, 0), Math.max(c.top, 0), Math.min(c.right, innerWidth), Math.min(c.bottom, innerHeight)];
          for (const p of parents(e)) if (css(p).overflow !== 'visible' || /^I?FRAME$/.test(p.tagName)) { const q = boite(p); x0 = Math.max(x0, q.left); y0 = Math.max(y0, q.top); x1 = Math.min(x1, q.right); y1 = Math.min(y1, q.bottom); }
          if (x1 - x0 < 2 || y1 - y0 < 4) continue;
          const v = auPoint((x0 + x1) / 2, (y0 + y1) / 2);
          if (!v || !e.contains(v)) continue;
          genres[g] = (genres[g] || 0) + 1;
          if (!tus.includes(e)) tus.push(e);
          l.push([n.data.trim().replace(/\s+/g, ' ').slice(0, 60), Math.ceil(x0), Math.ceil(y0), Math.floor(x1) - Math.ceil(x0), Math.floor(y1) - Math.ceil(y0)]);
          break;
        }
      });
      return l;
    },
    /// Erase the texts found by textes() without moving anything, then give them back: only their ink becomes transparent.
    taire(oui) {
      for (const e of tus) {
        if (oui) { e.dataset.essaiStyle = e.getAttribute('style') ?? '\u0000'; e.style.setProperty('-webkit-text-fill-color', 'transparent', 'important'); e.style.setProperty('text-shadow', 'none', 'important'); e.style.setProperty('text-decoration-color', 'transparent', 'important'); }
        else { const v = e.dataset.essaiStyle; delete e.dataset.essaiStyle; if (v === '\u0000') e.removeAttribute('style'); else e.setAttribute('style', v); }
      }
      if (!oui) tus = [];
    },
  };
})();""".replace("FRATRIE", str(SIBLINGS)).replace("BLOCS", str(BLOCKS)).replace("PAR_GENRE", str(PER_KIND))

# The mutation run: at least one break per rule, planted without knowing anything about the interface. If the test doesn't report
# it, the test is worthless. A break's name starts with its rule.
BREAKS = {
    "R1": "addEventListener('load', () => { const v = document.createElement('div'); v.id = 'broken'; v.style.cssText = 'position:fixed;inset:0;z-index:2147483647'; document.body.append(v); });",
    "R2": "for (const t of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) addEventListener(t, (e) => { e.stopImmediatePropagation(); e.preventDefault(); }, true);",
    "R3": "addEventListener('click', () => top.FAUX_MAC.recevoir({ geste: 'faire', action: 'broken.unknown', args: {}, num: 987654 }, window), true);",
    "R4": "addEventListener('click', () => { throw new Error('broken'); }, true);",
    "R4 texte": "addEventListener('load', () => { const b = document.createElement('p'); b.textContent = 'Task assigned to {who}'; document.body.append(b); });",
    "R4 nom": "addEventListener('load', () => { const b = document.createElement('span'); b.textContent = '✓'; b.setAttribute('aria-label', 'Task assigned to {who}'); document.body.append(b); });",
    "R4 fichier absent": "addEventListener('load', () => { const i = new Image(); i.src = '/broken/absent.png'; i.style.cssText = 'position:fixed;width:0;height:0'; document.body.append(i); });",
    "R4 dessin": "addEventListener('load', () => { const b = document.createElement('p'); b.textContent = 'broken'; b.style.cssText = 'position:fixed;left:40%;top:40%;z-index:2147483647;color:transparent'; document.body.append(b); });",
    "R5": "addEventListener('load', () => { const b = document.createElement('span'); b.textContent = 'broken'; b.style.cssText = 'position:fixed;left:FEUXXpx;top:FEUXYpx;z-index:2147483647'; document.body.append(b); });",
    # A window the Swift code composes: its topmost page stays there, transparent, over the whole window (composed.js).
    "R1 page": "window.PAGE_BREAK = true;",
}
# The breaks that only apply to a window composed of several pages.
COMPOSED_ONLY = {"R1 page"}

WITH_BRACES = {"R4 texte", "R4 nom"}

# A link that would take the interface elsewhere is noted and goes nowhere. A nested page notes it in the host page's list.
EXITS = """window.SORTIES = (() => { try { if (window !== top && top.SORTIES) return top.SORTIES; } catch (x) {} return []; })(); window.open = (u) => { SORTIES.push(String(u)); return null; };
addEventListener('click', (e) => { const a = e.target.closest && e.target.closest('a[href]'); if (!a || e.defaultPrevented || a.getAttribute('href')[0] === '#') return; e.preventDefault(); SORTIES.push(a.href); });"""


def neutral_image(side=32):
    """A grey square, as PNG: what the test returns instead of an image the app makes."""
    row = b"\x00" + b"\x9a" * side
    chunk = lambda kind, d: struct.pack(">I", len(d)) + kind + d + struct.pack(">I", zlib.crc32(kind + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * side)) + chunk(b"IEND", b""))


# An app's fake Mac, completed with what it lacks: its tallies stay empty, and nothing crashes.
COMPLETE = b"""(() => {
  const f = window.FAUX_MAC;
  if (!f) { if (window.RECORDING) throw new Error("the app's fake Mac doesn't set window.FAUX_MAC"); return; }
  for (const k of ["recus", "horsReleve", "sansRegle", "simules", "attente"]) if (!Array.isArray(f[k])) f[k] = [];
  for (const k of ["absents", "faites"]) f[k] ||= [];
  f.ouverts ||= () => []; f.fermer ||= () => {}; f.finir ||= () => {}; f.choisir ||= () => {}; f.rafraichir ||= () => {};
  // The rules read the recording as `f.recording`; a fake Mac written before keeps it as `f.releve`.
  if (!("recording" in f)) Object.defineProperty(f, "recording", { get: () => f.releve ?? window.RECORDING });
})();"""


# The recording's former keys, French, read only: an app's own fake Mac written before still finds `RELEVE.lieux`.
FORMER_RECORDING_KEYS = b"""(() => {
  const r = window.RECORDING, ancien = (o, a, n) => { if (o && typeof o === "object" && !(a in o)) Object.defineProperty(o, a, { get: () => o[n], enumerable: false }); };
  const A = """ + json.dumps(FORMER["recording"]).encode() + b""";
  for (const [a, n] of Object.entries(A)) ancien(r, a, n);
  for (const l of Object.values(r.reads || {})) for (const x of Array.isArray(l) ? l : []) ancien(x, "valeur", "value");
})();"""


def parts(manifest, sort=False):
    """What is slipped at the head of the app's pages: the recording, the rules, the link and the fake Mac. {name: content}
    Connected, an app that has its own fake Mac keeps it; the method's one grafts the connection onto it, which only it knows."""
    def content(f):
        with open(f, "rb") as d:
            return d.read()
    link = f"window.LIEN_NOM = {json.dumps(manifest.link_name)};\n".encode()
    # An app built with Tauri: the method sets what Tauri sets in the page, and the table of its commands; the app's adapter, if
    # there is one, comes after and replaces it.
    if manifest.tauri is not None:
        C = manifest.contract
        table = {**{manifest.command(a): {"action": a} for a in C["actions"]}, **{manifest.command(o): {"objet": o} for o in C["objects"]}}
        link += f"window.TAURI_COMMANDES = {json.dumps(table, ensure_ascii=False)};\n".encode() + content(os.path.join(HERE, "link-tauri.js"))
    if manifest.link_adapter:
        link += content(manifest.link_adapter)
    if manifest.preload:
        # The app's preload, as it is, and what it takes in (preload.py), after what link-electron.js gives it as `electron`.
        link += (f"window.LIEN_CANAUX = {json.dumps(manifest.channels(), ensure_ascii=False)};\nwindow.LIEN_HORS = {json.dumps(sorted(manifest.outside_core))};\n".encode() + content(os.path.join(HERE, "link-electron.js"))
                 + b"\n;" + preload.bundle(manifest.preload))
    real = b"\nwindow.VRAI = '/vrai';" if manifest.connected else b""
    if not manifest.fake_mac:
        link += real
    ours = content(os.path.join(HERE, "fake-mac.js"))
    fake = b"\n;".join([content(f) for f in manifest.fake_mac] + [COMPLETE] + ([real + b" window.A_ELLE = true; window.PAGES = " + json.dumps(manifest.pages).encode() + b";", ours] if real else [])) if manifest.fake_mac else ours
    # Always under the new names, whatever the file's age; `window.RELEVE`, its former name, for an app's own fake Mac.
    r = manifest.read_recording() if any(x.get("from") for x in manifest.extra_windows.values()) else recording_renamed(read_json(manifest.recording))
    recording = json.dumps(r, ensure_ascii=False).encode()
    return {"releve.js": b"window.RECORDING = window.RELEVE = " + recording + b";\n" + FORMER_RECORDING_KEYS, "regles.js": manifest.rules_source(),
            "lien.js": link, "fake-mac.js": fake, "materials.js": content(os.path.join(HERE, "materials.js")), "font.js": font.script(sort), **({"composed.js": content(os.path.join(HERE, "composed.js"))} if manifest.composed else {})}


def made_page(manifest, prefix="/essai/"):
    """The host page of a window the Swift code composes from several pages: empty, except for the window's background;
    composed.js puts each page in its place there. It isn't the app's, and isn't written anywhere in its interface."""
    A = manifest.composed
    body = ("<!DOCTYPE html>\n<html>\n<head>\n<meta charset=\"utf-8\">\n"
             f"<title>{html.escape(A['title'])}</title>\n"
             f"<style>html, body {{ margin: 0; height: 100%; overflow: hidden; background: {A['background']}; }}"
             " body > iframe { position: absolute; border: 0; display: block; background: transparent; }</style>\n</head>\n<body>\n"
             f"<script>window.COMPOSED = {json.dumps({k: A[k] for k in ('pages', 'dependsOn')}, ensure_ascii=False)};"
             f" window.COMPOSED.fullScreen = {json.dumps(manifest.full_screen)};</script>\n"
             f'<script src="{prefix}composed.js"></script>\n</body>\n</html>\n')
    return headed(body.encode(), True, prefix)


def placed_entry(manifest):
    """The entry page path of a Tauri or Electron app, which serves each page at its place in its interface (Electron loads it
    at its path, loadFile): what it loads next to it (pont.js) is found there. Nothing for the others, whose entry page is served
    at the root."""
    return manifest.entry if (manifest.tauri is not None or manifest.electron is not None) and "/" in manifest.entry and not manifest.composed else ""


def entry_read(manifest):
    """The entry page as it is, or as Düppel makes it."""
    if manifest.composed:
        return made_page(manifest)
    with open(os.path.join(manifest.interface, manifest.entry), "rb") as d:
        return d.read()


def headed(body, host, prefix="/essai/"):
    """A page of the app, with the fake Mac at its head. A nested page only has the link: it talks to the host page's fake Mac."""
    names = ("releve.js", "regles.js", "lien.js", "fake-mac.js", "materials.js", "font.js") if host else ("lien.js", "fake-mac.js", "materials.js", "font.js")
    return body.replace(b"<head>", b"<head>" + "".join(f'<script src="{prefix}{n}"></script>' for n in names).encode(), 1)


def translated(manifest, body, name):
    """A file of the interface, with what only macOS knows (materials, system font) put another way."""
    return font.translate(materials.translate(body, name, manifest.materials), name)


def server(manifest, port=0, extra=None, received=None, editing=False):
    """The interface as it is, with the recording, the link and the fake Mac slipped at the head of its page; the link and the
    fake Mac alone at the head of the other pages, which are nested in the first. `extra`: other files to serve, {path:
    content}, or {path: function} if it is remade at each read. `received`: what the page may send, {path: function of the JSON
    received}; what it returns is sent back to the page. `editing`: the interface is being edited, the browser keeps nothing."""
    files = {**{"/essai/" + n: c for n, c in parts(manifest).items()}, **({"/" + manifest.entry: made_page(manifest)} if manifest.composed else {}),
               **(extra or {})}
    neutral = neutral_image()
    detached = {"/" + x["entry"].split("?")[0] for x in manifest.extra_windows.values()}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def local(self):
            """Only a page of this machine reads here: a foreign site posing as 127.0.0.1 (DNS rebinding) carries its own name, and
            one that would load a script from here (the recording, its real data) is reported by the browser: "cross-site"."""
            if self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost") and self.headers.get("Sec-Fetch-Site") != "cross-site":
                return True
            self.close_connection = True
            self.send_error(403)

        def do_GET(self):
            if not self.local():
                return
            path = urlsplit(self.path).path
            # A Tauri app's entry page is served at its place (see placed_entry).
            if path == "/" and placed_entry(manifest):
                q = urlsplit(self.path).query
                self.send_response(302)
                self.send_header("Location", "/" + manifest.entry + ("?" + q if q else ""))
                self.send_header("Content-Length", "0")
                return self.end_headers()
            path = "/" + manifest.entry if path == "/" or (manifest.composed and path == "/" + MADE_PAGE_BEFORE) else path
            body = files.get(path)
            dynamic = callable(body)
            body = body() if dynamic else body
            if body is None:
                f = os.path.realpath(os.path.join(manifest.interface, path.lstrip("/")))
                if f.startswith(os.path.realpath(manifest.interface) + os.sep) and os.path.isfile(f):
                    with open(f, "rb") as d:
                        body = translated(manifest, d.read(), f)
                elif name := symbols.name_of(manifest.symbols, path):
                    body, path = symbols.image(manifest.symbols, name), "/symbole.png"
                    if body is None:
                        # On a Mac, it means macOS doesn't know it: a wrong name. Elsewhere, all we can do is say so.
                        if sys.platform == "darwin":
                            return self.send_error(404)
                        manifest.undrawn_symbols.add(name)
                        body = symbols.to_draw()
                elif any(path.startswith(c.rstrip("/") + "/") for c in manifest.served):
                    # What the app makes and serves itself: a neutral image, the same whatever the file.
                    body, path = neutral, "/neutre.png"
                else:
                    return self.send_error(404)
                if path.endswith((".html", ".htm")):
                    if b"<head>" not in body:
                        return self.send_error(500, "the page has no <head>")
                    # A separate window's page, opened alone on a scene, has its own fake Mac, like the entry page.
                    alone = path in detached and "lieu" in parse_qs(urlsplit(self.path).query)
                    body = headed(body, alone or path == "/" + manifest.entry)
            kind = mimetypes.guess_type(path)[0] or "text/plain"
            self.send_response(200)
            self.send_header("Content-Type", kind + ("; charset=utf-8" if "text" in kind or "javascript" in kind else ""))
            self.send_header("Content-Length", str(len(body)))
            # A browser that doesn't say where the request comes from still refuses to give this file to a page of another site.
            self.send_header("Cross-Origin-Resource-Policy", "same-site")
            # To use it, each file is read again: it is being edited. For the test, the browser keeps it.
            self.send_header("Cache-Control", "no-store" if port or editing or dynamic else "max-age=3600")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            on_post, host = (received or {}).get(self.path), self.headers.get("Host", "")
            # Only the page served here may send: another site open in the same browser is refused.
            if not on_post or host.split(":")[0] not in ("127.0.0.1", "localhost") or self.headers.get("Origin") != "http://" + host:
                self.close_connection = True
                return self.send_error(403)
            try:
                outcome = on_post(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)))))
            except (ValueError, KeyError, TypeError):
                self.close_connection = True
                return self.send_error(400)
            if outcome is None:
                self.send_response(204)
                return self.end_headers()
            body = json.dumps(outcome, ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    class Server(ThreadingHTTPServer):
        request_queue_size, daemon_threads = 256, True

        def handle_error(self, request, address):
            # A window that closes cuts its connections: it isn't a failure of the test.
            if not isinstance(sys.exc_info()[1], ConnectionError):
                super().handle_error(request, address)
    return Server(("127.0.0.1", port), Handler)


def context(m):
    """The browser settings, taken from a setting's means (manifest.means)."""
    return {there: m[here] for here, there in (("language", "locale"), ("theme", "color_scheme"), ("contrast", "contrast")) if here in m}


class Window:
    def __init__(self, nav, manifest, address, scene, shape, lights, breaking=None, js="", setting=None):
        self.means = m = manifest.means({**manifest.start(), **(setting or {})})
        self.f, self.address, self.scene, self.errors, self.exits = manifest, address, scene, [], []
        self.full = shape.get("fullScreen", False)
        # Without the page's security policy (CSP): what the test sets in it (the font, the materials) would clash with it.
        self.page = nav.new_page(viewport={"width": shape["size"][0], "height": shape["size"][1]}, reduced_motion="reduce", bypass_csp=True, **context(m))
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        # A missing file is reported by its path, not by the browser's message, which doesn't name it.
        self.page.on("console", lambda m: m.type == "error" and not m.text.startswith("Failed to load resource") and self.errors.append(m.text))
        self.page.on("response", lambda r: r.status >= 400 and self.errors.append(
            f"{urlsplit(r.url).path}: " + ("missing, neither in the interface nor in the paths the manifest says the app serves" if r.status == 404 else f"the test server answers {r.status}")))
        self.page.on("dialog", lambda d: (self.errors.append("a browser dialog opens: " + d.message), d.dismiss()))
        self.page.on("popup", lambda p: (self.exits.append("another window"), p.close()))
        self.page.on("request", lambda r: r.url.startswith((address, "data:", "blob:")) or self.exits.append(r.url))
        # The host page isn't left; a frame may change page, without leaving the interface.
        self.page.on("framenavigated", lambda c: (c.url.split("#")[0] == self.here() if c.parent_frame is None else c.url.startswith((address + "/", "about:")))
                     or self.exits.append(c.url))
        self.page.add_init_script(IN_PAGE + EXITS)
        if m["storage"]:
            self.page.add_init_script(f"try {{ for (const [k, v] of Object.entries({json.dumps(m['storage'])})) localStorage.setItem(k, v); }} catch (e) {{}}")
        for x in m["scripts"]:
            self.page.add_init_script(path=x)
        if breaking:
            self.page.add_init_script(BREAKS[breaking].replace("FEUXX", str(lights[0])).replace("FEUXY", str(lights[1])))
        if js:
            self.page.add_init_script(js)
        self.fresh()

    def here(self):
        page = self.f.page_of(self.scene) or placed_entry(self.f)
        return f"{self.address}/{page}{'&' if '?' in page else '?'}lieu={quote(self.scene)}" + "".join(f"&{quote(k)}={quote(str(v))}" for k, v in self.means["url"].items())

    def fresh(self):
        self.page.goto(self.here())
        self.page.evaluate("(p) => ESSAI.ouverte(p)", PATIENCE * 1000)
        for where, v in self.means["set"].items():
            self.page.evaluate("([o, c, v]) => { FAUX_MAC.poser(o, c, v); return ESSAI.calme(); }", [*where.split(".", 1), v])
        if self.full and (p := self.f.full_screen):
            self.page.evaluate("([o, c]) => { FAUX_MAC.poser(o, c, true); return ESSAI.calme(); }", [p["object"], p["field"]])

    def received(self):
        return self.page.evaluate("FAUX_MAC.recus")

    def offered(self):
        return self.page.evaluate("ESSAI.offerts()")

    def undrawn(self):
        """The page's texts of which nothing can be seen: (lasting, passing)."""
        def shots(texts):
            return [self.page.screenshot(clip={"x": t[1], "y": t[2], "width": t[3], "height": t[4]}, animations="disabled", caret="hide") for t in texts]

        def silent(texts):
            shown = shots(texts)
            self.page.evaluate("ESSAI.taire(true)")
            try:
                hidden = shots(texts)
            finally:
                self.page.evaluate("ESSAI.taire(false)")
            return [t for t, a, s in zip(texts, shown, hidden) if a == s]
        if not (m := silent(self.page.evaluate("ESSAI.textes()"))):
            return [], []
        time.sleep(REDRAW)
        remaining = {t[0] for t in silent(self.page.evaluate("ESSAI.textes()")) if t in m}
        return sorted(remaining), sorted({t[0] for t in m} - remaining)

    def click(self, b, free_patience=PATIENCE):
        """A real mouse click, and its effect waited for up to PATIENCE: {partis, change, deplie, ecran, libre}. None if the target
        is gone. The screen before is taken with the mouse placed: what the hover does isn't the click's effect. `free_patience`:
        the patience of a click from which nothing is expected (a choice already made)."""
        if not (where := self.page.evaluate("(k) => ESSAI.viser(k)", b["k"])):
            return None
        self.page.mouse.move(where["x"], where["y"])
        free = self.page.evaluate("ESSAI.avant()")
        try:
            self.page.mouse.click(where["x"], where["y"])
            r = self.page.evaluate("(p) => ESSAI.effet(p)", (free_patience if free else PATIENCE) * 1000)
            # WebKit only recomputes the hover a moment after the page changed under the mouse: an image taken before would keep
            # hovered what a menu has just covered, or not, depending on the machine's load. The mouse, put back at the same
            # point, recomputes it at once.
            self.page.mouse.move(where["x"], where["y"])
            self.page.evaluate("ESSAI.calme()")
            self.exits += self.page.evaluate("SORTIES.splice(0)")
        except Exception:
            # The page went away before our eyes: `framenavigated` noted where. Otherwise, the failure is ours.
            if not self.exits:
                raise
            r = {"partis": [], "change": True, "deplie": True, "ecran": ""}
        return {**r, "libre": free}


_BROWSERS = {}


def process_browser(engine="webkit"):
    """One browser per process and per engine (WebKit, or Chromium for Electron), for all its jobs: opening it costs more than
    most of them."""
    if engine not in _BROWSERS:
        from playwright.sync_api import sync_playwright
        if not _BROWSERS:
            _BROWSERS["playwright"] = sync_playwright().start()
        _BROWSERS[engine] = browser.launch(_BROWSERS["playwright"], engine)
    return _BROWSERS[engine]


def clicks_in_a_row(shape, scene):
    """How many clicks in a row, in this window shape: a number, or a number per scene ("*" for the others)."""
    n = shape.get("clicks", 0)
    return n.get(scene, n.get("*", 0)) if isinstance(n, dict) else n


class Job:
    """A job in a process: a window open on a scene, in a window shape, and what was seen there. It decides nothing."""
    def __init__(self, job):
        manifest_path, scene, shape_name, address, breaking = job
        manifest = self.manifest = Manifest(manifest_path)
        self.lights = manifest.window_of(scene)["trafficLights"]
        # A fault: its rule, where, its text, and whether it stays silent when already reported elsewhere in this scene.
        self.faults, self.actions, self.unruled, self.late, self.places = [], set(), set(), set(), set()
        self.f = Window(process_browser(manifest.engine), manifest, address, scene, shape_size(manifest, shape_name, scene), self.lights, breaking)

    def outcome(self, **fields):
        self.f.page.close()
        return {**fields, "faults": self.faults, "actions": self.actions, "unruled": self.unruled, "late": self.late, "places": self.places}

    def fault(self, r, where, t):
        self.faults.append((r, where, t, False))

    def report(self, where, sent):
        f = self.f
        for m in sent:
            for x in message_differences(self.manifest.contract, m):
                self.fault("R3", where, x)
            if isinstance(m, dict) and m.get("geste") == "faire":
                self.actions.add(m["action"])
        for x in f.page.evaluate("FAUX_MAC.horsReleve.splice(0)"):
            self.fault("R3", where, f"{x['objet']} {json.dumps(x['params'], ensure_ascii=False)}: outside the recording, add a read to the checks")
        self.unruled.update(f.page.evaluate("FAUX_MAC.sansRegle.splice(0)"))
        for s in f.exits:
            self.fault("R3", where, f"the interface leaves itself: {s}")
        for e in f.errors:
            # A missing file is missing at each opening of the page: it is reported once per scene, not once per click.
            self.faults.append(("R4", where, e[:160], e.startswith("/")))
        f.exits.clear()
        f.errors.clear()

    def doubtful_places(self):
        """In a window the Swift code composes: why the pages' placement, at this moment, isn't a recorded one."""
        pl = self.f.page.evaluate("window.PLACEMENTS || null")
        return pl["why"] if pl and not pl["verified"] else ""

    def look(self, where, offered):
        """R1 and R5 on what can be seen; then each open layer is closed, the top one first, and what it covered is judged in
        turn. A covered button that goes away with the layer belonged to it: its own modal makes it unreachable."""
        f = self.f
        if pl := self.doubtful_places():
            self.places.add(f"{where or 'at the start'}: {pl}")

        def fault(r, t):
            # Under placements the recording doesn't give, what covers or lies under the traffic lights isn't proven: reported apart.
            if r in ("R1", "R5") and self.doubtful_places():
                self.places.add(f"{where}{r} {t}, seen under these placements")
                return
            # The same defect, still there after a click, isn't reported again.
            self.faults.append((r, where, t, True))

        def unreachable(b):
            fault("R1", f"\"{b['nom']}\" " + ("is outside the window, and no scroll brings it in" if b["hors"] else
                                             f"is covered by {b['par']}, which can't be seen" if b["piege"] else f"is covered by {b['par']}"))

        def still_covered(b):
            # The mouse stays where the previous click left it, and what its hover opens (a volume slider) may cover a neighbour. A
            # person heading for the target makes it go away: we move the mouse there, and look again.
            if b["hors"]:
                return True
            f.page.mouse.move(*b["ou"])
            f.page.evaluate("ESSAI.calme()")
            return not any(x["atteint"] for x in f.offered() if (x["genre"], x["nom"]) == (b["genre"], b["nom"]))

        def lights_clear():
            if not f.full:
                for t in f.page.evaluate("(r) => ESSAI.sous(r)", self.lights):
                    fault("R5", f"\"{t}\" is under the window's traffic lights")
        for t, a in f.page.evaluate("(a) => ESSAI.pannes(a)", self.manifest.intended_braces):
            fault("R4", f"\"{t}\" is shown as it is" if a == "texte" else f"\"{t}\" is read as it is ({a})")
        lasting, passing = f.undrawn()
        for t in lasting:
            fault("R4", f"\"{t}\" is in the page, and isn't drawn")
        self.late.update(f"{where}\"{t}\"" for t in passing)
        lights_clear()
        for c in f.page.evaluate("(l) => FAUX_MAC.ouverts(l)", self.manifest.layers):
            if not any(b["atteint"] for b in offered):
                fault("R1", f"\"{c}\" is open, and nothing in it can be reached")
            f.page.evaluate("(c) => { FAUX_MAC.fermer(c); return ESSAI.calme(); }", c)
            beneath = f.offered()
            remaining = {(b["genre"], b["nom"]) for b in beneath}
            for b in offered:
                if not b["atteint"] and (b["genre"], b["nom"]) not in remaining:
                    unreachable(b)
            offered = beneath
            lights_clear()
        for b in offered:
            if not b["atteint"] and still_covered(b):
                unreachable(b)

    def replay(self, path):
        """The clicks of a path, from a fresh interface, each found again by its kind and its rank."""
        f = self.f
        for kind, rank, _ in path:
            same = [b for b in f.offered() if b["genre"] == kind and b["atteint"]]
            if rank >= len(same) or f.click(same[rank]) is None:
                self.fault("R2", where_is(path), "this path can't be replayed: the interface doesn't react the same way twice")
                return False
        if path:
            f.errors.clear()
            f.exits.clear()
        return True


def shape_size(manifest, shape_name, scene=None):
    """A window shape of the manifest, in points. A separate window has its minimum size, and the size it opens at, instead of
    the first window shape's; enlarged or full screen, it is a window like any other."""
    shape = manifest.shapes[shape_name]
    if shape["size"] == "min":
        return {**shape, "size": manifest.window_of(scene)["minSize"]}
    return {**shape, "size": manifest.window_of(scene)["size"]} if scene in manifest.extra_windows and shape_name == next(iter(manifest.shapes)) else shape


def where_is(path):
    return "".join(n + " › " for _, _, n in path)


def see(job, path):
    """In a process: judge the state a path leads to, and say what offers itself there. A state opened by a click is judged like
    the others. An overlay that covers what it hides on purpose must say so (inert): the keyboard and screen readers need it too."""
    p = Job(job)
    if not p.replay(path):
        return p.outcome(offered=[])
    offered = p.f.offered()
    if not path and (p.f.page.evaluate("ESSAI.vide()") or not offered):
        p.fault("R4", "", "nothing on screen, or nothing that offers itself to a click")
    p.look(where_is(path), offered)
    if not path:
        p.report("", p.f.received())
    return p.outcome(offered=offered)


def play(job, path, batch):
    """In a process: a few clicks, each from the state a path leads to. Returns, for each, the new screen it opens."""
    p, where, screens, clicks = Job(job), where_is(path), [], 0
    intact = p.replay(path)
    if not intact:
        return p.outcome(screens=[None] * len(batch), clicks=0)
    for b in batch:
        if not intact:
            p.f.fresh()
            if not p.replay(path):
                break
        if (r := p.f.click(b)) is None:
            intact = False
            screens.append(None)
            continue
        sent, change = r["partis"], r["change"]
        intact, clicks = not sent and not change and not r["deplie"], clicks + 1
        if not sent and not change and not p.f.exits and not b["liste"] and not b["clavier"] and not r["libre"]:
            p.fault("R2", where, f"\"{b['nom']}\": the click does nothing")
        p.report(f"{where}\"{b['nom']}\": ", sent)
        # What the hover has opened (a submenu) is tested too.
        screens.append(hashlib.sha256(r["ecran"].encode()).hexdigest() if change or r["deplie"] else None)
    return p.outcome(screens=screens + [None] * (len(batch) - len(screens)), clicks=clicks)


def attempt(workers, job):
    """A scene in a window shape. What to click is decided here; the processes of `fils` click. The choice of clicks doesn't depend
    on what they give, only on the states they start from: all those of the same depth are therefore played at the same time."""
    manifest_path, scene, shape_name, _, breaking = job
    depth = 1 if breaking else clicks_in_a_row(Manifest(manifest_path).shapes[shape_name], scene)
    faults, seen, clicks, actions, unruled, screens, late, places = [], {}, 0, set(), set(), set(), set(), set()

    def keep(r):
        for rule, where, t, once in r["faults"]:
            if (rule, where + t) not in faults and not (once and any(rule == x and d.endswith(t) for x, d in faults)):
                faults.append((rule, where + t))
        actions.update(r["actions"])
        unruled.update(r["unruled"])
        late.update(r["late"])
        places.update(r["places"])
        return r

    # A state to test: the path that leads there, and what was already offered before its last click.
    states = [((), set())]
    for step in range(max(depth, 1)):
        views = [workers.submit(see, job, path) for path, _ in states]
        batches = []
        for (path, known), v in zip(states, views):
            here, ranks, chosen = keep(v.result())["offered"], {}, []
            for b in here if depth else []:
                if not b["atteint"]:
                    continue
                g, rank = b["genre"], ranks.get(b["genre"], 0)
                ranks[g] = rank + 1
                if (g, b["nom"]) in known or seen.get(g, 0) >= PER_KIND:
                    continue
                seen[g] = seen.get(g, 0) + 1
                chosen.append((b, rank))
            for k in range(0, len(chosen), PER_BATCH):
                batch = chosen[k:k + PER_BATCH]
                batches.append((path, here, batch, workers.submit(play, job, path, [b for b, _ in batch])))
        states = []
        for path, here, batch, played in batches:
            r = keep(played.result())
            clicks += r["clicks"]
            for (b, rank), screen in zip(batch, r["screens"]):
                # A screen already promised to be examined isn't examined twice.
                if screen and step + 1 < depth and screen not in screens:
                    screens.add(screen)
                    states.append((path + ((b["genre"], rank, b["nom"]),), {(x["genre"], x["nom"]) for x in here}))
    return scene, shape_name, clicks, actions, unruled, faults, late, places


def main():
    f, wanted, opt = options(__doc__)
    recording = f.read_recording()
    port = 8790 if "--serve" in opt else 0
    s = server(f, port)
    address = f"http://127.0.0.1:{s.server_address[1]}"
    if port:
        print("The interface in front of the fake Mac: " + "  ".join(f"{address}/?lieu={quote(l)}" for l in recording["scenes"]), flush=True)
        s.serve_forever()
    threading.Thread(target=s.serve_forever, daemon=True).start()
    browser.ensure(f.engine)
    if unknown := set(wanted) - set(recording["scenes"]):
        sys.exit(f"✗ not in the recording: {', '.join(unknown)}")
    scenes = wanted or list(recording["scenes"])
    n = next((int(o.split("=")[1]) for o in opt if o.startswith("--parallel=")), 2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2)
    # Each window spends most of its time waiting: two per core on a machine of ours, two in all on a Mac in use.
    spawn = multiprocessing.get_context("spawn")
    path = next(a for a in sys.argv[1:] if not a.startswith("--"))
    first = next(iter(f.shapes))
    if "--mutate" in opt:
        # An app that shows braces on purpose doesn't need to see the breaks that plant some.
        breaks = [c for c in BREAKS if not (f.intended_braces and c in WITH_BRACES) and (c != "R3" or f.f_contract)
                  and (f.composed or c not in COMPOSED_ONLY)]
        with ProcessPoolExecutor(n, spawn) as workers, ThreadPoolExecutor(len(breaks)) as scene_threads:
            told = list(scene_threads.map(lambda r: attempt(workers, (path, scenes[0], first, address, r)), breaks))
        # "R4 fichier absent" and "R4 dessin" must be caught themselves, not another R4 fault.
        own = {"R1 page": "which can't be seen", "R4 fichier absent": "/broken/", "R4 dessin": "\"broken\" is in the page, and isn't drawn"}
        views = {r: any(x == r.split()[0] and own.get(r, "") in t for x, t in d[5]) for r, d in zip(breaks, told)}
        for r, view in views.items():
            print(f"{'✓' if view else '✗'} {r}: the deliberate break is {'caught' if view else 'missed'}")
        sys.exit(0 if all(views.values()) else 1)
    # The longest first: at the end, nobody waits for the last one.
    jobs = sorted(((-clicks_in_a_row(f.shapes[x], l), x, l) for x in f.shapes for l in scenes), key=lambda t: t[0])
    clicks, actions, unruled, wrong, late_ones, started, unchecked = 0, set(), set(), {}, {}, time.monotonic(), {}
    # One thread per scene, which only waits: the processes do the work.
    with ProcessPoolExecutor(n, spawn) as workers, ThreadPoolExecutor(len(jobs)) as scene_threads:
        for t in as_completed([scene_threads.submit(attempt, workers, (path, l, x, address, None)) for _, x, l in jobs]):
            scene, shape, k, a, sr, faults, er, pl = t.result()
            for x in pl:
                unchecked.setdefault(x, []).append(f"{scene} ({shape})")
            for x in er:
                late_ones.setdefault(x, []).append(f"{scene} ({shape})")
            clicks, actions, unruled = clicks + k, actions | a, unruled | sr
            print(f"{'✗' if faults else '✓'} {scene}, {shape}" + (f": {k} clicks" if k else ""), flush=True)
            for x in faults:
                wrong.setdefault(x, []).append(f"{scene} ({shape})")
    # The same fault seen in ten scenes is one fault, reported once.
    for (r, t), where in sorted(wrong.items()):
        print(f"✗ {r} {t}\n     in {', '.join(where[:4])}" + (f" and {len(where) - 4} more" if len(where) > 4 else ""))
    for t, where in sorted(late_ones.items()):
        print(f"  drawn late: missing once settled, there {REDRAW} s later (passing, not a fault): {t}\n     in {', '.join(where[:4])}" + (f" and {len(where) - 4} more" if len(where) > 4 else ""))
    for t, where in sorted(unchecked.items()):
        print(f"  page placement not checked, taken from the nearest recorded one (not a fault, not a proof): {t}\n     in {', '.join(where[:4])}" + (f" and {len(where) - 4} more" if len(where) > 4 else ""))
    if f.undrawn_symbols:
        print(f"  symbols shown as a dotted frame, for lack of being drawn: {', '.join(sorted(f.undrawn_symbols))}. On a Mac: symbols.py, then commit")
    A = f.contract["actions"]
    if not f.f_contract:
        print("  the manifest gives no contract: the requests to the Mac aren't judged (R3)")
    if unruled:
        print(f"  accepted without effect, for lack of a rule in the fake Mac: {', '.join(sorted(unruled))}")
    if never := sorted(set(A) - actions):
        print(f"  never asked for by the interface in this test: {', '.join(never)}")
    print(f"{clicks} clicks, {len(scenes)} scenes, {len(f.shapes)} window shapes, {len(actions & set(A))} contract actions out of {len(A)}, "
          f"{len(wrong)} fault(s), {time.monotonic() - started:.0f} s")
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
