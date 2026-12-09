from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core.security import verify_password
from ..database import User


def get_user_by_username(db: Session, username: str):
    return db.query(User).filter(User.username == username).first()


def username_taken(db: Session, username: str) -> bool:
    """Whether a name is in use, ignoring case ("Bob" can't pose as "bob")."""
    return (
        db.query(User.user_id)
        .filter(func.lower(User.username) == username.lower())
        .first()
        is not None
    )


def get_user_by_id(db: Session, user_id: int):
    return db.query(User).filter(User.user_id == user_id).first()


def get_users_by_faction(db: Session, faction_id: int):
    return db.query(User).filter(User.faction_id == faction_id).all()


def create_user(
    db: Session,
    username: str,
    hashed_password: str | None,
    faction_id: int | None = None,
    role_id: int | None = None,
    admin: bool = False,
):
    user = User(
        username=username,
        hashed_password=hashed_password,
        faction_id=faction_id,
        role_id=role_id,
        is_admin=admin,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def update_user_faction_and_role(
    db: Session, user_id: int, faction_id: int | None, role_id: int | None
):
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        return None
    if faction_id is not None:
        user.faction_id = faction_id
    if role_id is not None:
        user.role_id = role_id

    db.commit()
    db.refresh(user)
    return user


def user_has_faction(db: Session, user_id: int) -> bool:
    user = db.query(User).filter(User.user_id == user_id).first()
    return bool(user and user.faction_id)


def authenticate_user(db: Session, username: str, password: str) -> User | None:
    user = db.query(User).filter(User.username == username).first()
    if not user or not user.hashed_password:
        # No password at all (created with Discord): never a match
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


def update_profile(db: Session, user: User, changes: dict) -> User:
    """Apply the fields of a ProfileUpdate that were sent (mc_username, bio)."""
    for field in ("mc_username", "bio"):
        if field in changes:
            setattr(user, field, changes[field])
    db.commit()
    db.refresh(user)
    return user
