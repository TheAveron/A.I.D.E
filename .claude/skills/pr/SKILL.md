---
name: pr
description: Ouvre ou met à jour la pull request du travail en cours sur A.I.D.E selon les règles du projet (branche à jour, vérifications, titre et description en français, Closes #N, milestone, brouillon, attribution « Averon »). À utiliser quand un changement est prêt à être relu.
argument-hint: "[numéro d'issue]"
---

# Ouvrir la PR

Issue liée : `$ARGUMENTS` (si vide, cherche-la : `gh api "search/issues?q=repo:TheAveron/A.I.D.E+is:issue+is:open+<mots-clés>"`. S'il n'y en a pas pour une fonctionnalité ou un bug, propose de la créer avec `/issue` avant la PR).

## 1. Avant

- Jamais depuis `main` (protégée) : une branche par sujet, partie de `origin/main` à jour. Si `main` a avancé, fusionne-la dans la branche (`git fetch origin main && git merge origin/main`) ; pas de rebase d'une branche déjà poussée, jamais de push forcé.
- `scripts/dev/check.sh` doit passer. Sinon, corrige d'abord (voir `/check`).
- Commits en **anglais**, à l'impératif, avec la référence de l'issue : `Add line notices (#225)`.
- Changement visible de l'interface : lance d'abord le sous-agent `ui-checker`.
- Nouvelle donnée personnelle collectée : pages `/confidentialite` et `/mentions-legales` à jour dans la même PR.

## 2. La PR

- **Titre** en français, court, qui dit ce que la PR apporte (pas le nom du fichier).
- **Description** en français, avec, dans l'ordre :
  - `Closes #N` (une ligne par issue fermée) ;
  - une phrase de contexte : ce qui change pour les joueurs ou l'équipe ;
  - `## Ce qui change` : liste par thème, du plus visible au plus technique ;
  - `## Vérifications` : ce qui a été lancé et son résultat (tests, captures), sans inventer ;
  - si une migration est ajoutée, une phrase sur ce qu'elle fait aux données.
- Quand une attribution au nom de l'utilisateur est nécessaire, c'est « Averon », jamais le pseudo GitHub.
- Créée en **brouillon** ; **milestone** de la version visée (`gh api repos/TheAveron/A.I.D.E/milestones` pour le numéro), assignée à `TheAveron`.

## 3. Après

- Suis la CI (workflow Tests et CodeQL) jusqu'au vert ; corrige ce qui échoue par un nouveau commit.
- **Ne fusionne jamais** la PR et ne supprime pas la branche : c'est à l'utilisateur de le faire, sur demande explicite (le garde-fou `guard_bash.py` le refuse de toute façon).
- Donne le lien de la PR à l'utilisateur en une ligne.
