#!/usr/bin/env python3
"""La moitié « interface » : la vraie interface, essayée à la souris dans WebKit devant le faux Mac (dans
Chromium pour une app faite avec Electron). Sans Mac : sous Linux comme
ailleurs. Elle ne connaît aucun écran, aucun bouton, aucun parcours ; l'interface peut changer du tout au tout.

    python3 methode/interface.py <app.json> [lieu…]       tous les lieux du relevé, ou ceux-là
    python3 methode/interface.py <app.json> --epreuve     une casse posée exprès par règle : chacune doit se voir
    python3 methode/interface.py <app.json> --servir      l'interface seule dans un navigateur ; fenetre.py la montre en fenêtre et en pleine taille
    … --a-la-fois=<n>                                     combien de fenêtres en même temps

  R1. ce qui s'offre au clic s'atteint : ni couvert, ni hors de la fenêtre. Un défilement peut le dégager d'une barre qui se
      voit, pas d'une bande transparente. Une modale couvre exprès : la fenêtre se juge une fois la modale fermée ;
  R2. un clic a un effet : une demande au Mac, ou l'écran change. Un choix déjà fait (l'onglet choisi, le bouton radio coché,
      la page où l'on est) n'en attend aucun ;
  R3. ce qui part au Mac est au contrat, et rien ne quitte l'interface ;
  R4. aucune erreur, aucun fichier absent (hors des chemins `servis` de la fiche), aucun lieu vide, aucun texte présent
      dans la page qui ne se dessine pas, aucune valeur de programme à l'écran ni dans les noms lus par l'accessibilité (null,
      undefined, NaN, [object Object], Invalid Date, une variable de texte restée telle quelle comme {qui}). Une app qui
      montre des accolades exprès le dit dans sa fiche (`accoladesVoulues`) ;
  R5. en fenêtre, rien ne se trouve sous les feux du Mac (rouge, orange, vert). En plein écran, ils n'y sont plus.
R1, R4 et R5 valent dans chaque forme de fenêtre de la fiche ; les clics se jouent dans celles qui en demandent
(`clics`). Ce qui apparaît après un clic est essayé à son tour, jusqu'à ce nombre de clics de suite."""
import hashlib, html, json, mimetypes, multiprocessing, os, struct, sys, threading, time, zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

import matieres, navigateur, police, preload, symboles
from fiche import Fiche, ecarts_message, options

ICI = os.path.dirname(os.path.abspath(__file__))
# Deux boutons d'un même genre suffisent : la centième ligne d'une liste ne dit rien de plus que la deuxième. Le genre d'un
# bouton est sa place dans la page (ses parents) et sa forme. Côte à côte, jusqu'à FRATRIE, chacun compte pour un genre : ce sont
# des commandes différentes ; au-delà, c'est une liste. De même pour les blocs qui les contiennent, jusqu'à BLOCS : un menu et son
# sous-menu se ressemblent, et ne disent pas la même chose.
PAR_GENRE = 2
FRATRIE = 12
BLOCS = 3
# Le temps laissé à un clic pour agir, en secondes : seul un clic sans effet l'attend en entier.
PATIENCE = 3
# Un texte ne se dessine pas si sa place, photographiée, reste la même quand on l'efface : rien de ce qu'on voit n'y venait de lui.
# Un texte pâle, qui change la photo même d'un rien, se dessine. Le regard se refait après REDESSIN secondes : un texte dessiné
# entre-temps l'était en retard, une gêne passagère qui se dit à part, sans être une faute. Seul ce qui reste non dessiné en est une.
REDESSIN = 1
# Combien de clics un processus joue avant de rendre la main : un lieu qui en demande deux cents se partage entre tous.
PAR_LOT = 4

