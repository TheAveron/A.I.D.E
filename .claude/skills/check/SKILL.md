---
name: check
description: Vérifie les changements en cours d'A.I.D.E comme la CI, limité à ce qui est touché (formatage, tests liés, tsc, eslint, build), et résume les échecs avec leur cause. À utiliser avant un commit, avant d'ouvrir une PR, ou quand l'utilisateur demande si tout passe.
argument-hint: "[--quick|--full|--fix] [--only backend|frontend]"
allowed-tools: Bash(scripts/dev/check.sh *) Bash(git status *) Bash(git diff *)
---

# Vérifier

1. Lance `scripts/dev/check.sh $ARGUMENTS` depuis la racine du dépôt (sans argument : la vérification ciblée complète, build compris).
2. Si tout passe, dis-le en une ligne, avec la liste des vérifications faites (le script la donne à la fin).
3. Si quelque chose échoue, pour chaque échec :
   - **formatage** : propose `scripts/dev/check.sh --fix`, ou lance-le si l'utilisateur t'a demandé de corriger ;
   - **test** : le nom du test, l'assertion qui échoue, et ta lecture de la cause (code ou test ?), avec le fichier et la ligne ;
   - **tsc / eslint** : le fichier, la ligne et la règle ;
   - **build** : la première erreur, pas tout le journal.
4. Tests « sautés » : PostgreSQL ne répond pas. Rappelle `docker compose up -d db` (port 5433) ; ne prétends pas que les tests passent.
5. « No related test file found » : aucun test ne couvre les fichiers touchés. Signale-le, et propose un test si le changement modifie un comportement.

Ne relance pas la suite complète (`--full`) sans qu'on te le demande : la CI le fait.
