---
name: issue
description: Crée une issue GitHub A.I.D.E selon les conventions de la feuille de route (titre et texte en français, étiquettes area, priority, effort, idea, milestone). À utiliser pour noter une fonctionnalité, un bug ou une tâche avant de la coder.
argument-hint: "[sujet]"
---

# Nouvelle issue

Sujet : `$ARGUMENTS`.

1. **Doublon ?** Cherche d'abord : `gh api "search/issues?q=repo:TheAveron/A.I.D.E+is:issue+<mots-clés>"`. S'il en existe une, propose de la compléter plutôt que d'en créer une autre.
2. **Titre** en français, court, du point de vue de l'utilisateur : « Suivre une ligne depuis sa page », pas « Ajouter FollowButton ».
3. **Texte** en français : le besoin ou le bug (étapes pour le reproduire, attendu, obtenu), puis ce qui est prévu ou les questions ouvertes. Pas de solution technique détaillée tant que ce n'est pas validé.
4. **Étiquettes** (`gh api repos/TheAveron/A.I.D.E/labels?per_page=100` pour la liste) :
   - une `area: …` (economy, network, factions, community, discord, maps, schematics, account, access, frontend, ops) ;
   - `priority: high|medium|low` et `effort: S|M|L` ;
   - `idea` tant que l'utilisateur n'a pas validé la fonctionnalité ;
   - `bug`, `feature` ou `question` selon la nature.
5. **Milestone** de la version visée si elle est décidée, sinon aucun.
6. Crée-la avec `gh api repos/TheAveron/A.I.D.E/issues --input -` (JSON : `title`, `body`, `labels`, `milestone`) et donne le lien.

Le projet GitHub n° 2 (statuts Backlog, Todo…) se met à jour tout seul par ses workflows : les sessions cloud ne peuvent pas y toucher.

Une idée écartée : étiquette `rejected` et issue fermée en « not planned », seulement sur décision de l'utilisateur.
