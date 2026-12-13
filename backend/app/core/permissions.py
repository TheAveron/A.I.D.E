"""Who may do what, server-wide: every staff check goes through here.

A server-wide role (`user_global_roles`) grants *capabilities*, and the code
only ever asks for a capability ("may this user moderate the market?"), never
for a role. The roles are the staff's categories (`CATEGORIES`): Accounts and
roles (`admin`, root: every capability), Economy, Network, Community and
Discord. Changing what a role allows is a change of `CATEGORIES` alone, and
the matrix is frozen by tests/test_permissions.py.

What comes from a faction role (manage_trains, manage_funds...) is not here:
see misc.check_faction_permission.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Query, Session

from ..database import GlobalRole, GlobalRoleName, User
from .security import get_current_user


class Capability(str, Enum):
    """Something a member of the staff may do."""

    # Accounts: search them, reset passwords, unlink Discord, take somebody
    # out of their faction, read an account's state
    MANAGE_ACCOUNTS = "manage_accounts"
    # Hand out and take back the server-wide roles
    MANAGE_ROLES = "manage_roles"
    # Delete any faction
    DELETE_FACTIONS = "delete_factions"
    # The key the Discord bot calls the API with
    MANAGE_BOT_KEY = "manage_bot_key"
    # The whole audit trail (the others see the part of their capabilities)
    VIEW_FULL_AUDIT = "view_full_audit"

    # Approve factions (and hear about new ones), read a faction's state
    APPROVE_FACTIONS = "approve_factions"
    # Every offer (private ones too) and transaction, and cancel them
    MODERATE_MARKET = "moderate_market"
    # Run every currency as if one's faction issued it
    MANAGE_CURRENCIES = "manage_currencies"

    # Every train, line and station
    MANAGE_NETWORK = "manage_network"
    # The package address registry
    MANAGE_ADDRESS_CODES = "manage_address_codes"
    # Say a schematic complies with the railway standards
    REVIEW_SCHEMATICS = "review_schematics"

    # Server announcements and events, and those of every faction
    MANAGE_ANNOUNCEMENTS = "manage_announcements"
    # Every territory and marker, the spawn, drawing for any faction
    MANAGE_MAP = "manage_map"
    # Change, delete, hide or show again any schematic
    MODERATE_SCHEMATICS = "moderate_schematics"
    # Clear a profile, remove a faction's emblem
    MODERATE_PROFILES = "moderate_profiles"

    # The channels the site posts to, the bot's health
    MANAGE_DISCORD = "manage_discord"


C = Capability


@dataclass(frozen=True)
class Category:
    """A part of the staff's work, held through one server-wide role."""

    role: str
    label: str
    # What the role allows, in a sentence for the role screen
    description: str
    capabilities: frozenset[Capability]


# The staff's work, by category. The admin is root: they hold every
# capability, the others hold the capabilities of their category.
CATEGORIES: tuple[Category, ...] = (
    Category(
        GlobalRoleName.ADMIN.value,
        "Comptes et rôles",
        "Accès complet : comptes, rôles de l'équipe, suppression de factions, "
        "clé du bot, tout le journal, et tout ce que permettent les autres "
        "catégories.",
        frozenset(
            {
                C.MANAGE_ACCOUNTS,
                C.MANAGE_ROLES,
                C.DELETE_FACTIONS,
                C.MANAGE_BOT_KEY,
                C.VIEW_FULL_AUDIT,
            }
        ),
    ),
    Category(
        GlobalRoleName.MONEY_ADMIN.value,
        "Économie",
        "Monnaies, modération des offres et des transactions, approbation "
        "des factions.",
        frozenset({C.APPROVE_FACTIONS, C.MODERATE_MARKET, C.MANAGE_CURRENCIES}),
    ),
    Category(
        GlobalRoleName.TRAIN_ADMIN.value,
        "Réseau",
        "Trains, lignes, gares et perturbations de tout le monde, codes "
        "d'adresse, conformité des schematics aux normes ferroviaires.",
        frozenset({C.MANAGE_NETWORK, C.MANAGE_ADDRESS_CODES, C.REVIEW_SCHEMATICS}),
    ),
    Category(
        GlobalRoleName.COMMUNITY_ADMIN.value,
        "Communauté",
        "Annonces et événements du serveur (et ceux des factions), calques de "
        "la carte, modération des schematics, des profils et des emblèmes.",
        frozenset(
            {
                C.MANAGE_ANNOUNCEMENTS,
                C.MANAGE_MAP,
                C.MODERATE_SCHEMATICS,
                C.MODERATE_PROFILES,
            }
        ),
    ),
    Category(
        GlobalRoleName.DISCORD_ADMIN.value,
        "Discord",
        "Salons où le site publie, état du bot, messages en échec.",
        frozenset({C.MANAGE_DISCORD}),
    ),
)

ROOT_ROLE = GlobalRoleName.ADMIN.value

# What each server-wide role allows.
ROLE_CAPABILITIES: dict[str, frozenset[Capability]] = {
    category.role: (
        frozenset(Capability) if category.role == ROOT_ROLE else category.capabilities
    )
    for category in CATEGORIES
}


def role_label(role: str) -> str:
    """The category a role stands for, as the team calls it."""
    for category in CATEGORIES:
        if category.role == role:
            return category.label
    return role


def capabilities_of(user: Optional[User]) -> frozenset[Capability]:
    """Everything `user`'s server-wide roles allow (nothing for nobody)."""
    if user is None:
        return frozenset()
    held: set[Capability] = set()
    for grant in user.global_roles:
        held |= ROLE_CAPABILITIES.get(grant.role, frozenset())
    return frozenset(held)


def can(user: Optional[User], capability: Capability) -> bool:
    return capability in capabilities_of(user)


def is_staff(user: Optional[User]) -> bool:
    """Whether `user` holds any server-wide role at all (a team account:
    it logs in with a password only, never with Discord)."""
    return user is not None and bool(user.global_roles)


def roles_granting(capability: Capability) -> list[str]:
    return sorted(
        role for role, caps in ROLE_CAPABILITIES.items() if capability in caps
    )


def holders(db: Session, capability: Capability) -> Query:
    """A query of the ids of the users who hold `capability`."""
    return (
        db.query(GlobalRole.user_id)
        .filter(GlobalRole.role.in_(roles_granting(capability)))
        .distinct()
    )


def require(*capabilities: Capability):
    """Dependency factory: the caller must hold at least one of `capabilities`
    (any capability at all when none is named)."""

    def dependency(current_user: User = Depends(get_current_user)) -> User:
        held = capabilities_of(current_user)
        if not (held & set(capabilities) if capabilities else held):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You lack the server-wide role for this action",
            )
        return current_user

    return dependency