# Les outils posés dans la page avant elle : ce qui s'offre, ce qui s'atteint, ce qui se voit.
DANS_LA_PAGE = r"""window.ESSAI = (() => {
  const Q = 'button, a[href], select, summary, input, textarea, [role=button], [role=tab], [role=menuitem], [role=option], [role=switch], [role=checkbox], [role=link], [role=radio], [role=combobox], [tabindex="0"]';
  const DEJA_CHOISI = '[role=tab][aria-selected=true], [role=radio][aria-checked=true], input[type=radio]:checked, [aria-current]:not([aria-current=false])';
  // Une interface peut être faite d'une page hôte et de pages emboîtées (iframe) : tout se juge dans la fenêtre entière. Une
  // cible d'un cadre a pour parents ceux de sa page, puis le cadre et les siens ; ses positions se ramènent à la fenêtre. Un
  // cadre d'une autre origine ne se lit pas : il reste fermé à l'essai.
  const css = (e) => e.ownerDocument.defaultView.getComputedStyle(e);
  const cadre = (d) => { try { return d.defaultView && d.defaultView.frameElement; } catch (x) { return null; } };
  const interieur = (f) => { try { return f.contentDocument; } catch (x) { return null; } };
  const parents = (e) => { const l = []; for (let p = e.parentElement || cadre(e.ownerDocument); p; p = p.parentElement || cadre(p.ownerDocument)) l.push(p); return l; };
  const cadres = (e) => parents(e).filter((p) => /^I?FRAME$/.test(p.tagName));
  const docs = () => { const l = [document]; for (let k = 0; k < l.length; k++) for (const f of l[k].querySelectorAll('iframe, frame')) { const d = interieur(f); if (d && d.documentElement) l.push(d); } return l; };
  const tous = (q) => docs().flatMap((d) => [...d.querySelectorAll(q)]);
  // Où commence, dans la fenêtre, la vue d'une page : la somme des cadres qui l'emboîtent.
  const decale = (d) => {
    let x = 0, y = 0;
    for (let f = cadre(d); f; f = cadre(f.ownerDocument)) { const r = f.getBoundingClientRect(), s = css(f); x += r.left + f.clientLeft + parseFloat(s.paddingLeft); y += r.top + f.clientTop + parseFloat(s.paddingTop); }
    return [x, y];
  };
  const ramene = (r, [x, y]) => ({ left: r.left + x, right: r.right + x, top: r.top + y, bottom: r.bottom + y, width: r.width, height: r.height });
  const boite = (e) => ramene(e.getBoundingClientRect(), decale(e.ownerDocument));
  // Ce qui se trouve sous la souris en un point de la fenêtre, jusque dans les cadres.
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
  const nomme = (v) => (v ? v.tagName.toLowerCase() + (v.id ? '#' + v.id : v.classList[0] ? '.' + v.classList[0] : '') : 'rien');
  // Le nom d'une commande, comme on la désignerait : ce que lit l'accessibilité, ce qui y est écrit, ou son étiquette.
  const etiquette = (e) => [...(e.labels || [])].flatMap((b) => [...b.childNodes].filter((n) => !n.contains(e))).map((n) => n.textContent).join(' ').trim();
  const appele = (e) => (e.getAttribute('aria-label') || e.title || etiquette(e) || (e.tagName === 'SELECT' ? '' : e.innerText) || e.placeholder || e.id || e.tagName).trim().replace(/\s+/g, ' ');
  const centre = (e) => { const r = boite(e); return [r.left + r.width / 2, r.top + r.height / 2]; };
  // Ce qui se trouve vraiment sous la souris, au centre de l'élément. Hors de la vue d'un cadre, c'est hors de la fenêtre.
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
  // Amener l'élément par un défilement qu'une personne peut faire : un bloc « overflow: hidden » ne défile pas à la souris,
  // même si scrollIntoView sait le déplacer.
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
  // L'élément est-il coupé par le bord d'un bloc qui défile ? Alors ce qui se trouve à sa place ne le couvre pas.
  const coupe = (e) => {
    const [x, y] = centre(e);
    return parents(e).some((p) => { if (css(p).overflow === 'visible') return false; const r = boite(p); return x < r.left || x > r.right || y < r.top || y > r.bottom; });
  };
  // Ce qui couvre l'élément se voit-il à cet endroit ? Une bande transparente avale le clic d'un bouton qu'on croit libre. Le
  // calque peut être dans la page hôte, au-dessus du cadre.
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
  // Une page emboîtée qui se charge encore n'est pas un écran au calme.
  // Une animation qui finit (une page qui apparaît en fondu) n'est pas encore l'écran au calme ; une animation sans fin ne l'empêche pas.
  const prets = () => tous('iframe, frame').every((f) => { const d = interieur(f); return !d || !f.getAttribute('src') || (d.readyState === 'complete' && d.URL !== 'about:blank'); })
    && docs().every((d) => !d.getAnimations || d.getAnimations().every((a) => a.playState !== 'running' || !(a.effect && a.effect.getComputedTiming().endTime < Infinity)));
  const texte = (d, f) => { if (!d.body) return; const t = d.createTreeWalker(d.body, NodeFilter.SHOW_TEXT); for (let n; (n = t.nextNode());) if (!/^(SCRIPT|STYLE)$/.test(n.parentElement.tagName)) f(n); };
  let vise = null, ou = null, repos = null, ecran = null, recus = 0, tus = [];
  const unPeu = () => new Promise((r) => setTimeout(r, 25));
  return {
    offerts() {
      const l = places();
      const toutes = cibles();
      // D'abord tout juger sans rien bouger : amener une cible déplace ses voisines.
      const poses = toutes.map((e) => ({ ou: centre(e).map(Math.round), la: !!dessus(e).oui }));
      const pieges = toutes.map((e) => { const la = dessus(e); return !la.oui && !la.hors && !coupe(e) && !peint(e) ? la : null; });
      const r = toutes.map((e, k) => {
        const piege = !!pieges[k], d = pieges[k] || amener(e);
        // Un « tabindex » sur un simple bloc le rend atteignable au clavier : ce n'est pas une promesse de clic.
        const clavier = !e.matches(Q.replace(', [tabindex="0"]', ''));
        return { k, ...poses[k], atteint: !!d.oui, hors: !!d.hors, piege, par: d.par || '', clavier, liste: e.tagName === 'SELECT',
          genre: genre(e),
          nom: appele(e).slice(0, 60) };
      });
      remettre(l);
      return r;
    },
    /// La k-ième cible, amenée sous la souris : où cliquer, dans la fenêtre.
    viser(k) { const e = cibles()[k]; if (!e || !amener(e).oui) return null; vise = e; const [x, y] = centre(e); ou = { x, y }; repos = this.empreinte(); return ou; },
    /// Regarder se fait dans la page, d'une seule demande : une empreinte est longue, et il en faut une dizaine par clic.
    /// `calme` : jusqu'à `pareils` regards de suite identiques, les cadres chargés. `avant` : l'écran, la souris posée. `effet` :
    /// jusqu'à ce qu'un message parte ou que l'écran change, puis jusqu'au calme.
    async calme(auPlus = 3000, pareils = 3) {
      let avant = null, n = 0;
      for (const fin = performance.now() + auPlus; performance.now() < fin && n < pareils; await unPeu()) { const ici = this.empreinte(); n = ici === avant && prets() ? n + 1 : 0; avant = ici; }
      return avant;
    },
    async avant() {
      ecran = await this.calme(); recus = FAUX_MAC.recus.length;
      // Le survol a pu redessiner la cible : c'est celle qui se trouve sous la souris qui compte.
      const la = auPoint(ou.x, ou.y);
      vise = la && la.closest(Q) || vise;
      // Un champ où l'on écrit déjà, un menu que le survol a déplié, un choix déjà fait (l'onglet choisi, le bouton radio coché,
      // la page où l'on est) : le clic n'a plus rien à y faire. Une case à cocher et un bouton qui s'enfonce changent à chaque clic.
      return (vise.matches('input, textarea') && vise === vise.ownerDocument.activeElement) || (vise.hasAttribute('aria-haspopup') && vise.getAttribute('aria-expanded') === 'true')
        || vise.matches(DEJA_CHOISI);
    },
    async effet(patience) {
      for (const fin = performance.now() + patience; performance.now() < fin && FAUX_MAC.recus.length === recus && this.empreinte() === ecran;) await unPeu();
      const ici = await this.calme();
      return { partis: FAUX_MAC.recus.slice(recus), change: ici !== ecran, deplie: ici !== repos, ecran: ici };
    },
    /// Le temps que l'interface s'ouvre : elle a parlé au Mac, elle montre quelque chose, et plus rien ne bouge.
    async ouverte(patience) {
      for (const fin = performance.now() + patience; performance.now() < fin && (!FAUX_MAC.recus.length || this.vide() || !prets());) await unPeu();
      await this.calme();
    },
    /// L'écran en une empreinte : ce qui s'y lit, ses états, ses défilements, et ceux de chaque cadre. Le focus d'un simple
    /// bouton n'en est pas : WebKit le donne sous Linux et pas sur le Mac, et il ferait passer un clic mort pour un clic qui agit.
    empreinte() {
      const l = tous('*');
      return docs().map((d) => {
        const a = d.activeElement, saisit = a && a.matches('input, textarea, [contenteditable]');
        return (d === document ? '' : d.URL) + d.documentElement.className + d.documentElement.style.cssText + (d.body ? d.body.className + d.body.innerHTML.replace(/\d+:\d\d(:\d\d)?/g, '') : '')
          + [...d.querySelectorAll('input, textarea, select')].map((e) => e.value + e.checked).join() + (saisit ? 'saisie' + l.indexOf(a) : '');
      }).join('|') + places().map(([, t, g]) => Math.round(t) + '/' + Math.round(g)).join();
    },
    /// Ce qui se voit (un texte, une image, une cible) dans un rectangle de la fenêtre.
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
    /// Un oubli du code qui arrive jusqu'aux yeux ou aux oreilles : une valeur absente, ou une variable de texte qui n'a pas
    /// reçu la sienne, écrite telle quelle. [texte, où] : où est « texte », ou l'attribut qui donne le nom lu. Dans chaque page.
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
    /// Tout ce qui se lit et se clique, avec sa place, même plus bas que la fenêtre : de quoi dire en mots ce qui change d'une
    /// version à l'autre. [genre, nom, état, x, y, largeur, hauteur]
    inventaire() {
      const l = [], net = (t) => t.trim().replace(/\s+/g, ' ').slice(0, 80);
      const pose = (genre, nom, etat, r) => l.push([genre, nom, etat, ...[r.left, r.top, r.width, r.height].map(Math.round)]);
      for (const e of tous(Q)) if (visible(e)) {
        const etat = [e.disabled || e.getAttribute('aria-disabled') === 'true' ? 'inactif' : '', e.checked || ['aria-checked', 'aria-selected', 'aria-pressed'].some((a) => e.getAttribute(a) === 'true') ? 'choisi' : '',
          e.matches('input:not([type=checkbox]):not([type=radio]), textarea, select') && e.value ? 'contient « ' + net(e.value) + ' »' : ''].filter(Boolean).join(', ');
        pose(e.getAttribute('role') || e.tagName.toLowerCase(), appele(e).slice(0, 80), etat, boite(e));
      }
      for (const d of docs()) {
        const z = decale(d);
        texte(d, (n) => { const p = n.parentElement; if (!n.data.trim() || p.closest(Q) || !visible(p)) return; const r = d.createRange(); r.selectNodeContents(n); pose('texte', net(n.data), '', ramene(r.getBoundingClientRect(), z)); });
      }
      return l;
    },
    vide: () => docs().every((d) => !d.body || !d.body.innerText.trim()),
    /// Les textes qui devraient se voir, dans chaque page : leur place dans la fenêtre, rognée par ce qui les coupe, et rien
    /// d'autre par-dessus. Deux par genre suffisent, comme pour les clics. [texte, x, y, largeur, hauteur]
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
    /// Effacer les textes trouvés par textes() sans rien déplacer, puis les rendre : leur encre seule devient transparente.
    taire(oui) {
      for (const e of tus) {
        if (oui) { e.dataset.essaiStyle = e.getAttribute('style') ?? '\u0000'; e.style.setProperty('-webkit-text-fill-color', 'transparent', 'important'); e.style.setProperty('text-shadow', 'none', 'important'); e.style.setProperty('text-decoration-color', 'transparent', 'important'); }
        else { const v = e.dataset.essaiStyle; delete e.dataset.essaiStyle; if (v === '\u0000') e.removeAttribute('style'); else e.setAttribute('style', v); }
      }
      if (!oui) tus = [];
    },
  };
})();""".replace("FRATRIE", str(FRATRIE)).replace("BLOCS", str(BLOCS)).replace("PAR_GENRE", str(PAR_GENRE))

