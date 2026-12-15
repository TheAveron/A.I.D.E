---
name: migration
description: Ajoute une migration Alembic à A.I.D.E (backend/alembic/versions/00NN_nom.py) avec le bon numéro sur main à jour, une seule tête et ses tests. À utiliser dès qu'un modèle SQLAlchemy change ou qu'une donnée doit être transformée en base.
argument-hint: "[nom_court en anglais]"
---

# Nouvelle migration

Nom demandé : `$ARGUMENTS` (si vide, choisis un nom court en anglais, `snake_case`, qui dit ce que la migration fait).

## 1. Partir de main à jour

```bash
git fetch origin main
git ls-tree --name-only origin/main backend/alembic/versions/ | sort | tail -1
ls backend/alembic/versions | sort | tail -2
```

Le numéro est **le plus haut de `origin/main` plus un**, sur 4 chiffres. Si la branche locale a déjà une migration plus haute que `origin/main` (une autre PR non fusionnée), ne la prends pas comme base : demande d'abord à l'utilisateur dans quel ordre fusionner.

## 2. Écrire le fichier

`backend/alembic/versions/00NN_<nom>.py`, sur le modèle de la dernière migration :

```python
"""<what it does, in English, one line>

Revision ID: 00NN
Revises: 00NN-1
Create Date: <YYYY-MM-DD HH:MM:SS>.000000

<Why, and what happens to the existing rows, in a few lines.>
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "00NN"
down_revision: Union[str, Sequence[str], None] = "00NN-1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    ...


def downgrade() -> None:
    ...
```

- `revision` = le numéro du fichier, `down_revision` = le précédent : le hook `check_migration.py` le vérifie après chaque écriture, ainsi que la tête unique et le numéro par rapport à `origin/main`.
- Le modèle SQLAlchemy (`app/database/models/`) change dans la même PR, et la migration fait exactement la même chose que lui (types, `nullable`, `server_default`, index, contraintes nommées).
- Données existantes : une colonne `NOT NULL` ajoutée a un `server_default` ou est remplie avant la contrainte. Dis dans le docstring ce que deviennent les lignes déjà en base.
- `downgrade()` défait `upgrade()`. S'il ne peut pas le faire sans perte, il le dit en commentaire.
- **L'argent reste en `float`** : pas de `Numeric` ou de `Decimal` sans accord.

## 3. Vérifier

```bash
scripts/dev/check.sh --quick
```

Il lance `test_migrations.py` (tête unique) et `test_models.py`, en plus des tests liés aux modèles touchés. Ajoute un test si la migration transforme des données.

## 4. Dans la PR

- La description dit en une phrase ce que la migration fait aux données : elle servira aux notes de release (section *Deployment notes*, migration lancée par `scripts/deploy.sh`).
- Si une autre PR ouverte ajoute aussi une migration, signale-le : la seconde fusionnée devra être renumérotée.
