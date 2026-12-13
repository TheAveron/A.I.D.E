import logging
from typing import Annotated

from fastapi import (APIRouter, Depends, File, HTTPException, Query, Response,
                     UploadFile, status)
from sqlalchemy.orm import Session

from ..core import get_current_user, permissions
from ..core.permissions import Capability
from ..crud import audit
from ..crud import faction as faction_crud
from ..crud import faction_emblem as emblem_crud
from ..crud import faction_event
from ..crud import faction_role as faction_role_crud
from ..crud import normalize
from ..crud.faction_event import FactionEventKind
from ..crud.notification import members_with_permission, notify, notify_many
from ..database import FactionEvent, User, get_db
from ..misc import (DEPUTY_ROLE_NAME, LEADER_ROLE_NAME, FactionPermission,
                    check_faction_permission)
from ..schemas import (FactionApprovalOut, FactionCreate, FactionEventOut,
                       FactionOut, FactionUpdate, LeadershipTransfer)
from .documentation import archive_faction_folder, move_faction_folder

logger = logging.getLogger("aide")

NO_FACTION_NAME = "Sans Faction"

router = APIRouter(
    prefix="/factions",
    tags=["Factions"],
)


def _check_name_usable(
    db: Session, name: str, exclude_faction_id: int | None = None
) -> None:
    """Reject names that can't get their own documents folder."""
    if not normalize(name):
        raise HTTPException(
            status_code=400, detail="Faction name must contain at least one letter"
        )
    if faction_crud.normalized_name_taken(db, name, exclude_faction_id):
        raise HTTPException(
            status_code=409, detail="A faction with a similar name already exists"
        )


def _is_leader_of(user: User, faction) -> bool:
    """Being "Chef" of another faction gives no right on this one."""
    role = user.role
    return (
        user.faction_id == faction.faction_id
        and role is not None
        and role.faction_id == faction.faction_id
        and role.name == LEADER_ROLE_NAME
    )


@router.post("/create", response_model=FactionOut, status_code=status.HTTP_201_CREATED)
def create_faction(
    faction_data: FactionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FactionOut:
    """
    Create a new faction.

    Parameters:
    - faction: Faction data including name

    Returns:
    - FactionOut: Created faction data

    Raises:
    - 409: Faction already exists
    - 422: Invalid faction data
    """
    user_faction = (
        faction_crud.get_faction_by_user_id(db, user.user_id) if user else None
    )

    if user_faction and user_faction.name != "Sans Faction":
        raise HTTPException(status_code=400, detail="User already belongs to a faction")

    if faction_crud.get_faction_by_name(db, faction_data.name):
        raise HTTPException(status_code=409, detail="Faction name already exists")

    _check_name_usable(db, faction_data.name)

    faction = faction_crud.create_faction(db, faction_data, user.user_id)
    faction_event.record(
        db, faction.faction_id, FactionEventKind.FACTION_CREATED, actor=user
    )
    # A new faction waits for the staff's approval before it may act on the
    # economy: whoever approves factions hears of it at once.
    approvers = permissions.holders(db, Capability.APPROVE_FACTIONS)
    notify_many(
        db,
        [user_id for (user_id,) in approvers],
        "faction_pending",
        f"Nouvelle faction à approuver : {faction.name}",
        "/admin?onglet=factions",
    )
    db.commit()
    db.refresh(faction)
    return faction


@router.get("/list", response_model=list[FactionOut], status_code=status.HTTP_200_OK)
def list_factions(
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    db: Session = Depends(get_db),
):
    return faction_crud.list_factions(db, skip=skip, limit=limit)


@router.get("/member_counts", response_model=dict[int, int])
def member_counts(db: Session = Depends(get_db)) -> dict[int, int]:
    """Members per faction, in one query (the list page used one request each)."""
    return faction_crud.count_members(db)


@router.get(
    "/detail/{faction_id}", response_model=FactionOut, status_code=status.HTTP_200_OK
)
def get_faction(faction_id: int, db: Session = Depends(get_db)):
    faction = faction_crud.get_faction(db, faction_id)
    if not faction:
        raise HTTPException(status_code=404, detail="Faction not found")
    return faction


@router.get("/{faction_id}/approval", response_model=FactionApprovalOut)
def faction_approval(
    faction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FactionApprovalOut:
    """Where the faction stands with the staff, and why it lost its approval
    (members and admins only)."""
    faction = faction_crud.get_faction(db, faction_id)
    if not faction:
        raise HTTPException(status_code=404, detail="Faction not found")
    if current_user.faction_id != faction_id and not permissions.can(
        current_user, Capability.APPROVE_FACTIONS
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the faction's members can read its approval",
        )
    last = (
        db.query(FactionEvent)
        .filter(
            FactionEvent.faction_id == faction_id,
            FactionEvent.kind.in_(
                (
                    FactionEventKind.FACTION_APPROVED.value,
                    FactionEventKind.FACTION_UNAPPROVED.value,
                )
            ),
        )
        .order_by(FactionEvent.event_id.desc())
        .first()
    )
    if faction.is_approved:
        return FactionApprovalOut(
            state="approved", since=last.created_at if last else None
        )
    if last is not None and last.kind == FactionEventKind.FACTION_UNAPPROVED.value:
        return FactionApprovalOut(
            state="suspended", note=last.detail, since=last.created_at
        )
    return FactionApprovalOut(state="pending", since=faction.created_at)


@router.get("/{faction_id}/activity", response_model=list[FactionEventOut])
def faction_activity(
    faction_id: int,
    before: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=faction_event.MAX_PAGE)] = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list:
    """What happened in the caller's own faction, newest first.

    Members only. Join requests are only listed for the members who handle
    members. Page with `before` = the event_id of the last event received.
    """
    if current_user.faction_id != faction_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the faction's members can read its activity",
        )
    role = current_user.role
    handles_members = bool(
        role is not None
        and role.faction_id == faction_id
        and role.has_permission(FactionPermission.HANDLE_MEMBERS.value)
    )
    return faction_event.list_events(
        db, faction_id, include_restricted=handles_members, before=before, limit=limit
    )