# L'épreuve : une casse au moins par règle, posée sans rien savoir de l'interface. Si l'essai ne la dit pas, il ne vaut rien.
# Le nom d'une casse commence par sa règle.
CASSES = {
    "R1": "addEventListener('load', () => { const v = document.createElement('div'); v.id = 'casse'; v.style.cssText = 'position:fixed;inset:0;z-index:2147483647'; document.body.append(v); });",
    "R2": "for (const t of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) addEventListener(t, (e) => { e.stopImmediatePropagation(); e.preventDefault(); }, true);",
    "R3": "addEventListener('click', () => top.FAUX_MAC.recevoir({ geste: 'faire', action: 'casse.inconnue', args: {}, num: 987654 }, window), true);",
    "R4": "addEventListener('click', () => { throw new Error('casse'); }, true);",
    "R4 texte": "addEventListener('load', () => { const b = document.createElement('p'); b.textContent = 'Tâche confiée à {qui}'; document.body.append(b); });",
    "R4 nom": "addEventListener('load', () => { const b = document.createElement('span'); b.textContent = '✓'; b.setAttribute('aria-label', 'Tâche confiée à {qui}'); document.body.append(b); });",
    "R4 fichier absent": "addEventListener('load', () => { const i = new Image(); i.src = '/casse/absent.png'; i.style.cssText = 'position:fixed;width:0;height:0'; document.body.append(i); });",
    "R4 dessin": "addEventListener('load', () => { const b = document.createElement('p'); b.textContent = 'casse'; b.style.cssText = 'position:fixed;left:40%;top:40%;z-index:2147483647;color:transparent'; document.body.append(b); });",
    "R5": "addEventListener('load', () => { const b = document.createElement('span'); b.textContent = 'casse'; b.style.cssText = 'position:fixed;left:FEUXXpx;top:FEUXYpx;z-index:2147483647'; document.body.append(b); });",
    # Une fenêtre que le Swift assemble : sa page la plus haute reste là, transparente, sur toute la fenêtre (assemblee.js).
    "R1 page": "window.CASSE_PAGE = true;",
}
# Les casses qui ne valent que pour une fenêtre assemblée de plusieurs pages.
PAR_ASSEMBLEE = {"R1 page"}

PAR_ACCOLADES = {"R4 texte", "R4 nom"}

# Un lien qui emmènerait l'interface ailleurs se note et n'aboutit pas. Une page emboîtée le note dans la liste de la page hôte.
SORTIES = """window.SORTIES = (() => { try { if (window !== top && top.SORTIES) return top.SORTIES; } catch (x) {} return []; })(); window.open = (u) => { SORTIES.push(String(u)); return null; };
addEventListener('click', (e) => { const a = e.target.closest && e.target.closest('a[href]'); if (!a || e.defaultPrevented || a.getAttribute('href')[0] === '#') return; e.preventDefault(); SORTIES.push(a.href); });"""


def image_neutre(cote=32):
    """Un carré gris, en PNG : ce que l'essai rend à la place d'une image que l'app fabrique."""
    ligne = b"\x00" + b"\x9a" * cote
    morceau = lambda genre, d: struct.pack(">I", len(d)) + genre + d + struct.pack(">I", zlib.crc32(genre + d))
    return (b"\x89PNG\r\n\x1a\n" + morceau(b"IHDR", struct.pack(">IIBBBBB", cote, cote, 8, 0, 0, 0, 0))
            + morceau(b"IDAT", zlib.compress(ligne * cote)) + morceau(b"IEND", b""))


# Le faux Mac d'une app, complété de ce qu'il n'a pas : ses comptes restent vides, et rien ne plante.
COMPLETER = b"""(() => {
  const f = window.FAUX_MAC;
  if (!f) { if (window.RELEVE) throw new Error("le faux Mac de l'app ne pose pas window.FAUX_MAC"); return; }
  for (const k of ["recus", "horsReleve", "sansRegle", "simules", "attente"]) if (!Array.isArray(f[k])) f[k] = [];
  for (const k of ["absents", "faites"]) f[k] ||= [];
  f.ouverts ||= () => []; f.fermer ||= () => {}; f.finir ||= () => {}; f.choisir ||= () => {}; f.rafraichir ||= () => {};
})();"""


