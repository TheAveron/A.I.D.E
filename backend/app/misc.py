from enum import Enum
from typing import Optional

from fastapi import Depends, HTTPException, status

from .database.models.global_role import GlobalRoleName  # noqa: F401
from .database.models.user import User


class OfferType(str, Enum):
    """Type of offer: buy or sell."""

    BUY = "BUY"
    SELL = "SELL"


class OfferStatus(str, Enum):
    """Status of the offer."""

    OPEN = "OPEN"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


class OfferAction(str, Enum):
    """Possible actions recorded in the offer history."""

    CREATED = "CREATED"
    UPDATED = "UPDATED"
    ACCEPTED = "ACCEPTED"
    CANCELLED = "CANCELLED"


class JoinRequestStatus(str, Enum):
    """Life of a request to join a faction."""

    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REFUSED = "REFUSED"
    CANCELLED = "CANCELLED"  # withdrawn by the applicant, or no longer possible


class CurrencyLinkKind(str, Enum):
    """Who asks for a faction to use a currency."""

    REQUEST = "REQUEST"  # the faction asks; an issuer accepts
    INVITATION = "INVITATION"  # an issuer proposes; the faction accepts


class TrainAction(str, Enum):
    """What a train's history records."""

    CREATED = "CREATED"
    UPDATED = "UPDATED"  # a change of line, service, name or owner
    RETIRED = "RETIRED"
    RESTORED = "RESTORED"  # back in service after a retirement


class LineStatus(str, Enum):
    """How a line is running, from best to worst."""

    NORMAL = "NORMAL"
    DISRUPTED = "DISRUPTED"
    WORKS = "WORKS"
    CLOSED = "CLOSED"


class StationDimension(str, Enum):
    """The world a station is built in."""

    OVERWORLD = "overworld"
    NETHER = "nether"
    END = "end"


class TrainService(str, Enum):
    """What a train does; the maintenance line Z has none."""

    OMNIBUS = "O"  # stops at every station of the line
    EXPRESS = "E"  # stops at the two ends of the line only
    FREIGHT = "F"
    LIQUID = "L"


# The roles every faction is created with, recognized by their name: the
# leader's can't be changed, the member's (the role new members get) can't be
# renamed or deleted, and nobody else may take these two names (api/role.py).
LEADER_ROLE_NAME = "Chef"
DEPUTY_ROLE_NAME = "Chef Adjoint"
MEMBER_ROLE_NAME = "Membre"


# The maps of the current server, Age of Steam (folders of documents/maps):
# the only ones whose territories and markers may change. Every other map is
# an archive of a former server, frozen. Same list as CURRENT_MAP_VARIANTS in
# frontend/src/app/utils/maps.ts.
CURRENT_MAPS = frozenset({"OAOS_zoom", "NAOS_zoom", "EAOS_zoom"})


class MarkerKind(str, Enum):
    """What a point of interest on the map is (picks its icon and legend)."""

    CITY = "city"  # a town or a project
    STATION = "station"
    TRIAL_CHAMBER = "trial_chamber"
    VILLAGE = "village"
    OCEAN_MONUMENT = "ocean_monument"
    ANCIENT_CITY = "ancient_city"
    STRONGHOLD = "stronghold"
    NETHER_BASTION = "nether_bastion"
    NETHER_FORTRESS = "nether_fortress"
    END_CITY = "end_city"
    WOODLAND_MANSION = "woodland_mansion"
    SPAWN = "spawn"
    GENERIC = "generic"  # a plain dot


# Generated structures: their loot is either still there or already taken,
# which the map tells with the `explored` flag.
STRUCTURE_KINDS = frozenset(
    {
        MarkerKind.TRIAL_CHAMBER.value,
        MarkerKind.VILLAGE.value,
        MarkerKind.OCEAN_MONUMENT.value,
        MarkerKind.ANCIENT_CITY.value,
        MarkerKind.STRONGHOLD.value,
        MarkerKind.NETHER_BASTION.value,
        MarkerKind.NETHER_FORTRESS.value,
        MarkerKind.END_CITY.value,
        MarkerKind.WOODLAND_MANSION.value,
    }
)


