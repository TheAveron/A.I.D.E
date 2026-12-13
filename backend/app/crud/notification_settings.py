"""Which notifications a user wants, and where: on the site, and as a private
message of the Discord bot (accounts linked to Discord).

Every kind of notification is listed here, with its label. Each one can be
switched on or off by the person it concerns, on the site and on Discord,
except the security notices: they always arrive on the site and never go
to Discord (a stolen Discord account must not learn of them).
"""

from dataclasses import dataclass
from typing import Iterable, Optional

from sqlalchemy.orm import Session

from ..core.permissions import Capability
from ..database import NotificationSetting


@dataclass(frozen=True)
class NotificationKind:
    kind: str
    label: str
    group: str
    # False: always shown on the site, never sent to Discord
    optional: bool = True
    # Set: only the holders of this capability receive it, and only they see
    # it in their settings
    capability: Optional[Capability] = None


GROUPS = ("Marché", "Faction", "Serveur", "Compte", "Sécurité", "Administration")

KINDS: tuple[NotificationKind, ...] = (
    NotificationKind("offer_accepted", "Une de vos offres est acceptée", "Marché"),
    NotificationKind("offer_expired", "Une de vos offres a expiré", "Marché"),
    NotificationKind(
        "offer_watch", "Une nouvelle offre correspond à une de vos alertes", "Marché"
    ),
    NotificationKind(
        "offer_cancelled", "Un administrateur annule une de vos offres", "Marché"
    ),
    NotificationKind(
        "transaction_cancelled", "Un administrateur annule une transaction", "Marché"
    ),
    NotificationKind(
        "currency", "Monnaies de votre faction (gestion des fonds)", "Marché"
    ),
    NotificationKind("join_request", "Demande d'adhésion à votre faction", "Faction"),
    NotificationKind(
        "join_accepted", "Votre demande d'adhésion est acceptée", "Faction"
    ),
    NotificationKind("join_refused", "Votre demande d'adhésion est refusée", "Faction"),
    NotificationKind("role_changed", "Votre rôle dans la faction change", "Faction"),
    NotificationKind("leadership", "Changement à la tête de la faction", "Faction"),
    NotificationKind("kicked", "Vous êtes retiré d'une faction", "Faction"),
    NotificationKind("faction_deleted", "Votre faction est supprimée", "Faction"),
    NotificationKind("faction_announcement", "Annonce de votre faction", "Faction"),
    NotificationKind(
        "followed_faction",
        "Annonce publique ou événement d'une faction que vous suivez",
        "Faction",
    ),
    NotificationKind(
        "faction_approval",
        "L'équipe approuve votre faction, ou retire son approbation",
        "Faction",
    ),
    NotificationKind("server_announcement", "Annonce du serveur", "Serveur"),
    NotificationKind(
        "event", "Nouvel événement (du serveur, ou de votre faction)", "Serveur"
    ),
    NotificationKind(
        "followed_line",
        "Perturbation, travaux ou fermeture sur une ligne ou une gare que vous "
        "suivez, puis retour à la normale",
        "Serveur",
    ),
    NotificationKind(
        "station_transferred",
        "Une gare est transférée à vous ou à votre faction, ou vous est retirée",
        "Serveur",
    ),
    NotificationKind(
        "address_code", "Réponse à une demande de code d'adresse", "Serveur"
    ),
    NotificationKind(
        "profile_cleared", "Un administrateur efface votre profil", "Compte"
    ),
    NotificationKind(
        "password_reset", "Mot de passe réinitialisé", "Sécurité", optional=False
    ),
    NotificationKind(
        "discord_account", "Liaison du compte Discord", "Sécurité", optional=False
    ),
    NotificationKind(
        "faction_pending",
        "Une nouvelle faction attend votre approbation",
        "Administration",
        capability=Capability.APPROVE_FACTIONS,
    ),
)

BY_KIND = {k.kind: k for k in KINDS}


def _row(db: Session, user_id: int, kind: str) -> Optional[NotificationSetting]:
    return db.get(NotificationSetting, (user_id, kind))


def wants_on_site(db: Session, user_id: int, kind: str) -> bool:
    known = BY_KIND.get(kind)
    if known is not None and not known.optional:
        return True
    row = _row(db, user_id, kind)
    return row is None or bool(row.site)


def wants_on_discord(db: Session, user_id: int, kind: str) -> bool:
    known = BY_KIND.get(kind)
    if known is None or not known.optional:
        return False
    row = _row(db, user_id, kind)
    return row is not None and bool(row.discord)


def settings_of(
    db: Session, user_id: int, held: Iterable[Capability] = ()
) -> list[dict]:
    """Every kind this user may get (`held`: their capabilities), with where
    they get it."""
    held = frozenset(held)
    rows = {
        r.kind: r
        for r in db.query(NotificationSetting).filter(
            NotificationSetting.user_id == user_id
        )
    }
    out = []
    for k in KINDS:
        if k.capability is not None and k.capability not in held:
            continue
        row = rows.get(k.kind)
        out.append(
            {
                "kind": k.kind,
                "label": k.label,
                "group": k.group,
                "optional": k.optional,
                "site": True if not k.optional else (row is None or row.site),
                "discord": False if not k.optional else bool(row and row.discord),
            }
        )
    return out


def change(
    db: Session,
    user_id: int,
    kind: str,
    site: Optional[bool] = None,
    discord: Optional[bool] = None,
) -> NotificationSetting:
    """Switch a kind on or off, on the site and/or on Discord (the caller
    checks that the kind exists and may be changed; it commits)."""
    row = _row(db, user_id, kind)
    if row is None:
        row = NotificationSetting(user_id=user_id, kind=kind, site=True, discord=False)
        db.add(row)
    if site is not None:
        row.site = site
    if discord is not None:
        row.discord = discord
    return row