def pieces(fiche, sort=False):
    """Ce qui se glisse en tête des pages de l'app : le relevé, les règles, le lien et le faux Mac. {nom: contenu}
    Reliée, une app qui a son faux Mac le garde ; celui de la méthode lui greffe la liaison, qu'il est seul à connaître."""
    def contenu(f):
        with open(f, "rb") as d:
            return d.read()
    lien = f"window.LIEN_NOM = {json.dumps(fiche.lien_nom)};\n".encode()
    # Une app faite avec Tauri : la méthode pose ce que Tauri pose dans la page, et la table de ses commandes ; une traduction de
    # l'app, s'il y en a une, passe après et la remplace.
    if fiche.tauri is not None:
        C = fiche.contrat
        table = {**{fiche.commande(a): {"action": a} for a in C["actions"]}, **{fiche.commande(o): {"objet": o} for o in C["objets"]}}
        lien += f"window.TAURI_COMMANDES = {json.dumps(table, ensure_ascii=False)};\n".encode() + contenu(os.path.join(ICI, "lien-tauri.js"))
    if fiche.lien_traduction:
        lien += contenu(fiche.lien_traduction)
    if fiche.preload:
        # Le preload de l'app, tel quel, et ce qu'il prend (preload.py), devant ce que lien-electron.js lui donne pour `electron`.
        lien += (f"window.LIEN_CANAUX = {json.dumps(fiche.canaux(), ensure_ascii=False)};\nwindow.LIEN_HORS = {json.dumps(sorted(fiche.hors_coeur))};\n".encode() + contenu(os.path.join(ICI, "lien-electron.js"))
                 + b"\n;" + preload.assembler(fiche.preload))
    vrai = b"\nwindow.VRAI = '/vrai';" if fiche.relie else b""
    if not fiche.faux_mac:
        lien += vrai
    methode = contenu(os.path.join(ICI, "faux-mac.js"))
    faux = b"\n;".join([contenu(f) for f in fiche.faux_mac] + [COMPLETER] + ([vrai + b" window.A_ELLE = true; window.PAGES = " + json.dumps(fiche.pages).encode() + b";", methode] if vrai else [])) if fiche.faux_mac else methode
    releve = json.dumps(fiche.releve_lu(), ensure_ascii=False).encode() if any(x.get("depuis") for x in fiche.a_part.values()) else contenu(fiche.releve)
    return {"releve.js": b"window.RELEVE = " + releve, "regles.js": fiche.regles_lues(),
            "lien.js": lien, "faux-mac.js": faux, "matieres.js": contenu(os.path.join(ICI, "matieres.js")), "police.js": police.piece(sort), **({"assemblee.js": contenu(os.path.join(ICI, "assemblee.js"))} if fiche.assemblee else {})}


def page_faite(fiche, essai="/essai/"):
    """La page hôte d'une fenêtre que le Swift assemble de plusieurs pages : vide, sinon le fond de la fenêtre ; assemblee.js y
    pose chaque page à sa place. Elle n'est pas de l'app, et ne s'écrit nulle part dans son interface."""
    A = fiche.assemblee
    corps = ("<!DOCTYPE html>\n<html>\n<head>\n<meta charset=\"utf-8\">\n"
             f"<title>{html.escape(A['titre'])}</title>\n"
             f"<style>html, body {{ margin: 0; height: 100%; overflow: hidden; background: {A['fond']}; }}"
             " body > iframe { position: absolute; border: 0; display: block; background: transparent; }</style>\n</head>\n<body>\n"
             f"<script>window.ASSEMBLEE = {json.dumps({k: A[k] for k in ('pages', 'selon')}, ensure_ascii=False)};"
             f" window.ASSEMBLEE.pleinEcran = {json.dumps(fiche.plein_ecran)};</script>\n"
             f'<script src="{essai}assemblee.js"></script>\n</body>\n</html>\n')
    return coiffee(corps.encode(), True, essai)


def entree_rangee(fiche):
    """Le chemin de la page d'entrée d'une app Tauri ou Electron, qui sert chaque page à sa place dans son interface (Electron la
    charge à son chemin, loadFile) : ce qu'elle charge à côté d'elle (pont.js) s'y trouve. Rien pour les autres, dont la page
    d'entrée se sert à la racine."""
    return fiche.entree if (fiche.tauri is not None or fiche.electron is not None) and "/" in fiche.entree and not fiche.assemblee else ""


def entree_lue(fiche):
    """La page d'entrée telle qu'elle est, ou telle que Düppel la fabrique."""
    if fiche.assemblee:
        return page_faite(fiche)
    with open(os.path.join(fiche.interface, fiche.entree), "rb") as d:
        return d.read()


def coiffee(corps, hote, essai="/essai/"):
    """Une page de l'app, le faux Mac en tête. Une page emboîtée n'a que le lien : elle parle au faux Mac de la page hôte."""
    noms = ("releve.js", "regles.js", "lien.js", "faux-mac.js", "matieres.js", "police.js") if hote else ("lien.js", "faux-mac.js", "matieres.js", "police.js")
    return corps.replace(b"<head>", b"<head>" + "".join(f'<script src="{essai}{n}"></script>' for n in noms).encode(), 1)


def traduite(fiche, corps, nom):
    """Un fichier de l'interface, ce que seul macOS connaît (matières, police du système) dit autrement."""
    return police.traduire(matieres.traduire(corps, nom, fiche.matieres), nom)


