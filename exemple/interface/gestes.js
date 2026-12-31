// Les gestes qu'on attend d'une app de bureau : élargir un panneau, glisser une tâche, le clic droit, le double-clic, le clavier.
// Aucun n'est au contrat : chacun finit par une action qui y est déjà, ou ne change que l'interface.
{
  const app = $("app"), style = document.documentElement.style;
  const libre = () => !menu && !vu.modale && !vu.confirmation;

  /// Suivre la souris pressée jusqu'à ce qu'elle se lève. Échap abandonne : `fin(null)`.
  function suivre(bouge, fin) {
    const finir = (e) => {
      removeEventListener("pointermove", bouge); removeEventListener("pointerup", finir); removeEventListener("pointercancel", abandonner); removeEventListener("keydown", touche, true);
      fin(e);
    };
    const abandonner = () => finir(null);
    const touche = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); abandonner(); } };
    addEventListener("pointermove", bouge); addEventListener("pointerup", finir); addEventListener("pointercancel", abandonner); addEventListener("keydown", touche, true);
  }

  // --- Les panneaux : la colonne des listes et le détail s'élargissent par leur bord. Double-clic : la largeur d'origine.
  // Le centre garde toujours CENTRE pixels.
  const CENTRE = 320;
  const PANNEAUX = { "--cote": { nom: "Largeur des listes", id: "cote", sens: 1, origine: 200, min: 150, max: 340 }, "--detail": { nom: "Largeur du détail", id: "detail", sens: -1, origine: 270, min: 220, max: 480 } };
  const largeur = (v) => PANNEAUX[v].voulue ?? PANNEAUX[v].origine;
  function poser(v, voulue) {
    const p = PANNEAUX[v], autre = v === "--cote" ? ($("detail").hidden ? 0 : largeur("--detail")) : largeur("--cote");
    p.voulue = Math.round(Math.max(p.min, Math.min(voulue, p.max, innerWidth - CENTRE - autre)));
    style.setProperty(v, p.voulue + "px");
    p.bord.setAttribute("aria-valuenow", p.voulue);
  }
  for (const [v, p] of Object.entries(PANNEAUX)) {
    p.bord = el("div", { class: "bord", id: "bord-" + p.id, role: "separator", tabindex: "0", "aria-orientation": "vertical", "aria-label": p.nom, "aria-valuemin": p.min, "aria-valuemax": p.max, "aria-valuenow": p.origine });
    p.bord.onpointerdown = (e) => {
      if (e.button) return;
      e.preventDefault();
      p.bord.focus({ preventScroll: true });
      const x = e.clientX, l = largeur(v);
      app.classList.add("tire");
      suivre((f) => poser(v, l + p.sens * (f.clientX - x)), (f) => { app.classList.remove("tire"); p.bord.blur(); if (!f) poser(v, l); });
    };
    p.bord.ondblclick = () => poser(v, p.origine);
    p.bord.onkeydown = (e) => { const s = { ArrowLeft: -16, ArrowRight: 16 }[e.key]; if (s) { e.preventDefault(); e.stopPropagation(); poser(v, largeur(v) + p.sens * s); } };
    app.append(p.bord);
  }
  // Une fenêtre qui rétrécit reprend d'abord sur les panneaux.
  addEventListener("resize", () => { if (innerWidth > 800) for (const v in PANNEAUX) if (PANNEAUX[v].voulue) poser(v, PANNEAUX[v].voulue); });

  // --- Glisser une tâche : sur une liste, elle y va ; sur un jour du calendrier, elle en prend la date.
  const SEUIL = 5;
  let vientDeGlisser = false;
  const cibleSous = (e, t) => {
    const c = document.elementFromPoint(e.clientX, e.clientY)?.closest("[data-liste], [data-jour]");
    return c && (c.dataset.liste ? c.dataset.liste !== t.liste : c.dataset.jour !== t.echeance) ? c : null;
  };
  app.addEventListener("pointerdown", (e) => {
    vientDeGlisser = false;
    const prise = e.button === 0 && e.target.closest("[data-tache]"), t = prise && tache(prise.dataset.tache);
    if (!t) return;
    let image = null, sur = null;
    const viser = (c) => { if (c !== sur) { sur?.classList.remove("recoit"); c?.classList.add("recoit"); sur = c; } };
    suivre((f) => {
      if (!image) {
        if (Math.hypot(f.clientX - e.clientX, f.clientY - e.clientY) < SEUIL) return;
        image = el("div", { class: "glissee", "aria-hidden": "true" }, t.titre);
        document.body.append(image); app.classList.add("glisse");
        for (const x of app.querySelectorAll(`[data-tache="${t.id}"]`)) x.classList.add("partie");
      }
      image.style.transform = `translate(${f.clientX + 12}px, ${f.clientY + 8}px)`;
      viser(cibleSous(f, t));
    }, (f) => {
      if (!image) return;
      const la = f && cibleSous(f, t);
      viser(null); image.remove(); app.classList.remove("glisse");
      for (const x of app.querySelectorAll(".partie")) x.classList.remove("partie");
      // Lâcher n'est pas cliquer : le clic qui suit ne compte pas.
      vientDeGlisser = true;
      setTimeout(() => { vientDeGlisser = false; });
      if (la?.dataset.liste) faire("tache.deplacer", { id: t.id, liste: la.dataset.liste });
      else if (la) faire("tache.modifier", { id: t.id, titre: t.titre, liste: t.liste, note: t.note, echeance: la.dataset.jour });
    });
  });

  // --- Double-cliquer une tâche la modifie. Le premier clic montre le détail, et la liste bouge : le second compte pour la tâche
  // du premier, où qu'il tombe. Il se lit au relâchement : redessinée pendant l'appui, une tâche ne reçoit ni clic ni double-clic.
  let cliquee = null;
  addEventListener("click", (e) => {
    if (e.detail < 2) cliquee = e.target.closest(".ouvrir, .jour")?.closest("[data-tache]").dataset.tache;
    if (vientDeGlisser || (e.detail > 1 && cliquee)) { e.preventDefault(); e.stopPropagation(); }
  }, true);
  addEventListener("mouseup", (e) => { if (e.detail === 2 && !vientDeGlisser && cliquee && libre() && tache(cliquee)) faire("modale.ouvrir", { genre: "tache", id: cliquee }); });

  // --- Le clic droit sur une tâche ouvre son menu, là où est la souris.
  addEventListener("contextmenu", (e) => {
    const t = e.target.closest("[data-tache]");
    if (t) { e.preventDefault(); ouvrirMenuEn(t.dataset.tache, e.clientX, e.clientY); } else if (menu) { e.preventDefault(); fermerMenu(); }
  });

  // --- Le clavier. Dans un champ, il écrit ; Échap ferme toujours ce qui est au-dessus.
  function choisir(pas) {
    const l = [...$("centre").querySelectorAll(".tache")].map((x) => x.dataset.tache), k = l.indexOf(vu.ouverte?.id);
    const n = k < 0 ? (pas > 0 ? 0 : l.length - 1) : k + pas;
    if (!l[n]) return;
    faire("tache.ouvrir", { id: l[n] });
    $("centre").querySelector(`[data-tache="${l[n]}"]`).scrollIntoView({ block: "nearest" });
  }
  addEventListener("keydown", (e) => {
    const champ = e.target.closest("input, textarea, select"), ouverte = vu.ouverte?.id, k = e.key;
    const cmd = e.metaKey && !e.ctrlKey && !e.altKey, seule = !e.metaKey && !e.ctrlKey && !e.altKey;
    const action =
      k === "Escape" ? (menu ? fermerMenu : vu.confirmation ? () => faire("confirmation.fermer") : vu.modale ? () => faire("modale.fermer")
        : champ ? () => { champ.blur(); if (vu.recherche.texte) faire("recherche.ecrire", { texte: "" }); } : ouverte ? () => faire("tache.fermer") : null)
      : !libre() ? null
      : cmd && k === "f" ? () => { $("chercher").focus(); $("chercher").select(); }
      : cmd && k === "n" ? () => faire("modale.ouvrir", { genre: "tache" })
      : champ ? null
      : cmd && k === "z" && vu.supprimee ? () => faire("suppression.annuler")
      : cmd && k === "[" && vu.historique.retour ? () => faire("historique.reculer")
      : cmd && k === "]" && vu.historique.avance ? () => faire("historique.avancer")
      : !seule ? null
      : k === "ArrowDown" ? () => choisir(1)
      : k === "ArrowUp" ? () => choisir(-1)
      : !ouverte ? null
      : k === "Backspace" || k === "Delete" ? () => faire("confirmation.ouvrir", { id: ouverte })
      // Sur un bouton, Entrée et Espace pressent ce bouton.
      : e.target.closest("button") ? null
      : k === "Enter" ? () => faire("modale.ouvrir", { genre: "tache", id: ouverte })
      : k === " " ? () => faire("tache.cocher", { id: ouverte }) : null;
    if (action) { e.preventDefault(); action(); }
  });
}
