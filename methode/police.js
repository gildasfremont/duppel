// La police du système et sa version à chasse fixe hors d'un Mac. Sur un Mac, le navigateur a les vraies : rien ne change. Ailleurs (un
// poste du cloud, le navigateur de quelqu'un sous Windows), des remplaçantes libres aux mêmes largeurs, pour qu'un texte tienne ou déborde
// comme dans l'app. police.py les nomme devant `system-ui`, `-apple-system` et `ui-monospace` dans les fichiers servis.
"use strict";
(() => {
  if (/^(Mac|iPhone|iPad)/.test(navigator.platform)) return;
  const f = document.createElement("style");
  f.textContent = `@font-face { font-family: "Essai-Systeme"; font-weight: 300 800; src: url(${window.POLICE}) format("woff2"); }
@font-face { font-family: "Essai-Chasse-Fixe"; font-weight: 300 800; src: url(${window.POLICE_FIXE}) format("woff2"); }`;
  document.head.append(f);
  for (const g of [400, 600]) document.fonts.load(`${g} 13px "Essai-Systeme"`);
  document.fonts.load(`400 13px "Essai-Chasse-Fixe"`);
})();