def serveur(fiche, port=0, en_plus=None, recus=None, vif=False):
    """L'interface telle qu'elle est, le relevé, le lien et le faux Mac glissés en tête de sa page ; le lien et le faux Mac seuls
    en tête des autres pages, qui sont emboîtées dans la première. `en_plus` : d'autres fichiers à servir, {chemin: contenu}, ou
    {chemin: fonction} s'il se refait à chaque lecture. `recus` : ce que la page peut envoyer, {chemin: fonction du JSON reçu} ; ce
    qu'elle rend est renvoyé à la page. `vif` : on est en train de retoucher l'interface, le navigateur ne garde rien."""
    donnees = {**{"/essai/" + n: c for n, c in pieces(fiche).items()}, **({"/" + fiche.entree: page_faite(fiche)} if fiche.assemblee else {}),
               **(en_plus or {})}
    neutre = image_neutre()
    a_part = {"/" + x["entree"].split("?")[0] for x in fiche.a_part.values()}

    class Sert(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def local(self):
            """Seule une page de ce poste lit ici : un site étranger qui se ferait passer pour 127.0.0.1 (DNS rebinding) porte son nom,
            et celui qui chargerait d'ici un script (le relevé, ses vraies données) est dit par le navigateur : « cross-site »."""
            if self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost") and self.headers.get("Sec-Fetch-Site") != "cross-site":
                return True
            self.close_connection = True
            self.send_error(403)

        def do_GET(self):
            if not self.local():
                return
            chemin = urlsplit(self.path).path
            # La page d'entrée d'une app Tauri se sert à sa place (voir entree_rangee).
            if chemin == "/" and entree_rangee(fiche):
                q = urlsplit(self.path).query
                self.send_response(302)
                self.send_header("Location", "/" + fiche.entree + ("?" + q if q else ""))
                self.send_header("Content-Length", "0")
                return self.end_headers()
            chemin = "/" + fiche.entree if chemin == "/" else chemin
            corps = donnees.get(chemin)
            vivant = callable(corps)
            corps = corps() if vivant else corps
            if corps is None:
                f = os.path.realpath(os.path.join(fiche.interface, chemin.lstrip("/")))
                if f.startswith(os.path.realpath(fiche.interface) + os.sep) and os.path.isfile(f):
                    with open(f, "rb") as d:
                        corps = traduite(fiche, d.read(), f)
                elif nom := symboles.nom_de(fiche.symboles, chemin):
                    corps, chemin = symboles.image(fiche.symboles, nom), "/symbole.png"
                    if corps is None:
                        # Sur un Mac, c'est que macOS ne le connaît pas : une faute de nom. Ailleurs, on ne peut que le dire.
                        if sys.platform == "darwin":
                            return self.send_error(404)
                        fiche.sans_symbole.add(nom)
                        corps = symboles.a_dessiner()
                elif any(chemin.startswith(c.rstrip("/") + "/") for c in fiche.servis):
                    # Ce que l'app fabrique et sert elle-même : une image neutre, la même quel que soit le fichier.
                    corps, chemin = neutre, "/neutre.png"
                else:
                    return self.send_error(404)
                if chemin.endswith((".html", ".htm")):
                    if b"<head>" not in corps:
                        return self.send_error(500, "la page n'a pas de <head>")
                    # La page d'une fenêtre à part, ouverte seule sur un lieu, a son faux Mac à elle, comme la page d'entrée.
                    seule = chemin in a_part and "lieu" in parse_qs(urlsplit(self.path).query)
                    corps = coiffee(corps, seule or chemin == "/" + fiche.entree)
            genre = mimetypes.guess_type(chemin)[0] or "text/plain"
            self.send_response(200)
            self.send_header("Content-Type", genre + ("; charset=utf-8" if "text" in genre or "javascript" in genre else ""))
            self.send_header("Content-Length", str(len(corps)))
            # Un navigateur qui ne dit pas d'où vient la demande refuse quand même de donner ce fichier à une page d'un autre site.
            self.send_header("Cross-Origin-Resource-Policy", "same-site")
            # Pour s'en servir, chaque fichier se relit : on est en train de le retoucher. Pour l'essai, le navigateur garde.
            self.send_header("Cache-Control", "no-store" if port or vif or vivant else "max-age=3600")
            self.end_headers()
            self.wfile.write(corps)

        def do_POST(self):
            fait, hote = (recus or {}).get(self.path), self.headers.get("Host", "")
            # Seule la page servie ici peut envoyer : un autre site ouvert dans le même navigateur est refusé.
            if not fait or hote.split(":")[0] not in ("127.0.0.1", "localhost") or self.headers.get("Origin") != "http://" + hote:
                self.close_connection = True
                return self.send_error(403)
            try:
                rendu = fait(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)))))
            except (ValueError, KeyError, TypeError):
                self.close_connection = True
                return self.send_error(400)
            if rendu is None:
                self.send_response(204)
                return self.end_headers()
            corps = json.dumps(rendu, ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def log_message(self, *a):
            pass

    class Serveur(ThreadingHTTPServer):
        request_queue_size, daemon_threads = 256, True

        def handle_error(self, demande, adresse):
            # Une fenêtre qui se ferme coupe ses connexions : ce n'est pas une panne de l'essai.
            if not isinstance(sys.exc_info()[1], ConnectionError):
                super().handle_error(demande, adresse)
    return Serveur(("127.0.0.1", port), Sert)


def contexte(m):
    """Les réglages du navigateur, pris dans les moyens d'un réglage (fiche.moyens)."""
    return {la: m[ici] for ici, la in (("langue", "locale"), ("theme", "color_scheme"), ("contraste", "contrast")) if ici in m}


class Fenetre:
    def __init__(self, nav, fiche, adresse, lieu, forme, feux, casse=None, js="", reglage=None):
        self.moyens = m = fiche.moyens({**fiche.depart(), **(reglage or {})})
        self.f, self.adresse, self.lieu, self.erreurs, self.sorties = fiche, adresse, lieu, [], []
        self.plein = forme.get("pleinEcran", False)
        # Sans la règle de sécurité de la page (CSP) : ce que l'essai y pose (la police, les matières) la heurterait.
        self.page = nav.new_page(viewport={"width": forme["taille"][0], "height": forme["taille"][1]}, reduced_motion="reduce", bypass_csp=True, **contexte(m))
        self.page.on("pageerror", lambda e: self.erreurs.append(str(e)))
        # Un fichier qui manque se dit par son chemin, pas par le message du navigateur, qui ne le nomme pas.
        self.page.on("console", lambda m: m.type == "error" and not m.text.startswith("Failed to load resource") and self.erreurs.append(m.text))
        self.page.on("response", lambda r: r.status >= 400 and self.erreurs.append(
            f"{urlsplit(r.url).path} : " + ("absent, ni dans l'interface ni dans les chemins que la fiche dit servis par l'app" if r.status == 404 else f"le serveur d'essai répond {r.status}")))
        self.page.on("dialog", lambda d: (self.erreurs.append("une boîte du navigateur s'ouvre : " + d.message), d.dismiss()))
        self.page.on("popup", lambda p: (self.sorties.append("une autre fenêtre"), p.close()))
        self.page.on("request", lambda r: r.url.startswith((adresse, "data:", "blob:")) or self.sorties.append(r.url))
        # La page hôte ne se quitte pas ; un cadre peut changer de page, sans sortir de l'interface.
        self.page.on("framenavigated", lambda c: (c.url.split("#")[0] == self.ici() if c.parent_frame is None else c.url.startswith((adresse + "/", "about:")))
                     or self.sorties.append(c.url))
        self.page.add_init_script(DANS_LA_PAGE + SORTIES)
        if m["stockage"]:
            self.page.add_init_script(f"try {{ for (const [k, v] of Object.entries({json.dumps(m['stockage'])})) localStorage.setItem(k, v); }} catch (e) {{}}")
        for x in m["scripts"]:
            self.page.add_init_script(path=x)
        if casse:
            self.page.add_init_script(CASSES[casse].replace("FEUXX", str(feux[0])).replace("FEUXY", str(feux[1])))
        if js:
            self.page.add_init_script(js)
        self.neuve()

    def ici(self):
        page = self.f.page_de(self.lieu) or entree_rangee(self.f)
        return f"{self.adresse}/{page}{'&' if '?' in page else '?'}lieu={quote(self.lieu)}" + "".join(f"&{quote(k)}={quote(str(v))}" for k, v in self.moyens["adresse"].items())

    def neuve(self):
        self.page.goto(self.ici())
        self.page.evaluate("(p) => ESSAI.ouverte(p)", PATIENCE * 1000)
        for ou, v in self.moyens["poser"].items():
            self.page.evaluate("([o, c, v]) => { FAUX_MAC.poser(o, c, v); return ESSAI.calme(); }", [*ou.split(".", 1), v])
        if self.plein and (p := self.f.plein_ecran):
            self.page.evaluate("([o, c]) => { FAUX_MAC.poser(o, c, true); return ESSAI.calme(); }", [p["objet"], p["champ"]])

    def recus(self):
        return self.page.evaluate("FAUX_MAC.recus")

    def offerts(self):
        return self.page.evaluate("ESSAI.offerts()")

    def non_dessines(self):
        """Les textes de la page dont rien ne se voit : (durables, passagers)."""
        def photos(textes):
            return [self.page.screenshot(clip={"x": t[1], "y": t[2], "width": t[3], "height": t[4]}, animations="disabled", caret="hide") for t in textes]

        def muets(textes):
            avec = photos(textes)
            self.page.evaluate("ESSAI.taire(true)")
            try:
                sans = photos(textes)
            finally:
                self.page.evaluate("ESSAI.taire(false)")
            return [t for t, a, s in zip(textes, avec, sans) if a == s]
        if not (m := muets(self.page.evaluate("ESSAI.textes()"))):
            return [], []
        time.sleep(REDESSIN)
        restent = {t[0] for t in muets(self.page.evaluate("ESSAI.textes()")) if t in m}
        return sorted(restent), sorted({t[0] for t in m} - restent)

    def cliquer(self, b, patience_libre=PATIENCE):
        """Un vrai clic de souris, et son effet attendu jusqu'à PATIENCE : {partis, change, deplie, ecran, libre}. None si la cible n'est
        plus là. L'écran d'avant se prend souris posée : ce que fait le survol n'est pas l'effet du clic. `patience_libre` :
        celle d'un clic dont on n'attend rien (un choix déjà fait)."""
        if not (ou := self.page.evaluate("(k) => ESSAI.viser(k)", b["k"])):
            return None
        self.page.mouse.move(ou["x"], ou["y"])
        libre = self.page.evaluate("ESSAI.avant()")
        try:
            self.page.mouse.click(ou["x"], ou["y"])
            r = self.page.evaluate("(p) => ESSAI.effet(p)", (patience_libre if libre else PATIENCE) * 1000)
            # WebKit ne recalcule le survol qu'un moment après que la page a changé sous la souris : une image prise avant
            # garderait survolé ce qu'un menu vient de couvrir, ou non, selon la charge du poste. La souris, reposée au même
            # point, le recalcule tout de suite.
            self.page.mouse.move(ou["x"], ou["y"])
            self.page.evaluate("ESSAI.calme()")
            self.sorties += self.page.evaluate("SORTIES.splice(0)")
        except Exception:
            # La page est partie sous nos yeux : `framenavigated` a noté où. Sinon, la panne est la nôtre.
            if not self.sorties:
                raise
            r = {"partis": [], "change": True, "deplie": True, "ecran": ""}
        return {**r, "libre": libre}


_NAVIGATEUR = {}


def navigateur_du_processus(moteur="webkit"):
    """Un navigateur par processus et par moteur (WebKit, ou Chromium pour Electron), pour tous ses travaux : l'ouvrir coûte plus
    que la plupart d'entre eux."""
    if moteur not in _NAVIGATEUR:
        from playwright.sync_api import sync_playwright
        if not _NAVIGATEUR:
            _NAVIGATEUR["playwright"] = sync_playwright().start()
        _NAVIGATEUR[moteur] = navigateur.ouvrir(_NAVIGATEUR["playwright"], moteur)
    return _NAVIGATEUR[moteur]


def clics_de_suite(forme, lieu):
    """Combien de clics de suite, dans cette forme : un nombre, ou un nombre par lieu (« * » pour les autres)."""
    n = forme.get("clics", 0)
    return n.get(lieu, n.get("*", 0)) if isinstance(n, dict) else n


class Passage:
    """Un travail dans un processus : une fenêtre ouverte sur un lieu, dans une forme, et ce qu'on y a vu. Il ne décide de rien."""
    def __init__(self, travail):
        chemin_fiche, lieu, nom_forme, adresse, casse = travail
        fiche = self.fiche = Fiche(chemin_fiche)
        self.feux = fiche.fenetre_de(lieu)["feux"]
        # Une faute : sa règle, où, son texte, et si elle se tait quand on l'a déjà dite ailleurs dans ce lieu.
        self.fautes, self.actions, self.sans_regle, self.en_retard, self.places = [], set(), set(), set(), set()
        self.f = Fenetre(navigateur_du_processus(fiche.moteur), fiche, adresse, lieu, taille_dite(fiche, nom_forme, lieu), self.feux, casse)

    def rendu(self, **quoi):
        self.f.page.close()
        return {**quoi, "fautes": self.fautes, "actions": self.actions, "sans_regle": self.sans_regle, "en_retard": self.en_retard, "places": self.places}

    def faute(self, r, ou, t):
        self.fautes.append((r, ou, t, False))

    def dire(self, ou, partis):
        f = self.f
        for m in partis:
            for x in ecarts_message(self.fiche.contrat, m):
                self.faute("R3", ou, x)
            if isinstance(m, dict) and m.get("geste") == "faire":
                self.actions.add(m["action"])
        for x in f.page.evaluate("FAUX_MAC.horsReleve.splice(0)"):
            self.faute("R3", ou, f"{x['objet']} {json.dumps(x['params'], ensure_ascii=False)} : hors du relevé, ajouter une lecture aux essais")
        self.sans_regle.update(f.page.evaluate("FAUX_MAC.sansRegle.splice(0)"))
        for s in f.sorties:
            self.faute("R3", ou, f"l'interface sort d'elle-même : {s}")
        for e in f.erreurs:
            # Un fichier absent l'est à chaque ouverture de la page : il se dit une fois par lieu, pas une fois par clic.
            self.fautes.append(("R4", ou, e[:160], e.startswith("/")))
        f.sorties.clear()
        f.erreurs.clear()

    def places_douteuses(self):
        """Dans une fenêtre que le Swift assemble : pourquoi la place des pages, à cet instant, n'est pas celle d'un relevé."""
        pl = self.f.page.evaluate("window.PLACES || null")
        return pl["pourquoi"] if pl and not pl["verifiees"] else ""

    def regarder(self, ou, offerts):
        """R1 et R5 sur ce qui se voit ; puis chaque calque ouvert se ferme, celui du dessus d'abord, et ce qu'il couvrait se
        juge à son tour. Un bouton couvert qui part avec le calque était à lui : sa propre modale le rend inaccessible."""
        f = self.f
        if pl := self.places_douteuses():
            self.places.add(f"{ou or 'au départ'} : {pl}")

        def faute(r, t):
            # Sous des places que le relevé ne donne pas, ce qui couvre ou se trouve sous les feux n'est pas prouvé : dit à part.
            if r in ("R1", "R5") and self.places_douteuses():
                self.places.add(f"{ou}{r} {t}, vu sous ces places")
                return
            # Un même défaut, encore là après un clic, ne se redit pas.
            self.fautes.append((r, ou, t, True))

        def inaccessible(b):
            faute("R1", f"« {b['nom']} » " + ("est hors de la fenêtre, et aucun défilement ne l'amène" if b["hors"] else
                                             f"est couvert par {b['par']}, qui ne se voit pas" if b["piege"] else f"est couvert par {b['par']}"))

        def encore_couvert(b):
            # La souris reste où le clic d'avant l'a laissée, et ce qu'ouvre son survol (un curseur de volume) peut couvrir une
            # voisine. Une personne qui va vers la cible le fait partir : on y mène la souris, et on regarde de nouveau.
            if b["hors"]:
                return True
            f.page.mouse.move(*b["ou"])
            f.page.evaluate("ESSAI.calme()")
            return not any(x["atteint"] for x in f.offerts() if (x["genre"], x["nom"]) == (b["genre"], b["nom"]))

        def feux_libres():
            if not f.plein:
                for t in f.page.evaluate("(r) => ESSAI.sous(r)", self.feux):
                    faute("R5", f"« {t} » est sous les feux de la fenêtre")
        for t, a in f.page.evaluate("(a) => ESSAI.pannes(a)", self.fiche.accolades_voulues):
            faute("R4", f"« {t} » s'affiche tel quel" if a == "texte" else f"« {t} » est lu tel quel ({a})")
        durables, passagers = f.non_dessines()
        for t in durables:
            faute("R4", f"« {t} » est dans la page, et ne se dessine pas")
        self.en_retard.update(f"{ou}« {t} »" for t in passagers)
        feux_libres()
        for c in f.page.evaluate("(l) => FAUX_MAC.ouverts(l)", self.fiche.calques):
            if not any(b["atteint"] for b in offerts):
                faute("R1", f"« {c} » est ouvert, et rien ne s'y atteint")
            f.page.evaluate("(c) => { FAUX_MAC.fermer(c); return ESSAI.calme(); }", c)
            dessous = f.offerts()
            restent = {(b["genre"], b["nom"]) for b in dessous}
            for b in offerts:
                if not b["atteint"] and (b["genre"], b["nom"]) not in restent:
                    inaccessible(b)
            offerts = dessous
            feux_libres()
        for b in offerts:
            if not b["atteint"] and encore_couvert(b):
                inaccessible(b)

    def refaire(self, chemin):
        """Les clics d'un chemin, depuis une interface neuve, chacun retrouvé par son genre et son rang."""
        f = self.f
        for genre, rang, _ in chemin:
            memes = [b for b in f.offerts() if b["genre"] == genre and b["atteint"]]
            if rang >= len(memes) or f.cliquer(memes[rang]) is None:
                self.faute("R2", ou_est(chemin), "ce chemin ne se refait pas : l'interface ne réagit pas deux fois de la même façon")
                return False
        if chemin:
            f.erreurs.clear()
            f.sorties.clear()
        return True


def taille_dite(fiche, nom_forme, lieu=None):
    """Une forme de la fiche, en points. Une fenêtre à part a sa plus petite taille, et la taille où elle s'ouvre, à la place de
    celle de la première forme ; agrandie ou en plein écran, c'est une fenêtre comme une autre."""
    forme = fiche.formes[nom_forme]
    if forme["taille"] == "min":
        return {**forme, "taille": fiche.fenetre_de(lieu)["tailleMin"]}
    return {**forme, "taille": fiche.fenetre_de(lieu)["taille"]} if lieu in fiche.a_part and nom_forme == next(iter(fiche.formes)) else forme


def ou_est(chemin):
    return "".join(n + " › " for _, _, n in chemin)


def voir(travail, chemin):
    """Dans un processus : juger l'état où mène un chemin, et dire ce qui s'y offre. Un état ouvert par un clic se juge comme les
    autres. Un voile qui couvre exprès ce qu'il cache doit le dire (inert) : le clavier et les lecteurs d'écran en ont besoin aussi."""
    p = Passage(travail)
    if not p.refaire(chemin):
        return p.rendu(offerts=[])
    offerts = p.f.offerts()
    if not chemin and (p.f.page.evaluate("ESSAI.vide()") or not offerts):
        p.faute("R4", "", "rien à l'écran, ou rien qui s'offre au clic")
    p.regarder(ou_est(chemin), offerts)
    if not chemin:
        p.dire("", p.f.recus())
    return p.rendu(offerts=offerts)


def jouer(travail, chemin, lot):
    """Dans un processus : quelques clics, chacun depuis l'état où mène un chemin. Rend, pour chacun, l'écran neuf qu'il ouvre."""
    p, ou, ecrans, clics = Passage(travail), ou_est(chemin), [], 0
    intacte = p.refaire(chemin)
    if not intacte:
        return p.rendu(ecrans=[None] * len(lot), clics=0)
    for b in lot:
        if not intacte:
            p.f.neuve()
            if not p.refaire(chemin):
                break
        if (r := p.f.cliquer(b)) is None:
            intacte = False
            ecrans.append(None)
            continue
        partis, change = r["partis"], r["change"]
        intacte, clics = not partis and not change and not r["deplie"], clics + 1
        if not partis and not change and not p.f.sorties and not b["liste"] and not b["clavier"] and not r["libre"]:
            p.faute("R2", ou, f"« {b['nom']} » : le clic ne fait rien")
        p.dire(f"{ou}« {b['nom']} » : ", partis)
        # Ce que le survol a déplié (un sous-menu) s'essaie aussi.
        ecrans.append(hashlib.sha256(r["ecran"].encode()).hexdigest() if change or r["deplie"] else None)
    return p.rendu(ecrans=ecrans + [None] * (len(lot) - len(ecrans)), clics=clics)


def essayer(fils, travail):
    """Un lieu dans une forme de fenêtre. Ici se décide quoi cliquer ; les processus de `fils` cliquent. Le choix des clics ne dépend
    pas de ce qu'ils donnent, seulement des états d'où ils partent : tous ceux d'une même profondeur se jouent donc en même temps."""
    chemin_fiche, lieu, nom_forme, _, casse = travail
    profondeur = 1 if casse else clics_de_suite(Fiche(chemin_fiche).formes[nom_forme], lieu)
    fautes, vus, clics, actions, sans_regle, ecrans, en_retard, places = [], {}, 0, set(), set(), set(), set(), set()

    def garder(r):
        for regle, ou, t, une_fois in r["fautes"]:
            if (regle, ou + t) not in fautes and not (une_fois and any(regle == x and d.endswith(t) for x, d in fautes)):
                fautes.append((regle, ou + t))
        actions.update(r["actions"])
        sans_regle.update(r["sans_regle"])
        en_retard.update(r["en_retard"])
        places.update(r["places"])
        return r

    # Un état à essayer : le chemin qui y mène, et ce qui s'offrait déjà avant son dernier clic.
    etats = [((), set())]
    for suite in range(max(profondeur, 1)):
        vues = [fils.submit(voir, travail, chemin) for chemin, _ in etats]
        lots = []
        for (chemin, connus), v in zip(etats, vues):
            ici, rangs, choisis = garder(v.result())["offerts"], {}, []
            for b in ici if profondeur else []:
                if not b["atteint"]:
                    continue
                g, rang = b["genre"], rangs.get(b["genre"], 0)
                rangs[g] = rang + 1
                if (g, b["nom"]) in connus or vus.get(g, 0) >= PAR_GENRE:
                    continue
                vus[g] = vus.get(g, 0) + 1
                choisis.append((b, rang))
            for k in range(0, len(choisis), PAR_LOT):
                lot = choisis[k:k + PAR_LOT]
                lots.append((chemin, ici, lot, fils.submit(jouer, travail, chemin, [b for b, _ in lot])))
        etats = []
        for chemin, ici, lot, joue in lots:
            r = garder(joue.result())
            clics += r["clics"]
            for (b, rang), ecran in zip(lot, r["ecrans"]):
                # Un écran déjà promis à l'examen ne s'examine pas deux fois.
                if ecran and suite + 1 < profondeur and ecran not in ecrans:
                    ecrans.add(ecran)
                    etats.append((chemin + ((b["genre"], rang, b["nom"]),), {(x["genre"], x["nom"]) for x in ici}))
    return lieu, nom_forme, clics, actions, sans_regle, fautes, en_retard, places


def main():
    f, voulus, opt = options(__doc__)
    releve = f.releve_lu()
    port = 8790 if "--servir" in opt else 0
    s = serveur(f, port)
    adresse = f"http://127.0.0.1:{s.server_address[1]}"
    if port:
        print("L'interface devant le faux Mac : " + "  ".join(f"{adresse}/?lieu={quote(l)}" for l in releve["lieux"]), flush=True)
        s.serve_forever()
    threading.Thread(target=s.serve_forever, daemon=True).start()
    navigateur.assurer(f.moteur)
    if inconnus := set(voulus) - set(releve["lieux"]):
        sys.exit(f"✗ pas au relevé : {', '.join(inconnus)}")
    lieux = voulus or list(releve["lieux"])
    n = next((int(o.split("=")[1]) for o in opt if o.startswith("--a-la-fois=")), 2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2)
    # Chaque fenêtre passe l'essentiel de son temps à attendre : deux par cœur sur un poste à nous, deux en tout sur un Mac qui sert.
    neuf = multiprocessing.get_context("spawn")
    chemin = next(a for a in sys.argv[1:] if not a.startswith("--"))
    premiere = next(iter(f.formes))
    if "--epreuve" in opt:
        # Une app qui montre des accolades exprès n'a pas à voir les casses qui en posent.
        casses = [c for c in CASSES if not (f.accolades_voulues and c in PAR_ACCOLADES) and (c != "R3" or f.f_contrat)
                  and (f.assemblee or c not in PAR_ASSEMBLEE)]
        with ProcessPoolExecutor(n, neuf) as fils, ThreadPoolExecutor(len(casses)) as lieux_menes:
            dits = list(lieux_menes.map(lambda r: essayer(fils, (chemin, lieux[0], premiere, adresse, r)), casses))
        # « R4 fichier absent » et « R4 dessin » doivent se voir eux-mêmes, pas une autre faute de R4.
        propre = {"R1 page": "qui ne se voit pas", "R4 fichier absent": "/casse/", "R4 dessin": "« casse » est dans la page, et ne se dessine pas"}
        vues = {r: any(x == r.split()[0] and propre.get(r, "") in t for x, t in d[5]) for r, d in zip(casses, dits)}
        for r, vue in vues.items():
            print(f"{'✓' if vue else '✗'} {r} : la casse posée exprès est {'vue' if vue else 'passée sans être vue'}")
        sys.exit(0 if all(vues.values()) else 1)
    # Les plus longs d'abord : à la fin, personne n'attend le dernier.
    travaux = sorted(((-clics_de_suite(f.formes[x], l), x, l) for x in f.formes for l in lieux), key=lambda t: t[0])
    clics, actions, sans_regle, mal, retards, debut, non_verifiees = 0, set(), set(), {}, {}, time.monotonic(), {}
    # Un fil par lieu, qui ne fait qu'attendre : ce sont les processus qui travaillent.
    with ProcessPoolExecutor(n, neuf) as fils, ThreadPoolExecutor(len(travaux)) as lieux_menes:
        for t in as_completed([lieux_menes.submit(essayer, fils, (chemin, l, x, adresse, None)) for _, x, l in travaux]):
            lieu, forme, k, a, sr, fautes, er, pl = t.result()
            for x in pl:
                non_verifiees.setdefault(x, []).append(f"{lieu} ({forme})")
            for x in er:
                retards.setdefault(x, []).append(f"{lieu} ({forme})")
            clics, actions, sans_regle = clics + k, actions | a, sans_regle | sr
            print(f"{'✗' if fautes else '✓'} {lieu}, {forme}" + (f" : {k} clics" if k else ""), flush=True)
            for x in fautes:
                mal.setdefault(x, []).append(f"{lieu} ({forme})")
    # Une même faute vue dans dix lieux est une faute, dite une fois.
    for (r, t), ou in sorted(mal.items()):
        print(f"✗ {r} {t}\n     dans {', '.join(ou[:4])}" + (f" et {len(ou) - 4} autres" if len(ou) > 4 else ""))
    for t, ou in sorted(retards.items()):
        print(f"  dessiné en retard : absent au calme, là {REDESSIN} s plus tard (passager, pas une faute) : {t}\n     dans {', '.join(ou[:4])}" + (f" et {len(ou) - 4} autres" if len(ou) > 4 else ""))
    for t, ou in sorted(non_verifiees.items()):
        print(f"  place des pages non vérifiée, prise au plus proche relevé (pas une faute, pas une preuve) : {t}\n     dans {', '.join(ou[:4])}" + (f" et {len(ou) - 4} autres" if len(ou) > 4 else ""))
    if f.sans_symbole:
        print(f"  symboles montrés par un cadre en pointillé, faute d'être dessinés : {', '.join(sorted(f.sans_symbole))}. Sur un Mac : symboles.py, puis commiter")
    A = f.contrat["actions"]
    if not f.f_contrat:
        print("  la fiche ne donne pas de contrat : les demandes au Mac ne sont pas jugées (R3)")
    if sans_regle:
        print(f"  acceptées sans effet, faute de règle dans le faux Mac : {', '.join(sorted(sans_regle))}")
    if jamais := sorted(set(A) - actions):
        print(f"  jamais demandées par l'interface dans cet essai : {', '.join(jamais)}")
    print(f"{clics} clics, {len(lieux)} lieux, {len(f.formes)} formes de fenêtre, {len(actions & set(A))} actions du contrat sur {len(A)}, "
          f"{len(mal)} faute(s), {time.monotonic() - debut:.0f} s")
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
