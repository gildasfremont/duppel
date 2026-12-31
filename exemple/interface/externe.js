// Ce que l'app fait au-dehors : se connecter à une messagerie, envoyer une liste, dicter une tâche. Le cœur ne sait pas encore le
// faire ; l'interface s'écrit et s'essaie devant les simulations. Elle ne sait pas qu'elles en sont.
{
  const RATES = { refuse: "Mot de passe refusé.", expire: "Ce compte a expiré.", reseau: "Pas de connexion. Réessaie dans un moment.", adresse: "Cette adresse n'existe pas.", micro: "L'app n'a pas accès au micro." };
  const ici = {};
  let faute = "", alerte = "", boite = null, boiteDe = "";
  const demander = (action, args, dire) => { faute = alerte = ""; pont.faire(action, args).catch((e) => { dire(RATES[e.code] || "L'app n'a pas pu le faire."); montrer(); }); };
  const dansLaBoite = (t) => { faute = t; }, fermer = () => demander("envoi.fermer", {}, dansLaBoite);
  const champ = (nom, attributs) => el("label", { class: "champ" }, nom, el("input", attributs));
  const formulaire = (titre, champs, bouge, envoyer) => el("form", { class: "boite", role: "dialog", "aria-modal": "true", novalidate: true, onsubmit: (e) => { e.preventDefault(); envoyer(new FormData(e.target)); } },
    el("h2", {}, titre), ...champs, el("p", { class: "faute", role: "alert" }), el("div", { class: "rang fin" }, bouton("Annuler", fermer), el("button", { type: "submit", class: "fort" }, bouge)));

  function dedans() {
    const { envoi, compte } = ici;
    if (envoi.etat === "saisie" && !compte) return formulaire("Se connecter pour envoyer",
      [champ("Courriel", { type: "email", name: "courriel", autocomplete: "username" }), champ("Mot de passe", { type: "password", name: "motDePasse", autocomplete: "current-password" })],
      "Se connecter", (d) => demander("compte.connecter", { courriel: d.get("courriel"), motDePasse: d.get("motDePasse") }, dansLaBoite));
    if (envoi.etat === "saisie") return formulaire("Envoyer la liste", [el("p", { class: "champ" }, `Depuis ${compte.courriel}`), champ("À", { type: "email", name: "destinataire" })],
      "Envoyer", (d) => demander("envoi.lancer", { vers: d.get("destinataire") }, dansLaBoite));
    const boite = (titre, ...reste) => el("div", { class: "boite", role: "dialog", "aria-modal": "true" }, el("h2", {}, titre), ...reste);
    if (envoi.etat === "en cours") return boite("Envoi en cours", el("p", {}, `Vers ${envoi.vers}`), el("progress", { max: 100, value: envoi.part, "aria-label": "Avancement" }), el("div", { class: "rang fin" }, bouton("Annuler l'envoi", fermer)));
    if (envoi.etat === "envoyé") return boite("Liste envoyée", el("p", {}, `${envoi.vers} l'a reçue.`), el("div", { class: "rang fin" }, bouton("Fermer", fermer, { class: "fort" })));
    return boite("L'envoi n'est pas parti", el("p", { class: "faute", role: "alert" }, RATES[envoi.erreur]),
      el("div", { class: "rang fin" }, bouton("Fermer", fermer), bouton("Réessayer", () => demander("envoi.lancer", { vers: envoi.vers }, dansLaBoite), { class: "fort" })));
  }
  function montrer() {
    if (!("envoi" in ici && "compte" in ici && "dictee" in ici)) return;
    // La boîte ne se redessine que si son objet change : ce qu'on y a tapé reste.
    const de = JSON.stringify([ici.envoi, ici.compte]);
    if (de !== boiteDe) { boiteDe = de; boite = ici.envoi ? el("div", { class: "voile" }, dedans()) : null; }
    if (boite && faute) boite.querySelector(".faute").textContent = faute;
    $("externe").replaceChildren(...[boite, alerte && !boite ? el("div", { id: "alerte", role: "alert" }, alerte, bouton("✕", () => { alerte = ""; montrer(); }, { "aria-label": "Fermer cette alerte" })) : null].filter(Boolean));
    $("dicter").textContent = ici.dictee ? `Arrêter ${ici.dictee.secondes} s` : "Dicter";
    $("dicter").setAttribute("aria-pressed", !!ici.dictee);
    couvrir();
  }
  // L'interface de base rend l'app à la souris chaque fois qu'elle se redessine : la boîte d'ici la couvre encore.
  const couvrir = () => { if (boite && !$("app").inert) $("app").inert = true; else if (!boite && $("app").inert && !$("calques").children.length) $("app").inert = false; };
  new MutationObserver(couvrir).observe($("app"), { attributes: true, attributeFilter: ["inert"] });
  $("envoyer").onclick = () => demander("envoi.ouvrir", {}, (t) => { alerte = t; });
  $("dicter").onclick = () => demander(ici.dictee ? "dictee.arreter" : "dictee.commencer", {}, (t) => { alerte = t; });
  for (const o of ["envoi", "compte", "dictee"]) pont.suivre(o, (v) => { ici[o] = v; montrer(); });
}
