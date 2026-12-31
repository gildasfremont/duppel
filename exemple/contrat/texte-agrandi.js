// Un paramètre propre à l'exemple : le texte agrandi d'un quart, comme le ferait un réglage de l'application.
addEventListener("DOMContentLoaded", () => { document.documentElement.appendChild(document.createElement("style")).textContent = "body { font-size: 17.5px !important; }"; });
