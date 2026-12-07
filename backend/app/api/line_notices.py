"""State of the railway lines: public to read, written by whoever runs the line."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ..core import get_current_user
from ..crud import audit
from ..crud import line_notice as crud
from ..crud import train as crud_train
from ..database import User, get_db
from ..schemas import LineNoticeCreate, LineNoticeOut, LineNoticeUpdate

router = APIRouter(tags=["Line notices"])

_LABELS = {
    "NORMAL": "normal",
    "DISRUPTED": "perturbé",
    "WORKS": "travaux",
    "CLOSED": "fermé",
}


@router.get("/line-notices", response_model=list[LineNoticeOut])
def list_notices(history: bool = False, db: Session = Depends(get_db)):
    """Notices of every line: those in force or coming (history: the latest)."""
    return crud.list_notices(db, history=history)


@router.get("/lines/{code}/notices", response_model=list[LineNoticeOut])
def list_line_notices(code: str, history: bool = False, db: Session = Depends(get_db)):
    line = crud_train.get_line(db, code)
    return crud.list_notices(db, line, history=history)


def _audit(db, user, line, notice, verb: str) -> None:
    audit.record(
        db,
        user,
        audit.AuditAction.LINE_NOTICE_CHANGED,
        "line",
        line.line_id,
        line.code,
        f"Avis {verb} ({_LABELS.get(notice.status, notice.status)})",
    )
    db.commit()


@router.post(
    "/lines/{code}/notices",
    response_model=LineNoticeOut,
    status_code=status.HTTP_201_CREATED,
)
def create_notice(
    code: str,
    notice_in: LineNoticeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    line = crud_train.get_line(db, code)
    crud_train.check_can_manage_line(current_user, line)
    override = crud_train.is_line_override(current_user, line)
    notice = crud.create_notice(db, current_user, line, notice_in)
    if override:
        _audit(db, current_user, line, notice, "publié")
    return crud.to_out(notice)


@router.put("/lines/{code}/notices/{notice_id}", response_model=LineNoticeOut)
def update_notice(
    code: str,
    notice_id: int,
    notice_in: LineNoticeUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    line = crud_train.get_line(db, code)
    crud_train.check_can_manage_line(current_user, line)
    override = crud_train.is_line_override(current_user, line)
    notice = crud.update_notice(db, crud.get_notice(db, line, notice_id), notice_in)
    if override:
        _audit(db, current_user, line, notice, "modifié")
    return crud.to_out(notice)


@router.post("/lines/{code}/notices/{notice_id}/close", response_model=LineNoticeOut)
def close_notice(
    code: str,
    notice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    line = crud_train.get_line(db, code)
    crud_train.check_can_manage_line(current_user, line)
    override = crud_train.is_line_override(current_user, line)
    notice = crud.close_notice(db, current_user, crud.get_notice(db, line, notice_id))
    if override:
        _audit(db, current_user, line, notice, "clos")
    return crud.to_out(notice)
