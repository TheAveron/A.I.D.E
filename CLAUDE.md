# A.I.D.E — notes pour Claude

Site d'économie du serveur Minecraft Cube Crusader (saison : Age of Steam), plus un bot Discord.
Ce fichier est une carte rapide : lire le code seulement là où la tâche l'exige. Installation et déploiement : `README.md`.

## Règles du projet

- **Langues** : interface, documentation, descriptions de PR en **français** ; code, commentaires, `detail` des erreurs de l'API, commits en **anglais** (le frontend affiche `detail` tel quel, `utils/apierror.ts`).
- Petites étapes ; discuter avant de coder une nouvelle fonctionnalité ; ne pas changer de paradigme sans demander (**l'argent reste en `float`**).
- **Ne jamais supprimer un fichier jugé inutilisé** sans accord.
- **Ne jamais toucher `backend/documents/maps/`** (tuiles de carte, hors git : édition refusée par `.claude/settings.json`, commandes shell par `.claude/hooks/guard_bash.py`).
- Python : **black puis isort, réglages par défaut** (le hook `.claude/hooks/format_python.sh` le fait après chaque édition, lancé depuis `backend/`, avec le venv ou à défaut le PATH ; `format_frontend.sh` applique `eslint --fix` aux fichiers du frontend). Jamais `isort --profile black`.
- Git : partir de `main` à jour (protégée, pas de push direct) ; une branche par sujet ; PR fusionnées en *squash* (donc `git branch -D` seulement après vérification de la fusion).
- Garde-fou `.claude/hooks/guard_bash.py` (testé par `tests/test_claude_hooks.py`) : refuse push sur `main`, push forcé, fusion de PR, `git clean -x`, `isort --profile` ; suppression de branche = confirmation de l'utilisateur.
- **Skills du projet** (`.claude/skills/`) : `/check` (vérifier), `/pr` (ouvrir la PR), `/issue`, `/migration`, `/feature-backend`, `/discord-command`, `/nouveautes`, `/release-notes`.

## Feuille de route

- Projet GitHub [A.I.D.E developpement plan](https://github.com/users/TheAveron/projects/2) : issues et PR (sans Dependabot), statuts `Backlog`, `Todo`, `In Progress`, `In review`, `Done`, `Released`, `Rejected`, déplacés par les workflows du projet.
- Une issue par fonctionnalité ou bug (titre et texte en français), avec les étiquettes `area: …`, `priority: high|medium|low`, `effort: S|M|L` ; `idea` tant que ce n'est pas validé, `rejected` (issue fermée « not planned ») si c'est écarté. Issues ouvertes par des joueurs : `triage` + `bug`, `feature` ou `question` (modèles dans `.github/ISSUE_TEMPLATE/`).
- Chaque PR : `Closes #N` dans la description quand une issue existe, et le milestone de la version visée (`2.0.0`, `2.1.0`…).
- Les sessions cloud ne peuvent ni lire ni modifier le projet lui-même (GraphQL refusé) : issues, étiquettes et milestones seulement.

## Carte du dépôt

```
backend/
  main.py                 app FastAPI : routeurs (include_router), middleware SPA + CSP, sert frontend/build/client
  app/api/<sujet>.py      routes (un routeur par sujet ; bot_internal.py = API réservée au bot)
  app/crud/<sujet>.py     logique métier et accès base ; audit.py = journal des actions d'équipe
  app/database/models/    modèles SQLAlchemy 2 (un fichier par table) ; database.py = moteur, lit app/config/database.ini
  app/schemas/            schémas Pydantic
  app/core/               settings (SECRET_KEY, .env), security (JWT), csp, ratelimit, nbt, discord_oauth, share_preview…
  app/discord_commands.py ce que font les commandes slash et boutons du bot (COMMANDS), appelé via /internal/bot/commands/<nom>
  app/previews/           aperçus Discord / Open Graph des pages et de la carte
  alembic/versions/       migrations 00NN_nom.py (la plus haute = la dernière : `ls alembic/versions | tail -2`)
  bot/                    bot discord.py (python -m bot) : AUCUN accès base, tout passe par l'API (bot/api.py)
  documents/              documents Markdown servis par le site (normes ferroviaires : AgeOfSteam/normes_ferroviaires.md)
  scripts/                backup, create_admin, deploy_helper
  tests/                  pytest, un fichier par sujet (test_<sujet>.py, test_bot_*.py)
frontend/src/
  routes.ts               toutes les adresses des pages (React Router 8, SPA)
  app/pages/<section>/    pages ; app/components/<section>/ composants ; app/hooks/<section>/ appels API
  app/types/              types TS des réponses API ; app/utils/ fonctions (navigation.ts, useapiget.ts…)
  assets/css/             base/, layout/, components/, pages/, themes/
scripts/                  deploy/start/backup .bat et .sh (prod Windows), Caddyfile
docker/, compose.yaml     dev et tests ; compose.prod.yaml = prod Docker (Linux, futur)
.github/workflows/        tests.yml (CI), codeql.yml, release-build.yml
```

Ajouter une fonctionnalité backend = modèle + migration + schéma + crud + routeur (+ `include_router` dans `main.py`) + tests. Frontend = type + hook + page + ligne dans `routes.ts` et `utils/navigation.ts`.

## Vérifier (seulement ce qui est touché ; la CI lance tout)

**`scripts/dev/check.sh`** fait tout : il compare à `origin/main` et lance black puis isort (sans rien modifier), les tests liés aux fichiers touchés, tsc, eslint et build si le frontend change. `--quick` sans build, `--fix` pour formater, `--full` pour tout (c'est ce que lance la CI), `--only backend|frontend`. Sans PostgreSQL, les tests sont signalés comme sautés. Le hook de fin de tâche (`.claude/hooks/check_on_stop.sh`) lance `--quick` avant que Claude ne rende la main, et le relance seulement si les fichiers ont changé depuis le dernier passage réussi ; en cas d'échec, Claude corrige (une seule relance). Les commandes à la main restent possibles :

Sessions cloud : le hook `.claude/hooks/cloud_setup.sh` (SessionStart, seulement si `CLAUDE_CODE_REMOTE=true`) prépare tout au démarrage : PostgreSQL de test sur le port 5433 dans `/tmp`, `AIDE_DATABASE_INI` et `SECRET_KEY`, puis venv et `node_modules` en arrière-plan (journal `/tmp/aide-setup.log`).

Clone neuf : `cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`, un `app/config/database.ini` factice avec une section `[postgresql]` (ou `AIDE_DATABASE_INI=chemin`), et `SECRET_KEY` (≥ 32 caractères) dans l'environnement.

```bash
docker compose up -d db          # PostgreSQL de compose.yaml, port 5433 ; base aide_test vidée après chaque test
cd backend
.venv/bin/python -m pytest -q -p no:warnings tests/test_trains.py      # un fichier
.venv/bin/python -m pytest -q -p no:warnings -k "notice or watch"       # par nom
../scripts/dev/check.sh --fix --only backend                         # black puis isort (pas `black --check` seul : faux échecs)
cd ../frontend && npx tsc --noEmit -p . && npx eslint . && npm run build
```

Autre base : `AIDE_TEST_DATABASE_URL` (nom finissant par `_test`). Dans Docker : `docker compose run --rm backend python -m pytest -q`. Suite complète : `-n auto` (pytest-xdist, une base `aide_gwN_test` par processus), moins d'une minute ; la laisser à la CI (workflow Tests) et attendre qu'elle soit verte.

Test connecté sur la base locale (celle de l'utilisateur) : compte temporaire créé en base (mot de passe aléatoire, jeton via `create_access_token`), **supprimé** à la fin avec ses données.

## Backend : pièges

- **Tests** : fixtures communes dans `tests/conftest.py`, sans import : `env` (`env.client`, `env.h("alice")` pour les en-têtes, `PW_HASH` via `from conftest import PW_HASH`) et `tenv` (env + trains, lignes, gares). Ajouter les routeurs nécessaires dans une fixture dérivée (exemples : `nenv` de `test_line_notices.py`, `senv` de `test_schematics.py`).
- **CodeQL** refuse les effets de bord dans un `assert` : `r = client.put(...)` puis `assert r.status_code == 200` (un hook le bloque).
- gzip dans les tests : `gzip.compress(data, mtime=0)`.
- Migrations : skill `/migration` ; `down_revision` = la précédente, numéro au-dessus de `origin/main` à jour (plusieurs PR en parallèle) : le hook `check_migration.py` le vérifie avec la tête unique après chaque écriture.
- **Rôles globaux** = catégories de l'équipe (`admin` = root, a toutes les capacités ; `money_admin` Économie, `train_admin` Réseau, `community_admin` Communauté, `discord_admin` Discord) → **capacités** (`core/permissions.py`, matrice figée par `tests/test_permissions.py`) : le code vérifie une capacité (`can`, `require`), jamais un rôle ; le frontend lit `capabilities` de `/users/me` (`utils/permissions.ts`). Nouvelle action d'équipe → capacité dans une catégorie (`CATEGORIES`), action du journal dans `AUDIT_SCOPES`. Action d'un membre de l'équipe sur ce qui appartient à un autre joueur → journal (`crud/audit.py`).
- Noms de documents passés par `normalize()` (minuscules, sans accents, chiffres ni ponctuation, `_` gardé).
- Fichiers envoyés par les joueurs : stockage sous un nom aléatoire, vérification par le contenu (`core/nbt.py`, `crud/schematic.py`).
- Commande Discord : la logique va dans `app/discord_commands.py` en réutilisant les fonctions de l'API (mêmes contrôles, notifications, journal) ; le bot ne fait qu'afficher.
- Nouvelle donnée personnelle collectée → mettre à jour les pages `/confidentialite` et `/mentions-legales` (`pages/legal/`).

## Frontend : pièges CSS

Règles globales sur des **balises** :
- `header` (fixe, `layout/header.css`) et `nav` (`flex: 1; space-between`) : ne pas les réutiliser sans neutraliser (`PageHeader` est une `<div>`, `.section-tabs` annule `nav`).
- `section` prend toute la hauteur d'écran (`components/sections.css`) ; `div` est en `flex-direction: column` (`base/layout.css`).
- `.snippet-container ul/li` transforme les listes en lignes bordées : surcharger par un sélecteur plus précis.
- `layout/grid.css` est chargé après les composants et gagne à spécificité égale.
- Les sélecteurs descendants d'un composant atteignent ce qu'on y place (ex. `<dialog>` dans `.page-header`) : cibler précisément.

## Frontend : conventions

- **Thèmes** : `data-theme` sur `<html>`, couleurs en variables CSS. En clair, `--primary`/`--secondary` sont pâles : texte coloré en `--success-fg` ou `color-mix`. Un `<img>` (SVG compris) ne voit pas les variables : lui donner un fond clair.
- Lint `react-refresh/only-export-components` : un fichier de page/composant n'exporte que des composants ; utilitaires dans `utils/`.
- Site et API sur la même origine, sans `/api` : une page a une adresse distincte des routes d'API (pages `/schematiques`, API `/schematics`).
- Navigation : `utils/navigation.ts` (`NAV_SECTIONS`) alimente menu, onglets et accueil.
- Composants communs : `components/common/page_header.tsx`, `form_dialog.tsx` (création dans un `<dialog>` derrière un bouton, jamais un formulaire ouvert en permanence), `markdown_table.tsx`.
- Requêtes authentifiées : `useApiGet` ; fichier ou image réservé aux connectés → axios en `blob` (`hooks/schematics/schematics.ts`).
- **CSP** (`backend/app/core/csp.py`) : site, Google Fonts, `data:`, `blob:` seulement ; pas de script ni `<style>` en ligne ajouté à la main. `CSP_MODE=report-only` pour diagnostiquer.
- Animations : seulement sous `prefers-reduced-motion: no-preference`, sur `opacity`/`transform`, rien en continu.
- **UX** : penser l'organisation de la page et le parcours ; ne pas entasser les éléments.
- Un changement du frontend ou de `public/` n'est visible côté backend qu'après `npm run build`.
- **Vérifier l'interface** : après un changement visible, lancer le sous-agent `ui-checker` (`.claude/agents/ui-checker.md`). Il prend des captures téléphone et bureau, thèmes sombre et clair, avec `scripts/dev/screenshots.mjs` (Playwright, installé une fois avec `npm install --no-save playwright` dans `frontend/`), et rend un rapport sans rien modifier.

## Domaine

- Les **schematics sont indépendants du réseau ferré** (seul lien : badge « conforme aux normes ferroviaires » donné par un admin trains). Ne pas les ranger avec trains, lignes et gares.
- « Projets » = marqueurs de carte de type `city`.
- Le nombre de joueurs inscrits exclut les comptes `admin`.
- Factions : approbation par un admin avant toute action économique.
- Page **Nouveautés** (`/nouveautes`) : contenu dans `frontend/src/app/utils/changelog.ts`, à compléter à chaque release (en français, pour les joueurs, sans détail technique).
