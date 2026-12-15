# A.I.D.E backend — notes pour Claude

Chargé quand Claude travaille dans `backend/`, en plus du `CLAUDE.md` de la racine (règles, carte, vérifications). Chemins relatifs à `backend/`.

## Pièges

- **Tests** : fixtures communes dans `tests/conftest.py`, sans import : `env` (`env.client`, `env.h("alice")` pour les en-têtes, `PW_HASH` via `from conftest import PW_HASH`) et `tenv` (env + trains, lignes, gares). Ajouter les routeurs nécessaires dans une fixture dérivée (exemples : `nenv` de `test_line_notices.py`, `senv` de `test_schematics.py`).
- **CodeQL** refuse les effets de bord dans un `assert` : `r = client.put(...)` puis `assert r.status_code == 200` (un hook le bloque).
- gzip dans les tests : `gzip.compress(data, mtime=0)`.
- Migrations : skill `/migration` ; `down_revision` = la précédente, numéro au-dessus de `origin/main` à jour (plusieurs PR en parallèle) : le hook `check_migration.py` le vérifie avec la tête unique après chaque écriture.
- **Rôles globaux** = catégories de l'équipe (`admin` = root, a toutes les capacités ; `money_admin` Économie, `train_admin` Réseau, `community_admin` Communauté, `discord_admin` Discord) → **capacités** (`core/permissions.py`, matrice figée par `tests/test_permissions.py`) : le code vérifie une capacité (`can`, `require`), jamais un rôle ; le frontend lit `capabilities` de `/users/me` (`utils/permissions.ts`). Nouvelle action d'équipe → capacité dans une catégorie (`CATEGORIES`), action du journal dans `AUDIT_SCOPES`. Action d'un membre de l'équipe sur ce qui appartient à un autre joueur → journal (`crud/audit.py`).
- Noms de documents passés par `normalize()` (minuscules, sans accents, chiffres ni ponctuation, `_` gardé).
- Fichiers envoyés par les joueurs : stockage sous un nom aléatoire, vérification par le contenu (`core/nbt.py`, `crud/schematic.py`).
- Commande Discord : la logique va dans `app/discord_commands.py` en réutilisant les fonctions de l'API (mêmes contrôles, notifications, journal) ; le bot ne fait qu'afficher.
- Nouvelle donnée personnelle collectée → mettre à jour les pages `/confidentialite` et `/mentions-legales` (`frontend/src/app/pages/legal/`).
