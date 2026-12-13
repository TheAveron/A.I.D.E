# A.I.D.E

[![CodeQL](https://github.com/TheAveron/A.I.D.E/actions/workflows/codeql.yml/badge.svg)](https://github.com/TheAveron/A.I.D.E/actions/workflows/codeql.yml)

**Assistant Intelligent Dédié à l'Économie**

A.I.D.E est une application web full-stack qui gère l'économie virtuelle d'un serveur Minecraft roleplay : factions, monnaies, marché, transactions, réseau de transport, documentation et cartes du serveur.

- **Backend** : FastAPI + PostgreSQL (SQLAlchemy 2.1 avec le pilote psycopg 3, Alembic, authentification JWT)
- **Frontend** : React 19 + TypeScript 6, React Router 8 (mode SPA) et Vite 8
- **Déploiement** : le backend sert lui-même le frontend compilé, les cartes et la documentation. Deux façons de l'installer : sous Windows, la release GitHub installée par `scripts/deploy.bat`, en HTTP simple (installation actuelle, Caddy en option) ; sous Linux, Docker avec `compose.prod.yaml` et Caddy pour le HTTPS (prêt, pas encore utilisé)

## Sommaire

- [Fonctionnalités](#fonctionnalités)
- [Structure du dépôt](#structure-du-dépôt)
- [Prérequis](#prérequis)
- [Installation](#installation)
- [Lancer le projet](#lancer-le-projet)
- [Tests](#tests)
- [Déploiement](#déploiement)
- [HTTPS](#https)
- [Bot Discord](#bot-discord)
- [Sécurité](#sécurité)
- [Contribuer](#contribuer)
- [Licence](#licence)

## Fonctionnalités

- **Comptes et authentification** : inscription, connexion par JWT, profils, préférences, notifications.
- **Factions** : création, rôles et permissions par faction, demandes d'adhésion, gestion des membres (inviter, exclure, quitter), approbation par un administrateur.
- **Monnaies** : une monnaie par faction, avec historique des modifications.
- **Marché** : offres (publiques ou privées), transactions et historique, visibles uniquement par les parties concernées et les membres autorisés de la faction.
- **Réseau de transport** : stations, lignes et trains, avec une page dédiée pour chacun.
- **Documentation** : documents Markdown par serveur et par faction, éditeur intégré.
- **Archives et cartes** : documentation et cartes des anciens serveurs (Cube Crusaders, Age of Steam), carte actuelle avec calques.
- **Administration** : panneau d'administration, rôles de l'équipe par catégorie, gestion du marché, journal des actions et alertes de l'équipe sur Discord.

  | Rôle | Catégorie | Ce qu'il permet |
  |---|---|---|
  | `admin` | Comptes et rôles | Accès complet (root) : comptes, rôles de l'équipe, suppression de factions, clé du bot, tout le journal, et tout ce que permettent les autres rôles. À réserver à très peu de comptes. |
  | `money_admin` | Économie | Monnaies, modération des offres et des transactions, approbation des factions. |
  | `train_admin` | Réseau | Trains, lignes, gares et perturbations de tout le monde, codes d'adresse, conformité des schematics aux normes ferroviaires. |
  | `community_admin` | Communauté | Annonces et événements du serveur et des factions, calques de la carte, modération des schematics, des profils et des emblèmes. |
  | `discord_admin` | Discord | Salons où le site publie, état du bot, messages en échec. |

  Chacun lit dans le journal la partie de sa catégorie. Chaque rôle donné ou retiré et chaque mot de passe réinitialisé par un admin est inscrit au journal et annoncé dans le salon Discord « Alertes de l'équipe » s'il est choisi.

## Structure du dépôt

```
A.I.D.E/
├── backend/
│   ├── main.py              # Point d'entrée FastAPI (routes, CORS, logs, service du frontend)
│   ├── alembic/             # Migrations de base de données
│   ├── alembic.ini          # Réglages d'Alembic (sans identifiants : ils sont dans database.ini)
│   ├── app/
│   │   ├── api/             # Routeurs (auth, faction, offer, currencies, trains, ...)
│   │   ├── core/            # Paramètres, sécurité, erreurs, logs, limitation de débit
│   │   ├── crud/            # Accès aux données
│   │   ├── database/        # Connexion et modèles SQLAlchemy
│   │   └── schemas/         # Schémas Pydantic
│   ├── bot/                 # Bot Discord (python -m bot), voir « Bot Discord »
│   ├── documents/           # Markdown : archives figées (CubeCrusaders), pages d'Age of Steam (AgeOfSteam), documents des factions (AOS/, non versionné)
│   ├── scripts/             # Utilitaires en ligne de commande (create_admin.py, deploy_helper.py, backup.py)
│   └── tests/               # Tests pytest
├── frontend/
│   └── src/
│       ├── routes.ts        # Déclaration des routes
│       └── app/
│           ├── components/  # Composants, rangés par domaine
│           ├── hooks/       # Hooks, rangés par domaine
│           ├── pages/       # Pages (admin, factions, offers, network, archives, auth, users)
│           ├── types/       # Types TypeScript
│           └── utils/       # Utilitaires (dont la garde d'authentification)
├── scripts/                 # Exploitation du serveur, hors Docker
│   ├── deploy.bat / deploy.sh   # Mise à jour d'une installation à partir d'une release
│   ├── backup.bat / backup.sh   # Sauvegarde automatique (base, documents des factions, schematics)
│   ├── start.bat                # Lancement en production sous Windows (backend, bot Discord, Caddy en option)
│   └── Caddyfile                # HTTPS sous Windows (Caddy, facultatif)
├── docker/                  # Images et Caddyfile de Docker (compose.yaml, compose.prod.yaml)
└── .github/                 # CodeQL, Dependabot, build du frontend des releases, code de conduite
```

## Prérequis

- Python 3.11 ou plus récent (la CI teste en 3.13, les images Docker utilisent 3.15)
- Node.js 22.22 ou plus récent et npm (version utilisée pour les releases : `frontend/.nvmrc`, actuellement Node 26 LTS)
- PostgreSQL (version 19 dans Docker et dans la CI). Le `pg_dump` des sauvegardes doit être de la même version majeure que le serveur, ou plus récent
- Facultatif : Docker avec Compose, pour le [développement](#docker-développement) et les [tests](#tests) sans PostgreSQL local

## Installation

### 1. Cloner le dépôt

```bash
git clone https://github.com/TheAveron/A.I.D.E.git
cd A.I.D.E
```

### 2. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt
```

`requirements-dev.txt` inclut `requirements.txt` et ajoute les outils de développement (pytest, pytest-xdist, httpx, black, isort). En production, `scripts/deploy.bat` / `scripts/deploy.sh` n'installent que `requirements.txt`.

Créez le dossier `backend/app/config/` (il n'est pas versionné) avec deux fichiers.

`backend/app/config/.env` :

```ini
SECRET_KEY=une-longue-valeur-aleatoire-d-au-moins-32-caracteres
ENV=development
```

Pour générer une clé :

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

`backend/app/config/database.ini` :

```ini
[postgresql]
host=localhost
port=5432
database=aide
user=aide
password=mot_de_passe
```

Créez la base PostgreSQL correspondante, puis appliquez les migrations. Elles se connectent avec `database.ini`, comme l'application : `backend/alembic.ini` ne contient aucun identifiant.

```bash
alembic upgrade head
```

Créez enfin un compte administrateur. Il n'existe volontairement aucune route HTTP pour cela ; la commande demande le mot de passe sans l'afficher :

```bash
python -m scripts.create_admin --username votre_pseudo

# ou, pour promouvoir un compte existant :
python -m scripts.create_admin --promote --username votre_pseudo
```

### 3. Frontend

```bash
cd frontend
npm install
```

## Lancer le projet

### Développement

Dans deux terminaux :

```bash
# Backend (depuis backend/)
fastapi dev main.py
```

```bash
# Frontend (depuis frontend/)
npm run dev
```

- Frontend : http://localhost:5173
- API : http://localhost:8000
- Documentation interactive de l'API : http://localhost:8000/docs

En mode `development`, le CORS n'autorise que `http://localhost:5173` et `http://127.0.0.1:5173`. Le serveur de dev Vite transmet au backend (`AIDE_API_URL`, par défaut `http://localhost:8000`) toutes les requêtes qui ne sont ni une page, ni un module Vite, ni un fichier de `public/`.

### Docker (développement)

`compose.yaml` lance PostgreSQL, le backend (`fastapi dev`, migrations Alembic au démarrage) et le serveur de dev Vite, avec rechargement à chaud : le code est monté, pas copié. **Développement et tests uniquement** : la production reste sur `scripts/deploy.bat` / `scripts/start.bat`.

```bash
cp .env.example .env            # puis renseignez SECRET_KEY (et AIDE_UID/AIDE_GID si id -u ne donne pas 1000)
docker compose up --build
```

- Frontend : http://localhost:5173, API : http://localhost:8000/docs, PostgreSQL : `localhost:5433` (base, utilisateur et mot de passe `aide` par défaut).
- La base vit dans le volume `aide-dev_db-data` (`docker compose down -v` l'efface). Elle est indépendante de votre `database.ini`, que les conteneurs ignorent.
- `backend/documents/maps` est lu à travers le montage, jamais copié dans une image ; s'il n'existe pas, il est créé vide.
- Compte administrateur : `docker compose exec backend python -m scripts.create_admin --username votre_pseudo`.
- Tests backend : `docker compose run --rm backend python -m pytest -q` (base `aide_test` du même PostgreSQL, voir [Tests](#tests)).
- Après un changement de `package-lock.json` ou des `requirements*.txt` : `docker compose up --build -V`.
- **Changement de version majeure de PostgreSQL** (par exemple 17 → 19) : le nouveau PostgreSQL ne sait pas ouvrir les fichiers de l'ancien et le conteneur `db` refuse de démarrer. La base doit être exportée avec l'ancienne version, puis réimportée dans un volume neuf :

  ```bash
  # 1. Export, avec l'ancienne image lancée à la main sur le volume
  docker compose down
  docker run -d --name pg-old -v aide-dev_db-data:/var/lib/postgresql/data -e POSTGRES_PASSWORD=x postgres:17
  sleep 5 && docker exec pg-old pg_dump -U aide -Fc aide > aide-dev.dump
  docker rm -f pg-old
  # 2. Volume neuf et import
  docker volume rm aide-dev_db-data
  docker compose up -d --wait db
  docker compose exec -T db pg_restore -U aide -d aide --no-owner < aide-dev.dump
  ```

  La base `aide_test` n'a pas besoin d'être exportée : les tests la recréent. Gardez `aide-dev.dump` jusqu'à avoir vérifié le site.

### Production locale

```bash
cd frontend && npm run build     # génère frontend/build/client
cd ../backend && fastapi run main.py
```

Le backend sert alors le frontend compilé (`/assets` et le reste du build), les cartes (`/maps`) et la documentation.

> **Cartes** : `main.py` monte le dossier `backend/documents/maps`, qui n'est pas versionné dans le dépôt. Créez-le (même vide) ou déposez-y vos exports de carte, sinon le backend refusera de démarrer.

## Tests

Les tests backend tournent sur PostgreSQL, comme la production, dans une base dédiée dont le nom doit finir par `_test` : elle est créée au premier lancement, puis **vidée après chaque test**. Ne la faites jamais pointer vers une vraie base.

Le plus simple est d'utiliser le PostgreSQL du compose (voir [Docker](#docker-développement)) :

```bash
docker compose up -d db
cd backend
python -m pytest -q
```

Sans réglage, les tests utilisent `postgresql+psycopg://aide:aide@localhost:5433/aide_test`. Pour une autre base (PostgreSQL local, CI), définissez `AIDE_TEST_DATABASE_URL`, par exemple `postgresql+psycopg://aide:mot_de_passe@localhost:5432/aide_test`. L'utilisateur doit avoir le droit de créer la base, ou elle doit déjà exister. Les tests ne se connectent jamais à la base de `database.ini`, mais le fichier doit exister (ou `AIDE_DATABASE_INI` pointer vers un autre fichier).

Dans le conteneur : `docker compose run --rm backend python -m pytest -q`.

Pour la suite complète, `python -m pytest -q -n auto` répartit les tests sur tous les processeurs (pytest-xdist, comme la CI). Chaque processus a sa propre base, à côté de celle des tests : `aide_test` devient `aide_gw0_test`, `aide_gw1_test`… L'utilisateur doit alors avoir le droit de créer des bases. Pour un seul fichier, inutile : `python -m pytest -q tests/test_trains.py`.

Côté frontend :

```bash
cd frontend
npm run lint
```

## Déploiement

Deux installations de production sont possibles. Sous Windows, le site est servi en HTTP simple par le backend lui-même, sur le port 80 ; Caddy (HTTPS) y reste possible en option. Avec Docker, Caddy sert toujours le site en HTTPS. Dans les deux cas, le backend envoie la politique de sécurité du contenu (voir [Sécurité](#sécurité)).

| | Windows (installation actuelle) | Docker sous Linux (prêt, pas encore utilisé) |
|---|---|---|
| Mise à jour | `scripts\deploy.bat` depuis une release GitHub | `git checkout vX.Y.Z` puis `docker compose ... up -d --build` |
| Lancement | `scripts\start.bat` (backend sur le port 80, bot Discord ; Caddy avec `AIDE_CADDY=1`) | `compose.prod.yaml` (base, backend, bot, Caddy) |
| Réglages | `backend/app/config/.env`, `database.ini`, `backend/bot/.env` | `.env.prod` |
| HTTPS | Aucun par défaut ; en option `scripts/Caddyfile` (voir [HTTPS](#https)) | `docker/Caddyfile` |
| Sauvegardes | `scripts\backup.bat` (tâche planifiée) | `scripts.backup` dans le conteneur (cron) |

Les sections qui suivent décrivent l'installation Windows (les scripts `.sh` font de même sous Linux, hors Docker) ; Docker a sa propre section, [Docker (production, Linux)](#docker-production-linux).

Une installation de production se met à jour à partir des **releases GitHub** : le code vient du tag de la release, le frontend déjà compilé vient du zip attaché à la release. La machine de déploiement n'a donc besoin ni de Node.js ni de npm.

### Publier une version

1. Fusionnez les changements dans `main`.
2. Publiez une release GitHub avec un tag `vX.Y.Z` (par exemple `v1.4.0`). Un tag avec un tiret (`v1.4.0-rc1`) est une pré-version : il n'est jamais déployé automatiquement.
3. Le workflow `.github/workflows/release-build.yml` compile le frontend et attache `AIDE_Front_X.Y.Z.zip` à la release. Comptez une à deux minutes : tant que le zip n'est pas là, le script de déploiement s'arrête sans rien modifier.

### Préparer la machine (une seule fois)

Suivez l'[installation](#installation) du backend (le frontend n'est pas nécessaire), puis :

- dans `backend/app/config/.env`, mettez `ENV=production` (la liste CORS est alors vide, le frontend étant servi par le même domaine que l'API) et une `SECRET_KEY` longue et unique, jamais partagée ;
- installez les outils clients de PostgreSQL : le déploiement sauvegarde la base avec `pg_dump`. Le script utilise, dans l'ordre : la variable d'environnement `PG_DUMP` (chemin complet de l'exécutable), le `PATH`, puis `C:\Program Files\PostgreSQL\*\bin` ;
- créez `backend/documents/maps` et déposez-y les exports de carte (voir [Cartes](#cartes)) ;
- ouvrez le port **80** (TCP) : redirection sur la box ou le routeur vers la machine, et règle du pare-feu Windows (PowerShell administrateur : `New-NetFirewallRule -DisplayName "A.I.D.E HTTP" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow`) ;
- en HTTP simple, mettez `AIDE_SITE_URL=http://cubecrusader.serveminecraft.net` (adresse des liens du site et du bot). La connexion et la création de compte avec Discord sont alors désactivées d'elles-mêmes : elles exigent le HTTPS (voir [Connexion avec Discord](#connexion-avec-discord)) ;
- Caddy n'est nécessaire que pour le HTTPS (voir [HTTPS](#https)). Les journaux du backend sont écrits dans `backend/logs/aide.log` ;
- facultatif : le bot Discord (voir [Bot Discord](#bot-discord)), et les réglages ci-dessous dans `backend/app/config/.env`.

| Variable | Rôle |
|---|---|
| `SECRET_KEY` | Obligatoire. Signe les sessions : longue, aléatoire, unique |
| `ENV` | `production` sur le serveur (CORS fermé) ; `development` par défaut |
| `AIDE_CADDY` | `1` : `scripts\start.bat` lance Caddy (HTTPS) devant le backend. Absent : HTTP simple sur le port 80 |
| `SCHEMATICS_DIR` | Dossier des schematics envoyés par les joueurs. Par défaut `backend/uploads/schematics` ; de préférence hors du dépôt |
| `PREVIEWS_DIR` | Dossier des images d'aperçu des liens de la carte partagés sur Discord. Par défaut `backend/uploads/previews` |
| `AVATARS_DIR` | Dossier des photos de profil Discord des comptes liés, téléchargées par le site (un cache, qu'on peut vider). Par défaut `backend/uploads/avatars` |
| `PREVIEWS_MAX_MB`, `PREVIEWS_PER_HOUR` | Plafonds de ces images : place sur le disque (1024 Mo par défaut) et nouvelles images par heure pour tout le site (120 par défaut). Au-delà, les liens restent sans image |
| `AIDE_BACKUP_DIR` | Dossier des [sauvegardes automatiques](#sauvegardes-automatiques) |
| `AIDE_SITE_URL` | Adresse publique du site (liens, connexion Discord). Par défaut `https://cubecrusader.serveminecraft.net` : en HTTP simple, mettez `http://cubecrusader.serveminecraft.net` |
| `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET`, `DISCORD_GUILD_ID` | [Connexion](#connexion-avec-discord) et [création de compte](#créer-un-compte-avec-discord) avec Discord |
| `CSP_MODE` | `enforce` par défaut ; `report-only` ou `off` pour diagnostiquer une page cassée (voir [Sécurité](#sécurité)) |
| `AIDE_INTERNAL_NETWORKS` | Réseaux, en plus de `127.0.0.1`, autorisés sur l'API interne du bot. Inutile sous Windows (réglé par `compose.prod.yaml` avec Docker) |
| `PG_DUMP` | Chemin complet de `pg_dump`, s'il n'est pas trouvé tout seul |

Les réglages du bot (`DISCORD_BOT_TOKEN`, `AIDE_BOT_API_KEY`, `DISCORD_ALERT_CHANNEL_ID`) vont dans `backend/bot/.env`, pas dans celui du site.

### Mettre à jour

Depuis la racine du dépôt :

```bash
scripts\deploy.bat      # Windows (cmd) : dernière release publiée
scripts/deploy.sh       # Linux, macOS ou Git Bash
```

Les scripts ne modifient rien tant que tout ce qui peut échouer n'a pas été vérifié :

| Étape | Ce que fait le script | Si elle échoue |
|---|---|---|
| 1 | Refuse de continuer si des fichiers suivis par git sont modifiés localement | rien n'est modifié |
| 2 | Prend la dernière **release publiée** (API GitHub), ou la version donnée en argument | rien n'est modifié |
| 3 | Vérifie `backend/.venv` et `backend/alembic.ini` | rien n'est modifié |
| 4 | Télécharge le zip du frontend et le prépare dans `frontend/build.new` | rien n'est modifié |
| 5 | Sauvegarde la base dans `backend/backups/` | rien n'est modifié |
| 6 | Pour un retour en arrière : redescend la base (voir ci-dessous) | le script indique la sauvegarde |
| 7 | `git checkout` du tag, `pip install`, `alembic upgrade head` | le script indique la sauvegarde |
| 8 | Remplace `frontend/build` par le nouveau build (l'ancien reste dans `frontend/build.old`) | le script dit quoi faire |

> **Scripts déplacés dans `scripts/`** (à partir de la v1.9.0) : `deploy`, `start`, `backup` et le `Caddyfile` ne sont plus à la racine. Le premier déploiement d'une version qui les contient se lance encore avec l'ancien `deploy.bat` de la racine, qui disparaît ensuite. Une fois sur cette version, à faire une seule fois sur le serveur Windows :
>
> - service Caddy, s'il est installé et que vous gardez le HTTPS (PowerShell administrateur) : `sc.exe config caddy binPath= "C:\caddy\caddy.exe run --config C:\chemin\vers\A.I.D.E\scripts\Caddyfile"`, puis `sc.exe stop caddy` et `sc.exe start caddy` ;
> - tâche planifiée de sauvegarde : remplacer `backup.bat` par `scripts\backup.bat` dans la commande ;
> - raccourcis éventuels vers `start.bat` : `scripts\start.bat`.
>
> Un retour à une version antérieure remet les anciens scripts à la racine.

Une fois le script terminé, **relancez le site** (voir [Lancer le site en production](#lancer-le-site-en-production)).

> **Installation en v1.3.2b ou avant** : le `deploy.bat` de ces versions est remplacé par le `git checkout` pendant qu'il s'exécute, et `cmd` lit alors la suite au milieu du nouveau fichier (la migration de la base peut être sautée sans message). Les scripts suivants s'en protègent, mais c'est l'ancien qui lance le déploiement : la première fois, passez d'abord sur la nouvelle version à la main, puis lancez son script, qui ne change alors plus en cours de route.
>
> ```bash
> git fetch --tags
> git checkout vX.Y.Z
> scripts\deploy.bat vX.Y.Z
> ```

### Lancer le site en production

Sous Windows, depuis la racine du dépôt (ou double-clic sur `scripts\start.bat`) :

```bat
scripts\start.bat
```

Le script ne déploie rien : il vérifie que l'installation est complète (venv, `.env`, `database.ini`, `frontend/build`, `documents/maps`), lance le bot Discord dans une autre fenêtre s'il est configuré (`DISCORD_BOT_TOKEN` et `AIDE_BOT_API_KEY`), puis le backend dans la fenêtre du script. S'il manque quelque chose, ou si le port du backend est déjà occupé, il s'arrête en disant pourquoi.

- **Par défaut, HTTP simple** : le backend écoute directement sur le port 80 (`0.0.0.0:80`), sans Caddy. Le bot le joint sur `http://127.0.0.1:80`, sauf si `AIDE_API_URL` est donné dans ses réglages.
- **Avec `AIDE_CADDY=1`** (ligne dans `backend/app/config/.env`, ou variable d'environnement) : le script vérifie `scripts/Caddyfile`, démarre Caddy s'il ne tourne pas encore (le service Windows `caddy` s'il existe, sinon `caddy.exe` dans une fenêtre à part), puis lance le backend sur `127.0.0.1:8000`, derrière Caddy. Voir [HTTPS](#https).

Pour arrêter le site : `Ctrl+C` dans la fenêtre du backend, puis fermez celle du bot Discord (et celle de Caddy, ou `sc.exe stop caddy`, en mode HTTPS). Pour un déploiement, arrêtez le backend **et le bot**, qui utilisent le même venv (Windows refuse à `pip install` de remplacer un module chargé par un programme en marche) ; Caddy peut continuer de tourner.

> **Passer du HTTPS au HTTP simple** : si Caddy est installé comme service Windows, il démarre avec la machine et occupe le port 80. Arrêtez-le et désactivez son démarrage automatique (PowerShell administrateur : `sc.exe stop caddy`, puis `sc.exe config caddy start= demand`). Les navigateurs qui ont déjà visité le site en HTTPS gardent la consigne HSTS de Caddy (un an) et refusent le HTTP sur ce domaine jusqu'à son expiration.

Sur Linux sans Docker, depuis `backend/`, venv activé (et le bot, s'il est configuré : `python -m bot` dans un autre terminal) :

```bash
fastapi run main.py --host 127.0.0.1
```

`--host 127.0.0.1` n'accepte que les connexions de la machine elle-même, c'est-à-dire de Caddy : les joueurs passent obligatoirement par le HTTPS. Sans Caddy, le site n'est plus joignable de l'extérieur.

### Revenir à une version précédente

```bash
scripts\deploy.bat v1.3.2      # ou scripts/deploy.sh v1.3.2
```

Si la base contient des migrations que cette version ne connaît pas, le script la fait redescendre **avant** de changer de code (seul le code récent sait défaire ses propres migrations), puis installe l'ancienne version. Les migrations qui transforment des données ne sont pas toutes réversibles : par exemple, la 0019 transforme les marqueurs « gare » en vraies gares, et son retour en arrière ne recrée pas ces marqueurs. Pour retrouver exactement l'état d'avant, restaurez la sauvegarde.

### Sauvegardes

Chaque déploiement écrit `backend/backups/aide_<version>_<date>.dump` (format personnalisé de `pg_dump`, dossier ignoré par git). Ces fichiers ne sont jamais supprimés automatiquement : faites le ménage de temps en temps.

Pour restaurer une sauvegarde, backend arrêté :

```bash
pg_restore --clean --if-exists -h HOTE -p PORT -U UTILISATEUR -d BASE backend/backups/aide_v1.4.0_20261122-120000.dump
```

Une sauvegarde peut aussi être prise à la main, depuis `backend/` avec le venv activé :

```bash
python -m scripts.deploy_helper backup manuel
```

### Sauvegardes automatiques

`scripts/backup.sh` (Linux/macOS) et `scripts\backup.bat` (Windows) lancent `backend/scripts/backup.py`. Chaque exécution écrit deux fichiers de même horodatage :

- `aide_AAAAMMJJ-HHMMSS_db.dump` : la base (`pg_dump`, format personnalisé, configuration lue dans `database.ini`) ;
- `aide_AAAAMMJJ-HHMMSS_files.tar.gz` : les documents des factions (`backend/documents/AgeOfSteam/factions` et `backend/documents/AOS`) et le dossier des schematics (`SCHEMATICS_DIR`). Les cartes (`documents/maps`) n'y sont jamais.

Le dossier de destination est, dans l'ordre : l'option `--dest`, la variable `AIDE_BACKUP_DIR` (environnement ou `backend/app/config/.env`), puis `backend/backups/auto`. **Choisissez un dossier hors du dépôt, idéalement sur un autre disque.**

La rotation garde la dernière sauvegarde de chacun des 7 derniers jours et de chacune des 4 dernières semaines ; le reste est supprimé. Les fichiers qui ne suivent pas ce nommage (par exemple ceux du déploiement) ne sont jamais touchés.

Codes de sortie : `0` terminé, `1` `pg_dump` introuvable ou en échec, `2` configuration (dossier de destination, `database.ini`), `3` archive impossible. En cas d'échec, les fichiers de l'exécution sont supprimés et rien n'est effacé par la rotation.

**Planifier**

- Linux (cron, tous les jours à 4 h) : `0 4 * * * /chemin/vers/A.I.D.E/scripts/backup.sh --dest /mnt/sauvegardes/aide >> /var/log/aide-backup.log 2>&1`
- Windows : `schtasks /create /tn "AIDE sauvegarde" /sc daily /st 04:00 /tr "C:\chemin\vers\A.I.D.E\scripts\backup.bat --dest D:\sauvegardes\aide"` (ou le Planificateur de tâches, qui permet d'être alerté d'un code de sortie non nul).

**Restaurer** (backend arrêté)

```bash
pg_restore --clean --if-exists -h HOTE -p PORT -U UTILISATEUR -d BASE aide_20261207-040000_db.dump
tar -xzf aide_20261207-040000_files.tar.gz -C /dossier/temporaire
```

Puis recopiez `documents/AgeOfSteam/factions`, `documents/AOS` et `schematics` extraits à leur place (`backend/documents/...` et le dossier `SCHEMATICS_DIR`). Vérifiez régulièrement qu'une restauration fonctionne.

### Cartes

La carte du serveur actuel (`/actual`) est un export web de [uNmINeD](https://unmined.net/), déposé dans `backend/documents/maps/<dossier>`. Ce dossier n'est pas versionné : il faut le copier sur la machine de déploiement.

```bash
unmined-cli web render --world="chemin/du/monde" --output="backend/documents/maps/OAOS_zoom" --zoomin="2" --zoomout="7" --shadows="3d" --background="#313338"
```

- `--background` colore les chunks non générés ; sans lui ils sont noirs, et les tuiles étant en JPEG, cette couleur ne peut pas être changée après coup. Le site reprend la même couleur comme fond de carte.
- La première lettre du dossier donne la dimension : `O` pour l'Overworld, `N` pour le Nether, `E` pour l'End. Les gares affichées sont celles de cette dimension.
- Un nouveau dossier se déclare dans `frontend/src/app/utils/maps.ts` : `MAP_LABELS` pour son nom, et `CURRENT_MAP_VARIANTS` pour ajouter une dimension à `/actual` (le sélecteur de dimension apparaît dès qu'il y en a deux). Pour les aperçus Discord, le backend a la même liste dans `backend/app/previews/map_image.py` (`DIMENSION_FOLDERS`).
- **Aperçus Discord** : un lien vers une position (`/actual?x=…&z=…&zoom=…`) collé sur Discord montre une image de la carte autour du point. Le backend la fabrique à partir des tuiles (sans jamais les modifier) au premier passage du robot de Discord, puis la garde telle quelle dans `PREVIEWS_DIR` : un message reste illustré par la carte du jour où le lien a été partagé. Après un nouvel export, le même lien partagé à nouveau donne une nouvelle image. Rien n'est supprimé automatiquement ; vider ce dossier ne fait que retirer leur image aux anciens liens.

### Docker (production, Linux)

Pas encore utilisé : le serveur actuel tourne sous Windows avec `scripts/deploy.bat` et `scripts/start.bat`. `compose.prod.yaml` prépare un futur passage sous Linux : PostgreSQL, le backend (image `docker/Dockerfile`, qui contient le frontend compilé), le bot Discord (même image, voir [Bot Discord](#bot-discord)) et Caddy pour le HTTPS (`docker/Caddyfile`). Les réglages, bot compris, sont tous dans `.env.prod` (modèle commenté : `.env.prod.example`) ; les conteneurs ignorent `backend/app/config/`. Les migrations Alembic s'appliquent au démarrage du backend.

```bash
cp .env.prod.example .env.prod      # SECRET_KEY, POSTGRES_PASSWORD, domaine, dossiers
mkdir -p backups && sudo chown 10001 backups   # le backend tourne sous l'utilisateur 10001
docker compose -f compose.prod.yaml --env-file .env.prod up -d --build
```

- **Ports** : seul Caddy est exposé (80 et 443). La base et le backend ne sont joignables que par le réseau interne du compose. Si la machine fait aussi tourner autre chose sur 80/443 (par exemple le panel d'administration Minecraft servi par Tailscale, qui n'est pas géré par ce dépôt), mettez dans `AIDE_BIND_IP` l'adresse locale de la machine : Caddy n'écoutera que sur celle-ci. Ce compose ne touche ni à Tailscale ni au panel.
- **Sécurité** : réseau interne isolé pour la base (aucun accès à Internet ni depuis l'extérieur), conteneurs en lecture seule sauf leurs volumes, aucun privilège superflu (`cap_drop`, `no-new-privileges`), backend sous un utilisateur sans droits, limites de mémoire, de CPU et de processus pour ne pas gêner le serveur Minecraft, journaux Docker plafonnés. Caddy ajoute les en-têtes de sécurité et refuse les requêtes de plus de 10 Mo. La politique de sécurité du contenu (CSP) vient du backend, comme sous Windows (voir [Sécurité](#sécurité)) ; `.env.prod` ne transmet pas `CSP_MODE`, ajoutez `CSP_MODE: report-only` à l'`environment` du service `backend` pour la diagnostiquer. Les images sont épinglées (version et empreinte), Dependabot propose les mises à jour.
- **Données** : la base, les documents des factions, les schematics, les journaux et les certificats de Caddy sont dans des volumes Docker (`docker volume ls`), conservés d'une mise à jour à l'autre. Les cartes (`AIDE_MAPS_DIR`) sont montées en lecture seule, jamais copiées dans l'image.
- **Mettre à jour** : sauvegarde, `git checkout vX.Y.Z`, puis la même commande `up -d --build`. Pour revenir en arrière, restaurez la sauvegarde avant de relancer l'ancienne version. Si la version majeure de PostgreSQL change, la base doit être restaurée depuis la sauvegarde dans un volume neuf (même principe qu'en développement, voir [Docker (développement)](#docker-développement)) ; le `pg_dump` de l'image du backend suit la version du service `db`.
- **Sauvegardes** : `docker compose -f compose.prod.yaml --env-file .env.prod exec -T backend python -m scripts.backup` écrit la base et les fichiers dans `AIDE_BACKUP_HOST_DIR`, avec la même rotation que `scripts/backup.sh`. À planifier avec cron.
- **Compte administrateur** : `docker compose -f compose.prod.yaml --env-file .env.prod exec backend python -m scripts.create_admin --username votre_pseudo`.
- **Reprendre les données du serveur Windows** : restaurer un `pg_dump` dans le conteneur `db` (`pg_restore` via `docker compose exec -T db`), puis copier `documents/AgeOfSteam/factions` et les schematics dans les volumes avec `docker compose cp` (vers `backend:/srv/backend/documents/AgeOfSteam/factions/` et `backend:/srv/data/schematics/`), et les rendre au backend : `docker compose ... exec -u root backend chown -R aide: /srv/backend/documents/AgeOfSteam/factions /srv/data/schematics`.

## HTTPS

Sous Windows, le HTTPS est **facultatif** : l'installation actuelle tourne en HTTP simple (voir [Lancer le site en production](#lancer-le-site-en-production)). Cette section décrit le mode `AIDE_CADDY=1`. Avec Docker, Caddy est toujours là (voir [Docker (production, Linux)](#docker-production-linux)).

Dans ce mode, le site est servi en HTTPS par [Caddy](https://caddyserver.com/), placé devant le backend. Caddy obtient le certificat tout seul (Let's Encrypt, ou ZeroSSL en secours), le renouvelle avant son expiration et redirige `http://` vers `https://`. La configuration est dans [`scripts/Caddyfile`](scripts/Caddyfile).

```
Joueurs ──https:443──▶ Caddy ──http──▶ 127.0.0.1:8000 (fastapi run)
        ──http:80────▶ (redirection vers https, validation du certificat)
```

### Installation sur Windows (une seule fois)

1. **Box / routeur** : redirigez les ports **80** et **443** (TCP) vers la machine. Supprimez toute redirection vers le port 8000 : le backend ne doit plus être joignable directement.
   Si le backend était lancé avec `--port=80`, retirez cette option : le port 80 revient maintenant à Caddy, et le backend écoute sur `127.0.0.1:8000` (valeur par défaut du port).
2. **Pare-feu Windows**, dans un PowerShell administrateur :

   ```powershell
   New-NetFirewallRule -DisplayName "Caddy HTTP/HTTPS" -Direction Inbound -Protocol TCP -LocalPort 80,443 -Action Allow
   ```

3. **Caddy** : téléchargez `caddy_windows_amd64.exe` depuis [la page de téléchargement](https://caddyserver.com/download) ou les [releases GitHub](https://github.com/caddyserver/caddy/releases), renommez-le `caddy.exe` et placez-le dans `C:\caddy\`.
4. **Premier essai** : ajoutez `AIDE_CADDY=1` et `AIDE_SITE_URL=https://cubecrusader.serveminecraft.net` dans `backend/app/config/.env`, puis lancez `scripts\start.bat`, qui démarre Caddy dans une fenêtre à part puis le backend. Pour lancer Caddy seul, depuis la racine du dépôt :

   ```powershell
   C:\caddy\caddy.exe run --config scripts\Caddyfile
   ```

   Les premières lignes doivent indiquer `certificate obtained successfully`. Ouvrez https://cubecrusader.serveminecraft.net : le cadenas doit apparaître, et `http://` doit rediriger vers `https://`.
5. **Service Windows**, pour que Caddy démarre avec la machine (PowerShell administrateur, chemin du dépôt à adapter) :

   ```powershell
   sc.exe create caddy start= auto binPath= "C:\caddy\caddy.exe run --config C:\chemin\vers\A.I.D.E\scripts\Caddyfile"
   sc.exe start caddy
   ```

   Après une modification de `scripts/Caddyfile` : `sc.exe stop caddy` puis `sc.exe start caddy`.

### Bon à savoir

- **Le nom de domaine** est un nom No-IP (`serveminecraft.net`). Une adresse gratuite No-IP doit être confirmée tous les 30 jours, sinon elle est supprimée et le certificat ne peut plus être renouvelé. Si l'adresse IP publique change, le client No-IP (DUC) doit tourner sur la machine pour la mettre à jour.
- **Certificats** : Caddy les stocke dans `%AppData%\Caddy` (compte qui exécute Caddy ; `C:\Windows\System32\config\systemprofile\AppData\Roaming\Caddy` pour le service). Rien à sauvegarder : en cas de perte, Caddy en redemande un.
- **HSTS** : `scripts/Caddyfile` demande aux navigateurs de ne plus utiliser que le HTTPS pendant un an. Ne pas y ajouter `includeSubDomains` ni `preload` : le domaine parent appartient à No-IP.
- **Adresse des joueurs** : Caddy transmet l'adresse réelle du client (`X-Forwarded-For`), que `fastapi run` accepte par défaut depuis `127.0.0.1`. La limitation des tentatives de connexion compte donc bien par joueur, et non pour tout le monde à la fois.
- **Changer de domaine** : remplacez `cubecrusader.serveminecraft.net` en tête de `scripts/Caddyfile`, puis redémarrez Caddy.

## Bot Discord

Le bot relie le site au serveur Discord de Cube Crusader. Il publie dans les salons choisis sur le site les annonces du serveur, les perturbations de lignes (ouverture et fin), les nouvelles offres publiques, les annonces de chaque faction dans son propre salon, et les schematics dans un salon de type forum (un fil par schematic : sa publication, ses nouvelles versions, le badge « conforme aux normes ferroviaires »). Chaque message est signé par son auteur et renvoie vers la page du site. Le bot ne touche pas au serveur Minecraft.

C'est un programme à part (`backend/bot/`). Le site écrit chaque message dans une file d'attente (`discord_outbox`), en même temps que l'événement : si le bot est arrêté, les messages l'attendent et partent à son redémarrage. Le bot n'a **aucun accès à la base de données** ni au code du site : tout passe par l'**API interne du site** (`/internal/bot/...`), avec sa propre clé. Cela couvre la file d'attente, la liste des salons, le tableau du réseau, les événements et les commandes. Pour une commande, le bot envoie l'identifiant Discord de la personne, et le site agit avec les droits du compte lié (voir [Commandes](#commandes)). Il ouvre lui-même sa connexion vers Discord : aucun port à ouvrir.

L'API interne n'est jamais accessible d'Internet : le backend ne la sert qu'aux requêtes venues de la machine elle-même (`127.0.0.1`) ou d'un réseau listé dans `AIDE_INTERNAL_NETWORKS` (le réseau Docker du backend et du bot, réglé dans `compose.prod.yaml`), et Caddy la refuse de son côté. La clé est exigée en plus. Sans elle, ou d'ailleurs, la réponse est la même : refusé.

### Créer l'application Discord (une seule fois)

1. Sur le [portail développeur Discord](https://discord.com/developers/applications), **New Application**.
2. Onglet **Bot** : **Reset Token** et copiez le jeton. Désactivez **Public Bot** (vous seul pouvez l'inviter). Laissez les *Privileged Gateway Intents* désactivés, sauf **Message Content Intent** si vous activez la reprise du forum des schematics (voir [Forum des schematics](#forum-des-schematics)).
3. Onglet **OAuth2 > URL Generator** : portées `bot` et `applications.commands`, permissions **View Channels**, **Send Messages**, **Send Messages in Threads** (fils des salons forum), **Embed Links**, **Read Message History** (forum des schematics) et **Manage Events** (événements du serveur), rien d'autre (surtout pas *Administrator*). Ouvrez l'adresse générée pour inviter le bot sur le serveur.
4. Sur Discord, mode développeur activé (Paramètres > Avancés) : clic droit sur le serveur > **Copier l'identifiant du serveur**.

### Configurer et lancer

Le bot a son propre fichier de réglages, `backend/bot/.env` (modèle : `backend/bot/.env.example`), séparé de celui du site. Il n'y trouve donc ni la `SECRET_KEY`, ni le mot de passe de la base, ni le secret OAuth. Avec Docker, ses réglages vont dans `.env.prod` : le service `bot` ne reçoit que les siens.

```ini
DISCORD_BOT_TOKEN=le-jeton-du-bot
DISCORD_GUILD_ID=identifiant-du-serveur
# La clé du bot pour l'API du site (voir ci-dessous)
AIDE_BOT_API_KEY=la-cle-du-bot
# Facultatif, pour les liens des messages
AIDE_SITE_URL=https://cubecrusader.serveminecraft.net
# Facultatif : adresse du backend vue par le bot (par défaut
# http://127.0.0.1:8000 ; Docker : http://backend:8000, déjà réglé)
# AIDE_API_URL=http://127.0.0.1:8000
# Facultatif : reprendre sur le site les posts du forum des schematics
# (cochez d'abord « Message Content Intent », voir ci-dessous)
DISCORD_FORUM_IMPORT=0
```

Tant que `backend/bot/.env` n'existe pas, le bot lit ses réglages (et seulement ceux-là) dans `backend/app/config/.env`, et le signale dans son journal. Pour séparer : déplacez `DISCORD_BOT_TOKEN`, `AIDE_BOT_API_KEY` et `DISCORD_ALERT_CHANNEL_ID` dans `backend/bot/.env`, copiez-y `DISCORD_GUILD_ID` et `AIDE_SITE_URL` (le site s'en sert aussi), puis relancez le bot.

**La clé du bot** : un admin la crée dans l'administration, onglet **Discord**, bloc « Clé du bot ». Elle n'est affichée qu'une fois : copiez-la dans `AIDE_BOT_API_KEY` et relancez le bot. Le site n'en garde que l'empreinte. **Changer la clé** invalide aussitôt l'ancienne (le changement est inscrit au journal) : le bot s'arrête jusqu'à ce que la nouvelle soit dans ses réglages. À faire en cas de fuite.

- **Windows** : `scripts\start.bat` lance le bot dans une fenêtre à part quand `DISCORD_BOT_TOKEN` et `AIDE_BOT_API_KEY` sont remplis. À la main : `cd backend` puis `.venv\Scripts\python -m bot`.
- **Linux** : `cd backend && .venv/bin/python -m bot`.
- **Docker** : le service `bot` de `compose.prod.yaml` (même image que le backend). Il n'est relié qu'au backend, par un réseau à part (`botlink`), et à Internet pour joindre Discord. Il ne voit pas la base. Sans jeton, il s'arrête aussitôt et ne redémarre pas.

Ensuite, sur le site, un admin donne le rôle **Admin Discord** à qui gérera le bot (onglet **Comptes** de l'administration). Un admin a aussi accès à tout cela. L'onglet **Discord** de l'administration montre l'état du bot. Il sert à choisir le salon de chaque publication, à attribuer à chaque faction son salon d'annonces et à envoyer un message de test. La faction active ensuite la publication depuis sa page, sous ses annonces. Qui peut lire chaque salon se règle sur Discord.

Une faction peut aussi publier son **journal d'activité** dans son salon, groupe par groupe (membres, rôles, faction, offres, documents), depuis le bloc « Sur Discord » de ses annonces. Le journal est réservé aux membres : seul un membre de la faction qui écrit ses annonces peut l'activer, en confirmant que le salon n'est lisible que par la faction ; un changement de salon le désactive. Les demandes d'adhésion ont leur propre case, qu'un membre qui gère les adhésions est seul à pouvoir cocher : chaque nouvelle demande arrive alors avec les boutons **Accepter** et **Refuser**, qui agissent avec les droits du compte du site lié à Discord de celui qui clique (sans compte lié ou sans le droit, rien ne se passe) ; le message indique ensuite qui a décidé. Les échecs d'envoi n'apparaissent pas dans l'onglet Discord de l'administration.

Le **tableau d'état du réseau** est un seul message que le bot modifie (toutes les 30 secondes au plus) quand l'état d'une ligne change : ouverture ou fin d'un avis, y compris à sa date de fin. Choisissez un salon où personne n'écrit ; un admin Discord peut épingler le message à la main. S'il est supprimé, le bot le publie de nouveau ; si le tableau change de salon ou est désactivé, l'ancien message est supprimé.

Les **événements** de la page `/evenements` (ceux du serveur, créés par les admins, et ceux des factions, créés par leur chef ou un rôle qui écrit les annonces) sont annoncés dans le salon « Événements » : à la création, à l'annulation, et un rappel une heure avant le début. Tant que ce salon est choisi, le bot crée aussi un **événement Discord** pour chacun, que les membres peuvent marquer « intéressé » : il est modifié quand l'événement change sur le site et supprimé s'il est annulé. Sans la permission **Manage Events**, les messages partent quand même et le journal du bot le signale une fois.

**Le site ne répond plus** : le bot dépend du site. S'il ne lui répond plus pendant une minute et demie, le bot le dit dans le salon « Alertes : le site ne répond plus / de nouveau » de l'onglet Discord (ou, s'il n'est pas choisi, dans le salon `DISCORD_ALERT_CHANNEL_ID` de ses réglages), puis il prévient quand le site répond de nouveau, avec la durée de la panne. Pendant la panne, les publications attendent dans la file. Au plus une alerte toutes les 10 minutes, même si le site tombe et revient sans cesse. Choisissez un salon lu par l'équipe.

### Forum des schematics

Le forum des schematics est le lieu principal de publication : le site le reproduit. Avec `DISCORD_FORUM_IMPORT=1` et le forum choisi pour « Schematics (salon forum) » dans l'onglet Discord :

- un post qui contient un fichier `.nbt` devient un schematic de la galerie : titre du post, premier message comme description, tags du forum (ceux qui sont des tags valides du site), première image comme aperçu. Un post ouvert sans fichier le devient quand son auteur y envoie le `.nbt` ; le bot le lui rappelle ;
- un nouveau `.nbt` envoyé par l'auteur dans son post devient une nouvelle version, avec le texte du message comme note. Celui de quelqu'un d'autre est refusé ;
- changer le titre, les tags ou le premier message du post change le schematic. Sur le site, ces champs sont alors en lecture seule (le bot ne peut pas modifier le message d'un joueur) ; les versions, l'aperçu et le badge restent gérés sur le site ;
- supprimer le post sur Discord **masque** le schematic : seuls les admins le voient (case « Masqués » de la galerie) et peuvent le rendre visible ;
- les autres réponses restent sur Discord : le bot n'envoie au site que les messages qui contiennent un `.nbt`, et le site affiche un lien vers la discussion.

Le bot répond dans le post (lien vers le site, ou raison d'un refus : fichier illisible, plus de 5 Mo, pas l'auteur). Les fichiers sont vérifiés par le site comme un envoi depuis la galerie.

**Auteurs sans compte** : quelqu'un qui publie sans compte sur le site est enregistré comme « fantôme » : son identifiant et son nom Discord, rien d'autre, et seulement quand un schematic ou une version est repris. Dès qu'il crée son compte avec Discord ou lie Discord à son compte, ses schematics lui sont rattachés et le fantôme est effacé. Il l'est aussi quand ses schematics sont tous supprimés.

**Mise en place** : portail développeur > **Bot** > cochez **Message Content Intent** (pas de vérification de Discord tant que le bot est sur moins de 100 serveurs), puis `DISCORD_FORUM_IMPORT=1` et relancez le bot. Sans la case cochée, Discord refuse la connexion du bot. Sur Discord, ne laissez au bot l'accès en lecture qu'aux salons où il publie : il ne lit les messages que du forum des schematics, mais l'intent lui donne le texte de tous les salons qu'il voit.

### Commandes

Le bot enregistre ses commandes sur le serveur `DISCORD_GUILD_ID` seulement, au démarrage (portée `applications.commands` à l'invitation ; sans elle, le journal le signale et les publications continuent).

| Commande | Qui | Ce qu'elle fait |
| --- | --- | --- |
| `/aide [thème]` | tout le monde | Les commandes du bot, une page par thème (carte et réseau, marché, factions et profil, annonces et notifications), avec un menu et des boutons pour changer de page ; 🔒 marque celles qui demandent un compte lié. Réponse visible de vous seul, même quand le site est injoignable |
| `/carte x z [dimension] [nom]` | tout le monde | Lien vers cette position de la carte, avec son aperçu |
| `/ligne <ligne>` | tout le monde | État de la ligne et perturbations en cours |
| `/itineraire <départ> <arrivée>` | tout le monde | Trajet en train entre deux gares, avec les perturbations sur le chemin |
| `/faction <faction>` | tout le monde | Fiche publique d'une faction (emblème, chef, membres) |
| `/adresse <recherche>` | tout le monde | Registre des codes d'adresse de colis : `06` ou `06-mairie` donne le titulaire et le lieu du code (avec un bouton vers la carte), `Arla` donne les codes de ce nom |
| `/profil [joueur] [membre]` | tout le monde | Profil public d'un joueur, par son nom sur le site ou son compte Discord lié (le vôtre par défaut) |
| Clic droit sur un message > Applications > « Ouvrir sur la carte » | tout le monde | Lien de la carte vers les coordonnées écrites dans le message (« 120 64 -340 », « x: 120 z: -340 ») |
| `/offres` | tout le monde | Les 5 dernières offres publiques ouvertes (réponse visible de vous seul) |
| `/lier` | tout le monde | À quel compte du site votre Discord est lié, ou comment le lier |
| `/annonce <faction\|serveur>` | compte lié | Formulaire titre + texte, publié sur le site avec les droits du compte lié |
| `/perturbation <ligne> <état> <message> [heures]` | compte lié | Avis sur une ligne, avec les droits du compte lié |
| `/retour-normal <ligne>` | compte lié | Clôt les avis en cours de la ligne (mêmes droits que `/perturbation`) |
| `/alerte ajouter <mot-clé> [type] [monnaie]`, `/alerte liste`, `/alerte supprimer <alerte>` | compte lié | Vos alertes sur les nouvelles offres, comme « Mes alertes » du marché (20 au plus) |
| `/offre <type> <objet> <quantité> <prix> <monnaie> [au nom de] [jours]` | compte lié | Récapitulatif visible de vous seul, puis bouton **Publier** (5 minutes) : offre publique publiée avec les droits du compte lié (au nom de la faction : chef ou rôle « créer des offres ») |
| Bouton **Accepter** sous une offre publique du salon des offres | compte lié | Visible de vous seul : pour vous ou pour votre faction (chef ou rôle « accepter des offres »), puis la quantité ; l'offre est acceptée avec les droits du compte lié, comme sur le site |
| `/notification [type] [on\|off] [où]` | compte lié | Sans argument : vos réglages. Sinon active ou coupe un type de notification (ou toutes) en message privé, ou sur le site avec `où: site` |

### Notifications en message privé

Chaque joueur choisit, type par type, ce qu'il reçoit sur le site et en message privé du bot (Paramètres > Notifications, ou `/notification`). Les messages privés sont coupés par défaut et demandent un compte lié. Les avis de sécurité (mot de passe réinitialisé, liaison Discord) arrivent toujours sur le site et jamais sur Discord. Si le joueur a fermé ses messages privés, le message est abandonné ; ces échecs n'apparaissent pas dans l'onglet Discord de l'administration.

Les commandes sont exécutées par le site (`backend/app/discord_commands.py`), à la demande du bot. Le bot transmet l'identifiant Discord de la personne. Le site retrouve le compte lié et n'accepte que les commandes de sa liste : jamais de mot de passe, de page d'administration ou de suppression de compte. Les commandes qui modifient le site passent par les mêmes fonctions que le site : mêmes droits (chef ou rôle « annonces » pour une faction, admin communauté pour le serveur, admin réseau ou faction responsable pour une ligne), mêmes notifications, même journal d'audit. Ce qui en sort est signé du compte du site et du compte Discord, avec la mention « publié depuis Discord ».

### Connexion avec Discord

Un joueur peut lier son compte du site à son compte Discord (Paramètres > Compte Discord, avec son mot de passe), puis se connecter avec le bouton « Se connecter avec Discord ». Le site ne reçoit de Discord que l'identifiant et le pseudo (portée `identify`, plus `guilds.members.read` si la création de compte par Discord est active, voir plus bas), et ne garde aucun jeton Discord. Les comptes de l'équipe (admin, admin réseau, admin économie, admin communauté, admin Discord) peuvent lier Discord mais se connectent toujours avec leur mot de passe. Si un joueur perd son compte Discord, un admin le délie depuis l'onglet Comptes et lui donne un nouveau mot de passe.

Pour l'activer :

1. Sur le portail, onglet **OAuth2** : ajoutez la redirection `https://cubecrusader.serveminecraft.net/auth/discord/callback` (le domaine du site, à l'identique), puis copiez le **Client ID** et le **Client Secret** (**Reset Secret**).
2. Dans `backend/app/config/.env` (ou `.env.prod`) :

   ```ini
   DISCORD_CLIENT_ID=identifiant-client
   DISCORD_CLIENT_SECRET=secret-client
   AIDE_SITE_URL=https://cubecrusader.serveminecraft.net
   ```

3. Relancez le backend.

### Créer un compte avec Discord

Un membre du serveur Discord de Cube Crusader peut créer son compte du site avec Discord, sans mot de passe : bouton « Créer un compte avec Discord » (page d'inscription) ou « Se connecter avec Discord » avec un compte Discord encore inconnu du site. Il choisit seulement son nom d'utilisateur. Le site vérifie l'appartenance au serveur `DISCORD_GUILD_ID` (dans `backend/app/config/.env` ou `.env.prod`) avec le jeton Discord du joueur lui-même : quand la création par Discord est active, la connexion demande en plus la portée `guilds.members.read`, que Discord affiche sur sa page d'autorisation. Le site ne lit que l'appartenance à ce serveur, et ne garde pas le jeton. Le backend n'a donc pas besoin du jeton du bot : `DISCORD_BOT_TOKEN` peut être retiré de sa configuration. Sans `DISCORD_GUILD_ID`, la création par Discord n'est pas proposée.

Un compte créé ainsi :

- se connecte uniquement avec Discord, et ne peut pas délier Discord ;
- peut définir un mot de passe dans Paramètres : Discord confirme alors que c'est bien le compte Discord lié (une session volée ne suffit pas) ;
- ne peut pas recevoir de rôle de l'équipe tant qu'il n'a pas de mot de passe ;
- si le compte Discord est perdu, un admin délie Discord et lui donne un mot de passe (Réinitialiser).

La création par Discord compte dans la même limite que l'inscription classique (5 comptes par adresse et par heure).

**HTTPS obligatoire** : si `AIDE_SITE_URL` ne commence pas par `https://`, le site n'affiche ni le bouton ni la liaison (le code renvoyé par Discord circulerait en clair). Seule exception, une adresse locale (`http://localhost:...` ou `http://127.0.0.1:...`) pour le développement, avec la redirection correspondante ajoutée sur le portail. Le serveur Vite ne transmet pas ces adresses au backend : testez sur le site servi par le backend (`npm run build`).

### Bon à savoir

- **Le jeton et le secret client sont des secrets** : qui les a parle au nom du bot ou de l'application. Ils ne sont jamais en base, ni affichés, ni écrits dans les journaux. En cas de fuite : **Reset Token** (ou **Reset Secret**) sur le portail, puis remplacez-le dans `backend/bot/.env` (le jeton) ou `backend/app/config/.env` (le secret client), et relancez le bot ou le backend.
- Le bot ne travaille que sur le serveur `DISCORD_GUILD_ID` : invité ailleurs, il en part.
- Les mentions sont désactivées : un `@everyone` dans une annonce ou une offre ne notifie personne.
- Un message refusé est réessayé avec un délai croissant (30 s, 1 min, 2 min... jusqu'à 1 h), puis abandonné après 8 essais, ou tout de suite si le salon n'existe plus ou si le bot n'a pas le droit d'y écrire. L'onglet Discord liste ces messages et permet de les renvoyer. Les messages publiés sont effacés de la file après 30 jours.
- Un seul bot à la fois : un second, lancé par erreur, s'arrête aussitôt (le site refuse un autre bot tant que le premier a donné signe de vie depuis moins de 3 minutes).
- **La clé du bot est un secret** au même titre que son jeton, mais elle ne sert que depuis la machine du site.
- Journal : `backend/logs/bot.log`.

## Sécurité

- HTTPS par Caddy avec Docker, et sous Windows en mode `AIDE_CADDY=1` (voir [HTTPS](#https)). En HTTP simple, mots de passe et jetons de session circulent en clair.
- Le backend envoie avec chaque page une politique de sécurité du contenu (CSP) stricte (`backend/app/core/csp.py`), quelle que soit l'installation : seuls le site, Google Fonts, `data:` et `blob:` sont autorisés, et les scripts en ligne du build par leur empreinte. Si une page est cassée, `CSP_MODE=report-only` (dans `backend/app/config/.env` ou l'environnement) fait seulement signaler les blocages dans la console du navigateur, `CSP_MODE=off` retire la politique. Les cartes archivées (`/maps`) n'en reçoivent pas.
- L'API interne du bot Discord (`/internal/...`) n'est jamais joignable d'Internet (voir [Bot Discord](#bot-discord)).
- Les mots de passe sont hachés ; les sessions utilisent des JWT signés avec `SECRET_KEY`.
- Seul un administrateur peut approuver une faction ou créer un compte administrateur (via le script en ligne de commande).
- Un scan CodeQL et Dependabot tournent sur le dépôt.

Pour signaler une faille, ouvrez une issue sans détails sensibles ou contactez directement le mainteneur.

## Contribuer

1. Créez une branche à partir de `main`.
2. Lancez les tests backend (voir [Tests](#tests)) et `npm run lint` (frontend) avant d'ouvrir une pull request. Le workflow `Tests` les relance sur chaque pull request, avec le typecheck et le build du frontend.
3. Respectez le [code de conduite](.github/CODE_OF_CONDUCT.md).

Rangement du frontend : un fichier va dans le dossier de son domaine (`factions`, `offers`, `currencies`, `transactions`, `admin`, `network`, `users`, `common`, `layout`). Deux fichiers de même nom mais de contenu différent gardent leur nom, c'est le dossier qui les distingue.

## Licence

Voir le fichier [LICENSE](LICENSE).
