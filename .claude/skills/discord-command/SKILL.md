---
name: discord-command
description: Ajoute ou modifie une commande slash ou un bouton du bot Discord d'A.I.D.E en respectant l'architecture (logique dans app/discord_commands.py qui réutilise l'API, bot sans accès base qui ne fait qu'afficher, page d'aide). À utiliser pour tout travail sur les commandes du bot.
argument-hint: "[nom de la commande]"
---

# Commande Discord

Commande : `$ARGUMENTS`. Discutée et validée avec l'utilisateur d'abord.

Le bot (`backend/bot/`, `python -m bot`) n'a **aucun accès à la base** : tout passe par l'API du site (`bot/api.py`), routes internes `POST /internal/bot/commands/<nom>` (`app/api/bot_internal.py`).

1. **Logique** dans `backend/app/discord_commands.py` : une fonction `(db, site_url, ...)` qui renvoie une `Reply`, ajoutée au dictionnaire `COMMANDS`. Elle **réutilise les fonctions de `app/crud/`** (mêmes contrôles, notifications et journal que le site), sans dupliquer de règle. L'utilisateur Discord est retrouvé par `linked_user` ; refus lisibles par `_refusal`.
2. **Autocomplétion** : une fonction `<sujet>_choices(db, typed)` dans `COMMANDS`, sur le modèle de `line_choices`.
3. **Affichage** côté bot (`bot/slash.py`, `bot/embeds.py`) : déclaration de la commande, appel de l'API, mise en forme de la `Reply`. Aucune règle métier ici.
4. **Aide** : la commande apparaît dans sa page de `/aide` (`bot/help_pages.py`).
5. **Textes** vus par les joueurs en français ; code et `detail` d'erreur en anglais.
6. **Tests** : `tests/test_bot_commands.py` ou `tests/test_bot_<sujet>.py` pour la logique (via `LocalApi` de `conftest.py`, qui passe par les routes internes avec la clé du bot), et le cas « site injoignable » si la commande en dépend.
7. `scripts/dev/check.sh`, puis `/pr`.
