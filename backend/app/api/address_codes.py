"""The package address registry (see crud/address_code.py).

The page of the site is /codes-adresse; the API is /address-codes.
"""

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from ..core import get_current_user
from ..core.permissions import Capability, require
from ..crud import address_code as crud
from ..crud import audit
from ..crud.notification import notify
from ..database import User, get_db
from ..misc import JoinRequestStatus
from ..schemas.address_code import (AddressCodeOut, AddressCodePlace,
                                    AddressCodeRefusal,
                                    AddressCodeRequestCreate,
                                    AddressCodeRequestOut, AddressCodeWrite)

router = APIRouter(prefix="/address-codes", tags=["Address codes"])

_admin_only = require(Capability.MANAGE_ADDRESS_CODES)

REGISTRY_LINK = "/codes-adresse"


@router.get("", response_model=list[AddressCodeOut])
def list_codes(
    include_retired: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Public: the codes in use (and the retired ones, still reserved, on
    request)."""
    return crud.list_codes(db, include_retired)


@router.get("/next", response_model=dict)
def next_code(db: Session = Depends(get_db), admin: User = Depends(_admin_only)):
    """The code an accepted request would get now."""
    return {"code": crud.next_free_code(db)}


@router.get("/places", response_model=list[AddressCodePlace])
def places(db: Session = Depends(get_db), admin: User = Depends(_admin_only)):
    """What a code may point at: the territories and projects of the current
    maps."""
    return crud.places(db)


@router.post("", response_model=AddressCodeOut, status_code=status.HTTP_201_CREATED)
def create_code(
    body: AddressCodeWrite,
    db: Session = Depends(get_db),
    admin: User = Depends(_admin_only),
):
    entry = crud.create_code(db, body)
    audit.record(
        db,
        admin,
        audit.AuditAction.ADDRESS_CODE_CHANGED,
        "address_code",
        entry.code_id,
        entry.code,
        f"Attribution à {crud.describe(entry)}",
    )
    db.commit()
    db.refresh(entry)
    return entry


@router.put("/{code_id}", response_model=AddressCodeOut)
def update_code(
    code_id: int,
    body: AddressCodeWrite,
    db: Session = Depends(get_db),
    admin: User = Depends(_admin_only),
):
    entry = crud.get_code(db, code_id)
    before = f"{entry.code} : {crud.describe(entry)}"
    crud.update_code(db, entry, body)
    after = f"{entry.code} : {crud.describe(entry)}"
    if entry.retired_at is not None:
        after += " (retiré)"
    audit.record(
        db,
        admin,
        audit.AuditAction.ADDRESS_CODE_CHANGED,
        "address_code",
        entry.code_id,
        entry.code,
        f"{before} → {after}"[:300],
    )
    db.commit()
    db.refresh(entry)
    return entry


@router.delete("/{code_id}", status_code=status.HTTP_204_NO_CONTENT)
def free_code(
    code_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(_admin_only),
):
    """Free a code: it may be given again, by hand or automatically."""
    entry = crud.get_code(db, code_id)
    audit.record(
        db,
        admin,
        audit.AuditAction.ADDRESS_CODE_FREED,
        "address_code",
        entry.code_id,
        entry.code,
        f"Libéré (était : {crud.describe(entry)})",
    )
    db.delete(entry)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- requests ----


@router.post(
    "/requests",
    response_model=AddressCodeRequestOut,
    status_code=status.HTTP_201_CREATED,
)
def ask_for_code(
    body: AddressCodeRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    place = crud.get_place(db, body.territory_id, body.marker_id)
    request = crud.create_request(db, current_user, place, body.message)
    db.commit()
    db.refresh(request)
    return request


@router.get("/requests/mine", response_model=list[AddressCodeRequestOut])
def my_requests(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return crud.requests_of(db, current_user)


@router.get("/requests", response_model=list[AddressCodeRequestOut])
def pending_requests(db: Session = Depends(get_db), admin: User = Depends(_admin_only)):
    return crud.pending_requests(db)


@router.delete("/requests/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
def withdraw_request(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    request = crud.get_request(db, request_id)
    if request.requested_by_user_id != current_user.user_id:
        raise crud._error(status.HTTP_403_FORBIDDEN, "This is not your request")
    crud.check_pending(request)
    crud.close(request, JoinRequestStatus.CANCELLED, current_user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/requests/{request_id}/accept", response_model=AddressCodeOut)
def accept_request(
    request_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(_admin_only),
):
    request = crud.get_request(db, request_id)
    entry = crud.accept_request(db, request, admin)
    audit.record(
        db,
        admin,
        audit.AuditAction.ADDRESS_CODE_CHANGED,
        "address_code",
        entry.code_id,
        entry.code,
        f"Demande acceptée : {crud.describe(entry)}",
    )
    if request.requested_by_user_id is not None:
        notify(
            db,
            request.requested_by_user_id,
            "address_code",
            f"Code d'adresse {entry.code} attribué à « {entry.place_label} » : "
            f"ses adresses commencent par {entry.code}-.",
            REGISTRY_LINK,
        )
    db.commit()
    db.refresh(entry)
    return entry


@router.post("/requests/{request_id}/refuse", response_model=AddressCodeRequestOut)
def refuse_request(
    request_id: int,
    body: AddressCodeRefusal,
    db: Session = Depends(get_db),
    admin: User = Depends(_admin_only),
):
    request = crud.get_request(db, request_id)
    crud.check_pending(request)
    crud.close(request, JoinRequestStatus.REFUSED, admin)
    request.reason = body.reason
    audit.record(
        db,
        admin,
        audit.AuditAction.ADDRESS_CODE_REFUSED,
        "address_code",
        None,
        request.place_label,
        body.reason,
    )
    if request.requested_by_user_id is not None:
        message = f"Demande de code d'adresse pour « {request.place_label} » refusée"
        if body.reason:
            message += f" : {body.reason}"
        notify(db, request.requested_by_user_id, "address_code", message, REGISTRY_LINK)
    db.commit()
    db.refresh(request)
    return request