@router.put(
    "/update/{faction_id}",
    response_model=FactionOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def update_faction(
    faction_id: int,
    faction_update: FactionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    faction = faction_crud.get_faction(db, faction_id)
    if not faction:
        raise HTTPException(status_code=404, detail="Faction not found")

    # Which fields the client actually sent (as opposed to left unset) -
    # mirrors the exclude_unset=True logic used in update_faction_validation.
    provided_fields = faction_update.model_dump(exclude_unset=True)

    # is_approved is the server's own "this faction is legitimate" stamp:
    # it must only ever be set by a real admin, never by a faction's own
    # leadership (manage_roles is a faction-internal permission, not a
    # staff one).
    if (
        "is_approved" in provided_fields or "approval_note" in provided_fields
    ) and not permissions.can(current_user, Capability.APPROVE_FACTIONS):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a server admin can approve or unapprove a faction",
        )

    # Any other field (name, description, ...) still goes through the
    # normal faction-scoped permission check.
    staff_fields = ("is_approved", "approval_note")
    other_fields = {k: v for k, v in provided_fields.items() if k not in staff_fields}
    if other_fields:
        check_faction_permission(
            current_user,
            FactionPermission.MANAGE_ROLES,
            target_faction_id=faction.faction_id,
        )

    new_name = provided_fields.get("name")
    if new_name is not None and new_name != faction.name:
        _check_name_usable(db, new_name, exclude_faction_id=faction.faction_id)

    old_name = faction.name
    approval_before = bool(faction.is_approved)
    description_before = faction.description
    admission_before = bool(faction.requires_approval)
    # The documents folder is named after the faction: it moves with it, and goes back if the database refuses the rename.
    moved = (
        new_name is not None
        and new_name != old_name
        and move_faction_folder(old_name, new_name)
    )
    approval_note = (faction_update.approval_note or "").strip() or None
    try:
        updated_faction = faction_crud.update_faction_validation(
            db, faction, faction_update
        )
    except Exception as e:
        if moved:
            move_faction_folder(new_name, old_name)
        if isinstance(e, ValueError):
            raise HTTPException(status_code=400, detail=str(e))
        raise
    _record_settings_changes(
        db,
        updated_faction,
        current_user,
        old_name=old_name,
        description_before=description_before,
        admission_before=admission_before,
        approval_before=approval_before,
        approval_note=approval_note,
    )
    if bool(updated_faction.is_approved) != approval_before:
        _notify_approval(db, updated_faction, approval_note)
        audit.record(
            db,
            current_user,
            (
                audit.AuditAction.FACTION_APPROVED
                if updated_faction.is_approved
                else audit.AuditAction.FACTION_UNAPPROVED
            ),
            "faction",
            updated_faction.faction_id,
            updated_faction.name,
            None if updated_faction.is_approved else approval_note,
        )
    db.commit()
    db.refresh(updated_faction)
    return updated_faction


def _record_settings_changes(
    db: Session,
    faction,
    actor: User,
    old_name: str,
    description_before: str | None,
    admission_before: bool,
    approval_before: bool,
    approval_note: str | None = None,
) -> None:
    """Put what an update changed in the faction's activity feed."""
    fid = faction.faction_id
    if faction.name != old_name:
        faction_event.record(
            db,
            fid,
            FactionEventKind.FACTION_RENAMED,
            actor=actor,
            target_name=faction.name,
            detail=old_name,
        )
    if faction.description != description_before:
        faction_event.record(
            db, fid, FactionEventKind.FACTION_DESCRIPTION_CHANGED, actor=actor
        )
    if bool(faction.requires_approval) != admission_before:
        faction_event.record(
            db,
            fid,
            FactionEventKind.FACTION_ADMISSION_CHANGED,
            actor=actor,
            detail="on_request" if faction.requires_approval else "open",
        )
    if bool(faction.is_approved) != approval_before:
        # Given by the staff: the feed names no administrator.
        faction_event.record(
            db,
            fid,
            (
                FactionEventKind.FACTION_APPROVED
                if faction.is_approved
                else FactionEventKind.FACTION_UNAPPROVED
            ),
            detail=None if faction.is_approved else approval_note,
        )


def _notify_approval(db: Session, faction, note: str | None) -> None:
    """Tell the faction's leadership (manage_roles) that the staff approved
    it, or withdrew its approval."""
    if faction.is_approved:
        message = (
            f"{faction.name} est approuvée par l'équipe : monnaie, marché, "
            "carte, Discord et trains sont débloqués"
        )
    else:
        message = f"L'équipe a retiré l'approbation de {faction.name}" + (
            f" : {note}" if note else ""
        )
    notify_many(
        db,
        members_with_permission(db, faction.faction_id, FactionPermission.MANAGE_ROLES),
        "faction_approval",
        message,
        f"/faction/{faction.faction_id}",
    )


@router.post("/transfer/{faction_id}", response_model=FactionOut)
def transfer_leadership(
    faction_id: int,
    body: LeadershipTransfer,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The leader hands the faction over to another of its members.

    The new leader gets the "Chef" role; the former one becomes "Chef Adjoint"
    (or, if the faction has no such role any more, its most powerful other
    role), so the faction always has exactly one leader.
    """
    faction = faction_crud.get_faction(db, faction_id)
    if not faction or faction.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Faction not found")

    if not _is_leader_of(current_user, faction):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the faction's leader can hand it over",
        )

    if body.user_id == current_user.user_id:
        raise HTTPException(
            status_code=400, detail="You already are the faction's leader"
        )
    successor = db.query(User).filter(User.user_id == body.user_id).first()
    if not successor or successor.faction_id != faction.faction_id:
        raise HTTPException(
            status_code=404, detail="This user is not a member of the faction"
        )

    roles = faction_role_crud.get_roles_by_faction(db, faction.faction_id)
    leader_role = next((r for r in roles if r.name == LEADER_ROLE_NAME), None)
    if leader_role is None:
        raise HTTPException(status_code=409, detail="The faction has no leader role")

    def power(role) -> int:
        return sum(role.has_permission(p.value) for p in FactionPermission)

    others = [r for r in roles if r.name != LEADER_ROLE_NAME]
    former_role = next((r for r in others if r.name == DEPUTY_ROLE_NAME), None) or (
        max(others, key=power, default=None)
    )
    if former_role is None:
        raise HTTPException(
            status_code=409,
            detail="Create a role for the former leader first",
        )

    successor.role_id = leader_role.role_id
    current_user.role_id = former_role.role_id
    faction_event.record(
        db,
        faction.faction_id,
        FactionEventKind.LEADERSHIP_TRANSFERRED,
        actor=current_user,
        target_user=successor,
    )
    notify(
        db,
        successor.user_id,
        "leadership",
        f"{current_user.username} vous a nommé chef de {faction.name}",
        f"/faction/{faction.faction_id}",
    )
    db.commit()
    db.refresh(faction)
    return faction


@router.delete("/delete/{faction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_faction(
    faction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a faction: its leader (or an admin) archives it.

    Members go back to "Sans Faction", open offers are cancelled, the faction
    leaves every listing and its name is freed. Its documents are kept in an
    archive folder and its past trades stay readable.
    """
    faction = faction_crud.get_faction(db, faction_id)
    if not faction or faction.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Faction not found")

    if faction.name == NO_FACTION_NAME:
        raise HTTPException(status_code=400, detail="This faction can't be deleted")

    if not (
        _is_leader_of(current_user, faction)
        or permissions.can(current_user, Capability.DELETE_FACTIONS)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the faction's leader can delete it",
        )

    old_name = faction.name
    # asked now: archiving sends the leader back to "Sans Faction"
    acts_as_leader = _is_leader_of(current_user, faction)
    moved = None
    try:
        faction_crud.archive_faction(db, faction, current_user)
        moved = archive_faction_folder(old_name, faction.faction_id)
        if not acts_as_leader:
            # an admin acting on somebody else's faction leaves a trace
            audit.record(
                db,
                current_user,
                audit.AuditAction.FACTION_DELETED,
                "faction",
                faction.faction_id,
                old_name,
            )
        db.commit()
    except Exception:
        db.rollback()
        if moved:
            source, target = moved
            try:
                target.rename(source)
            except OSError:
                logger.exception("Could not restore documents %s", source)
        raise
    return None


def _active_faction(db: Session, faction_id: int):
    faction = faction_crud.get_faction(db, faction_id)
    if not faction or faction.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Faction not found")
    return faction


@router.get("/emblem/{faction_id}")
def read_emblem(faction_id: int, db: Session = Depends(get_db)):
    """The emblem image, public like the factions themselves.

    Its address carries a token that changes with each new image, so it may
    be cached for long.
    """
    emblem = emblem_crud.get_emblem(db, faction_id)
    if emblem is None:
        raise HTTPException(status_code=404, detail="This faction has no emblem")
    return Response(
        content=emblem.data,
        media_type=emblem.media_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "public, max-age=86400",
        },
    )


@router.put("/emblem/{faction_id}", response_model=FactionOut)
async def replace_emblem(
    faction_id: int,
    emblem: Annotated[UploadFile, File()],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Send a new emblem (PNG, JPEG or WebP): manage_roles in the faction,
    like changing its name or colour."""
    faction = _active_faction(db, faction_id)
    check_faction_permission(
        current_user, FactionPermission.MANAGE_ROLES, target_faction_id=faction_id
    )
    image = await emblem_crud.read_emblem(emblem)
    return emblem_crud.set_emblem(db, faction, image)


@router.delete("/emblem/{faction_id}", response_model=FactionOut)
def delete_emblem(
    faction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Remove the emblem: the faction's manage_roles, or an admin (who
    moderates an unsuitable image, and leaves a trace in the audit trail)."""
    faction = _active_faction(db, faction_id)
    try:
        check_faction_permission(
            current_user, FactionPermission.MANAGE_ROLES, target_faction_id=faction_id
        )
    except HTTPException:
        if not permissions.can(current_user, Capability.MODERATE_PROFILES):
            raise
        audit.record(
            db,
            current_user,
            audit.AuditAction.FACTION_EMBLEM_REMOVED,
            "faction",
            faction.faction_id,
            faction.name,
        )
    return emblem_crud.set_emblem(db, faction, None)
