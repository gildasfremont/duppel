// The system font and its monospaced version away from a Mac. On a Mac, the browser has the real ones: nothing changes. Elsewhere (a
// cloud machine, someone's browser on Windows), free stand-ins with the same widths, so that a text fits or overflows as in the
// app. font.py names them before `system-ui`, `-apple-system` and `ui-monospace` in the served files.
"use strict";
(() => {
  if (/^(Mac|iPhone|iPad)/.test(navigator.platform)) return;
  const faces = document.createElement("style");
  faces.textContent = `@font-face { font-family: "Duppel-System"; font-weight: 300 800; src: url(${window.FONT}) format("woff2"); }
@font-face { font-family: "Duppel-Mono"; font-weight: 300 800; src: url(${window.FONT_MONO}) format("woff2"); }`;
  document.head.append(faces);
  // The fields, buttons and menus the app doesn't style, at the size of the Mac's: the system font at 11 points, buttons with no
  // top or bottom padding, single-line fields with 2 points at top and bottom. Under :where(), with no
  // specificity, and at the top of the page: the slightest rule of the app on a control wins.
  const controls = document.createElement("style");
  controls.dataset.duppel = "controls";
  controls.textContent = `:where(input,textarea,select,button){font-family:Duppel-System,system-ui;font-size:11px}
:where(button,input[type=submit],input[type=reset],input[type=button]){padding-top:0;padding-bottom:0}
:where(input:not([type]),input[type=text],input[type=search],input[type=password],input[type=number],input[type=email],input[type=url],input[type=tel]){padding-top:2px;padding-bottom:2px}`;
  document.head.prepend(controls);
  for (const weight of [400, 600]) document.fonts.load(`${weight} 13px "Duppel-System"`);
  document.fonts.load(`400 13px "Duppel-Mono"`);
})();
