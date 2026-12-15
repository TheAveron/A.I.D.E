---
name: feature-backend
description: Liste de contrôle pour ajouter une fonctionnalité au backend d'A.I.D.E (modèle, migration, schéma, crud, routeur, include_router, tests, capacités et journal pour une action d'équipe, pages légales). À utiliser une fois la fonctionnalité discutée et validée avec l'utilisateur, avant d'écrire le code.
argument-hint: "[sujet]"
---

# Fonctionnalité backend

Sujet : `$ARGUMENTS`. **Discutée et validée avec l'utilisateur d'abord** (règle du projet) ; une issue existe ou est créée (`/issue`).

Suis l'ordre, en cochant au fur et à mesure (`backend/` est la racine des chemins) :

1. **Modèle** `app/database/models/<table>.py` (SQLAlchemy 2, un fichier par table), exporté comme les autres par `app/database/models/__init__.py` et `app/database/__init__.py`. Argent en `float`.
2. **Migration** : skill `/migration`.
3. **Schémas** Pydantic `app/schemas/<sujet>.py` : entrée et sortie séparées, bornes sur les champs libres (longueurs, valeurs), comme `tests/test_input_bounds.py` l'attend.
4. **Logique** `app/crud/<sujet>.py` : tous les contrôles ici, pour que l'API et les commandes Discord les partagent.
   - Action de l'équipe → une **capacité** dans `core/permissions.py` (catégorie de `CATEGORIES`), vérifiée par `can`/`require`, jamais un rôle ; mets à jour la matrice de `tests/test_permissions.py`.
   - Action d'un membre de l'équipe sur ce qui appartient à un autre joueur → **journal** `crud/audit.py` (action déclarée dans `AUDIT_SCOPES`).
   - Faction : rien d'économique avant son approbation.
   - Fichier envoyé par un joueur : nom aléatoire, vérification par le contenu (modèle : `crud/schematic.py`).
5. **Routeur** `app/api/<sujet>.py` + `app.include_router(...)` dans `main.py`. L'adresse d'API ne doit pas être celle d'une page du site (pages en français, API en anglais). Les `detail` d'erreur sont en anglais (affichés tels quels).
6. **Tests** `tests/test_<sujet>.py` : fixtures `env`/`tenv` de `conftest.py`, fixture dérivée pour ajouter le routeur. `r = env.client.post(...)` puis `assert r.status_code == ...` (jamais d'appel dans un `assert`). Cas couverts : succès, refus (droits, faction non approuvée), entrées hors bornes.
7. **Données personnelles** nouvelles → `/confidentialite` et `/mentions-legales` (`frontend/src/app/pages/legal/`).
8. **Frontend**, si la fonctionnalité a une interface : type (`app/types/`), hook (`app/hooks/<section>/`), page, ligne dans `routes.ts` et `utils/navigation.ts` ; puis le sous-agent `ui-checker`.
9. `scripts/dev/check.sh`, puis `/pr`.
