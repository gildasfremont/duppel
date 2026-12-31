---
name: web-ou-recompilation
description: Avant de modifier une application Mac dont l'interface est une page web, savoir et dire si la remarque se règle tout de suite dans le web ou demande une recompilation. À suivre dès qu'une personne commente l'app (« ça va pas », « déplace ça », « ajoute… », « pourquoi c'est lent »), avant de toucher au moindre fichier, et avant de lancer une compilation.
---

<!-- Source : le dépôt de Düppel, methode/skill/SKILL.md. Posé dans le projet par `installer`, pour que la session le trouve seule. Descend : une retouche se propose au dépôt de Düppel. -->

# Web ou recompilation

La personne regarde son app et commente. Une retouche du web se voit aussitôt ; une recompilation la fait attendre et peut lui prendre son app. Elle ne s'y prépare pas de la même façon : elle doit savoir laquelle vient **avant** la modification.

## À chaque remarque

1. **Traduire la remarque en besoins** : quelle donnée l'écran doit montrer, quelle action il doit demander, quels fichiers changeront. Lire l'interface et le contrat s'il le faut ; ne rien écrire encore.
2. **Classer** : l'outil `prevoir` de Düppel, toutes les remarques du message en un seul appel. Une donnée ou une action absente du contrat se nomme quand même, sous le nom qu'elle aurait (`taches.epinglee`) : c'est elle qui fait la différence. Sans l'outil : `python3 outils/duppel/methode/prevoir.py <app.json> "<remarque> => <besoins, fichiers>"`.
3. **L'annoncer aussitôt** : un message à la personne, une ligne par remarque, écrit juste après `prevoir` et avant tout autre outil. L'outil le rend tout prêt. Le compte rendu final ne le remplace pas : elle aurait attendu sans savoir. Puis agir :

| Verdict | Suite |
|---|---|
| Immédiat | Le faire, sans attendre de réponse. L'inscrire avec `attente`, `sansMac`, tant que l'app ne l'a pas |
| Recompilation | Ne pas compiler. L'inscrire avec l'outil `attente` : elle rejoint les autres dans la barre de la page d'essai |
| Les deux | Faire d'abord la part web et la montrer devant le faux Mac, en disant qu'elle est simulée. Le reste s'inscrit avec `attente` |
| Inconnu | Lire le code du cœur, puis annoncer. Ne pas parier sur « immédiat » |

L'annonce ne donne une durée que si elle a été mesurée. L'outil la rend quand la fiche la porte.

## Pièges

- **Un nom déjà au contrat ne suffit pas.** Une valeur nouvelle (une quatrième priorité), un calcul, un tri fait par le cœur, une règle de refus : c'est le cœur, donc une recompilation.
- **Un besoin du cœur ne se cache pas dans le web.** Une donnée gardée par la page seule (`localStorage`, une variable) disparaît ou contredit l'app. Elle ne convient que pour un état propre à l'écran : un filtre, un panneau replié. Sinon, dire que c'est une recompilation.
- **Découverte en cours de route.** Si le travail annoncé « immédiat » demande le cœur, s'arrêter, le dire, et laisser la personne choisir : la part web seule, ou la recompilation.
- **Voir dans la page d'essai n'est pas voir dans l'app.** L'outil dit comment l'app ouverte prend le changement ; s'il répond « inconnu », le dire tel quel.

## Montrer la part web d'abord

Le faux Mac sait simuler avant que le cœur ne sache faire : ajouter le champ au contrat, facultatif (`"oui-non?"`), ou l'action, puis son effet dans le fichier de règles. L'interface doit supporter que le champ manque. Ne pas toucher au relevé ni ajouter d'essai : ils attendent le vrai cœur. Montrer par `piloter` ou `fenetre`, et dire quelle part est simulée. Cette interface ne va pas dans l'app avant la recompilation. Si l'action sort de l'app (un envoi, une connexion, le micro), la déclarer dans les simulations plutôt que dans le contrat, avec ses échecs : guide("Simuler l'extérieur").

## La liste d'attente

La personne lit les modifications en attente dans la barre de la page d'essai (« Mise à jour · 3 ») et y donne son go. La conversation n'en refait pas la liste.

- **Inscrire** chaque modification qui n'est pas encore dans l'app, dès qu'elle est annoncée (`attente`, geste `ajouter`), en une phrase dans ses mots à elle : l'effet qu'elle verra, court, sans terme technique (« Épingler une tâche », pas « ajoute le champ epinglee »). `aEcrire` tant que le code n'existe pas, puis `ecrit`. `sansMac` pour une retouche du web qui n'a rien à recompiler ; si l'app embarque son interface (`dansLApp` : `recompilation`), il lui faut le Mac comme aux autres. Une icône marque celles qui passent par le Mac.
- **Attendre le go.** Page servie par `fenetre.py` sur ce poste : lancer `python3 outils/duppel/methode/attente.py <app.json> --attendre` en arrière-plan ; il finit quand elle appuie sur « Mettre à jour ». Page ouverte par un lien : la refaire avec `fenetre` et la republier quand la liste change ; le bouton y donne un message à coller dans la conversation, à enregistrer avec le geste `go`.
- **Ne jamais se donner le go.** Il vaut pour les modifications qu'elle a vues ; celles inscrites après attendent le leur. Si leur code est déjà écrit, il partirait avec : le dire avant de compiler.
- **Dans l'app** : geste `fait`, une fois la compilation réussie ; sans rien à recompiler, une fois l'app rechargée ou relancée.

## Avant de compiler

- Avoir l'accord de la personne, donné pour cette recompilation-là. Une recompilation qu'elle vient de demander elle-même vaut accord.
- Regrouper : une seule recompilation pour toutes les remarques qui en attendent une. Le code du cœur peut s'écrire d'avance.
- `prevoir` avec `depuis` (le commit d'avant le travail) relit les fichiers vraiment modifiés, et dit si une recompilation s'est glissée sans avoir été annoncée.