class FactionPermission(str, Enum):
    """Possible permissions for faction members"""

    ACCEPT_OFFERS = "accept_offers"
    CREATE_OFFERS = "create_offers"
    MANAGE_FUNDS = "manage_funds"
    HANDLE_MEMBERS = "handle_members"
    MANAGE_ROLES = "manage_roles"
    MANAGE_DOCS = "manage_docs"
    MANAGE_TRAINS = "manage_trains"
    MANAGE_TERRITORY = "manage_territory"
    MANAGE_ANNOUNCEMENTS = "manage_announcements"
    VIEW_TRANSACTIONS = "view_transactions"


def check_faction_permission(
    user: User,
    permission: FactionPermission,
    target_faction_id: Optional[int] = None,
) -> None:
    """Raise 403 unless `user` holds `permission` in their own faction.

    When `target_faction_id` is given, also raise 403 if it isn't the
    user's own faction - this is what prevents a user with e.g.
    `manage_roles` in Faction A from editing Faction B's roles, just
    because they happen to know (or guess) Faction B's id. Every
    endpoint that acts on a specific faction's resource (a role, a
    currency, the faction itself) should pass its resolved faction_id
    here.
    """
    if not user.faction_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="You are not in a faction"
        )

    role = user.role
    if not role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You have no role in your faction",
        )

    # A role only counts inside its own faction: a role_id pointing at
    # another faction's role (left over from older, unchecked updates) must
    # never grant anything here.
    if role.faction_id != user.faction_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your role does not belong to your faction",
        )

    if not role.has_permission(permission.value):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You lack permission for this action",
        )

    if target_faction_id is not None and user.faction_id != target_faction_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only manage your own faction's resources",
        )


FACTION_NOT_APPROVED = "This faction is awaiting approval by the server staff"


def check_faction_approved(faction) -> None:
    """Raise 403 unless `faction` is approved by the server staff.

    Until then (or once the staff withdraws its approval) a faction runs
    itself - members, roles, documents, internal announcements - but does
    not act on what other players see or use: no currency, no market, no
    territory, no Discord channel, no trains or lines.
    """
    if faction is None or not faction.is_approved:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=FACTION_NOT_APPROVED
        )


def require_faction_permission(permission: FactionPermission):
    """FastAPI dependency factory for the common case where the target
    faction id is directly a `faction_id` path parameter on the route.

    Usage:
        @router.post("/faction/{faction_id}/create")
        def create_role(
            faction_id: int,
            ...,
            current_user: User = Depends(require_faction_permission(FactionPermission.MANAGE_ROLES)),
        ):
            ...

    For routes where the target faction can only be known after looking
    up the resource (e.g. a role_id or a currency_name), this factory
    doesn't apply - call check_faction_permission(...) directly in the
    route body instead, once the resource (and its faction_id) has been
    fetched.
    """

    # Deferred import: app.misc is imported very early (e.g. by
    # database/models/offer.py for OfferType/OfferStatus), and
    # app.core.security imports app.database, which imports the models
    # package, which imports app.misc again - a top-of-file import here
    # would be a circular import. By the time route modules call this
    # factory, app.core and app.database are already fully loaded, so a
    # local import here is safe.
    from .core.security import get_current_user

    def dependency(
        faction_id: int,
        current_user: User = Depends(get_current_user),
    ) -> User:
        check_faction_permission(current_user, permission, target_faction_id=faction_id)
        return current_user

    return dependency


def is_faction_announcer(user: User, faction_id: int) -> bool:
    """Whether the user's role in this faction lets them write its announcements."""
    role = user.role
    if not role or user.faction_id != faction_id or role.faction_id != faction_id:
        return False
    return role.name == LEADER_ROLE_NAME or role.has_permission(
        FactionPermission.MANAGE_ANNOUNCEMENTS.value
    )
