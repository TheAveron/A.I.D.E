---
name: nouveautes
description: Complète la page Nouveautés d'A.I.D.E (frontend/src/app/utils/changelog.ts) pour une version, en français, pour les joueurs, sans détail technique, à partir des PR ou des notes de release. À utiliser à chaque release, ou quand l'utilisateur demande de mettre à jour les nouveautés.
argument-hint: "[X.Y.Z]"
---

# Page Nouveautés

Version : `$ARGUMENTS` (si vide, celle de `frontend/package.json`).

1. **Ce qui a changé** : les PR fusionnées depuis la release précédente (`git log --format='%s' <tag>..origin/main`, numéro en fin de titre), ou les notes de release si elles existent (`/mnt/project-files/releases/` dans les sessions cloud, ou `gh release view`). Lis la description de chaque PR pour comprendre ce que voit un joueur.
2. **Ce qu'on garde** : ce qu'un joueur ou un membre de l'équipe remarque. Pas de dépendances, de tests, de refactorisation ni d'outillage (le harness Claude Code n'y figure pas).
3. **L'entrée**, en tête de `RELEASES` (la plus récente d'abord), au format des précédentes :
   - `version`, `date` (`YYYY-MM-DD`, jour de la release) ;
   - `summary` : une phrase qui donne envie, au présent ;
   - `groups` : par thème (`Site`, `Réseau ferré`, `Marché`, `Factions`, `Carte`, `Discord`, `Équipe`…), une phrase par élément, qui commence par ce que le joueur peut faire, en vouvoyant.
4. **Style** : français simple, sans anglicisme technique, sans nom de fichier, de route d'API ni de numéro de PR. Pas d'exagération.
5. Vérifie avec `scripts/dev/check.sh --quick --only frontend` ; une nouvelle entrée allume le badge « Nouveautés » du menu pour les joueurs qui n'ont pas vu la page.
