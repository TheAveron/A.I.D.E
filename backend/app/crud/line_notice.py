"""Notices on the state of a line (disruption, works, closure).

Who may write: whoever may manage the line (see crud.train.check_can_manage_line).
Reading is public. Every function that writes commits.
"""

from datetime import datetime
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import Line, LineNotice, User
from ..database.clock import utcnow
from ..misc import LineStatus
from ..schemas import LineNoticeCreate, LineNoticeOut, LineNoticeUpdate
from . import discord, follow

HISTORY_LIMIT = 50


def _error(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def is_active(notice: LineNotice, now: Optional[datetime] = None) -> bool:
    now = now or utcnow()
    return (
        notice.closed_at is None
        and notice.starts_at <= now
        and (notice.ends_at is None or notice.ends_at > now)
    )


def to_out(notice: LineNotice, now: Optional[datetime] = None) -> LineNoticeOut:
    return LineNoticeOut(
        notice_id=notice.notice_id,
        line_code=notice.line.code,
        line_name=notice.line.name,
        line_color=notice.line.color,
        status=LineStatus(notice.status),
        message=notice.message,
        starts_at=notice.starts_at,
        ends_at=notice.ends_at,
        closed_at=notice.closed_at,
        author_name=notice.author.username if notice.author else None,
        created_at=notice.created_at,
        active=is_active(notice, now),
    )


def list_notices(
    db: Session, line: Optional[Line] = None, history: bool = False
) -> list[LineNoticeOut]:
    """Notices that apply now or will (default), or the latest ones of all."""
    now = utcnow()
    query = db.query(LineNotice)
    if line is not None:
        query = query.filter(LineNotice.line_id == line.line_id)
    if history:
        notices = (
            query.order_by(LineNotice.starts_at.desc(), LineNotice.notice_id.desc())
            .limit(HISTORY_LIMIT)
            .all()
        )
    else:
        notices = (
            query.filter(
                LineNotice.closed_at.is_(None),
                or_(LineNotice.ends_at.is_(None), LineNotice.ends_at > now),
            )
            .order_by(LineNotice.starts_at, LineNotice.notice_id)
            .all()
        )
    return [to_out(n, now) for n in notices]


def get_notice(db: Session, line: Line, notice_id: int) -> LineNotice:
    notice = (
        db.query(LineNotice)
        .filter(LineNotice.notice_id == notice_id, LineNotice.line_id == line.line_id)
        .first()
    )
    if not notice:
        raise _error(status.HTTP_404_NOT_FOUND, "Notice not found")
    return notice


def _check_dates(starts_at: datetime, ends_at: Optional[datetime]) -> None:
    if ends_at is not None and ends_at <= starts_at:
        raise _error(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "The end must be after the start"
        )


def create_notice(
    db: Session, user: User, line: Line, data: LineNoticeCreate
) -> LineNotice:
    starts_at = data.starts_at or utcnow()
    _check_dates(starts_at, data.ends_at)
    notice = LineNotice(
        line_id=line.line_id,
        status=data.status.value,
        message=data.message,
        starts_at=starts_at,
        ends_at=data.ends_at,
        author_user_id=user.user_id,
    )
    db.add(notice)
    db.flush()
    discord.line_notice_published(db, line, notice, user)
    follow.notice_published(db, line, notice, user)
    db.commit()
    db.refresh(notice)
    return notice


def update_notice(
    db: Session, notice: LineNotice, data: LineNoticeUpdate
) -> LineNotice:
    if notice.closed_at is not None:
        raise _error(status.HTTP_409_CONFLICT, "A closed notice cannot be changed")
    fields = data.model_dump(exclude_unset=True)
    starts_at = fields.get("starts_at", notice.starts_at)
    ends_at = fields["ends_at"] if "ends_at" in fields else notice.ends_at
    _check_dates(starts_at, ends_at)
    if "status" in fields:
        notice.status = data.status.value
    if "message" in fields:
        notice.message = data.message
    notice.starts_at = starts_at
    notice.ends_at = ends_at
    db.commit()
    db.refresh(notice)
    return notice


def close_notice(db: Session, user: User, notice: LineNotice) -> LineNotice:
    """End a notice now (the line is back to normal as far as it is concerned)."""
    if notice.closed_at is not None:
        raise _error(status.HTTP_409_CONFLICT, "The notice is already closed")
    notice.closed_at = utcnow()
    notice.closed_by_user_id = user.user_id
    discord.line_notice_closed(db, notice.line, notice, user)
    follow.notice_closed(db, notice.line, notice, user)
    db.commit()
    db.refresh(notice)
    return notice
