import re
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .base import PartialUpdate, UTCDatetime

USERNAME_MAX_LENGTH = 50  # users.username is a String(50)
PASSWORD_MAX_BYTES = 72  # bcrypt only looks at the first 72 bytes
# New passwords only: existing accounts keep logging in with shorter ones.
PASSWORD_MIN_LENGTH = 8

# The names Minecraft accepts: 3 to 16 letters, digits or underscores.
MC_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,16}$")
BIO_MAX_LENGTH = 1000  # users.bio is a String(1000)


class UserLogin(BaseModel):
    """Credentials sent to /auth/login.

    Deliberately lenient: existing accounts must be able to log in whatever
    rules registration enforces today.
    """

    username: str
    password: str


class UserCreate(BaseModel):
    """Registration body: the limits match what the database and bcrypt accept."""

    username: str = Field(..., min_length=1, max_length=USERNAME_MAX_LENGTH)
    password: str = Field(..., min_length=PASSWORD_MIN_LENGTH)

    @field_validator("username")
    @classmethod
    def _username_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Username can't be blank")
        return value

    @field_validator("password")
    @classmethod
    def _password_fits_bcrypt(cls, value: str) -> str:
        if len(value.encode("utf-8")) > PASSWORD_MAX_BYTES:
            raise ValueError(
                f"Password is too long (at most {PASSWORD_MAX_BYTES} bytes)"
            )
        return value


class PasswordChange(BaseModel):
    """Body of POST /auth/change-password."""

    current_password: str
    new_password: str = Field(..., min_length=PASSWORD_MIN_LENGTH)

    @field_validator("new_password")
    @classmethod
    def _password_fits_bcrypt(cls, value: str) -> str:
        if len(value.encode("utf-8")) > PASSWORD_MAX_BYTES:
            raise ValueError(
                f"Password is too long (at most {PASSWORD_MAX_BYTES} bytes)"
            )
        return value


class UserUpdate(BaseModel):
    role_id: Optional[int] = None
    faction_id: Optional[int] = None


class ProfileUpdate(PartialUpdate):
    """Body of PATCH /users/me/profile. A field left out is unchanged; an
    empty string (or null) clears it."""

    mc_username: Optional[str] = None
    bio: Optional[str] = Field(None, max_length=BIO_MAX_LENGTH)

    @field_validator("mc_username")
    @classmethod
    def _valid_mc_username(cls, value: Optional[str]) -> Optional[str]:
        value = (value or "").strip()
        if not value:
            return None
        if not MC_USERNAME_PATTERN.match(value):
            raise ValueError(
                "Minecraft name must be 3 to 16 letters, digits or underscores"
            )
        return value

    @field_validator("bio")
    @classmethod
    def _clean_bio(cls, value: Optional[str]) -> Optional[str]:
        value = (value or "").strip()
        return value or None


class UserOut(BaseModel):
    user_id: int
    username: str
    is_admin: bool

    model_config = ConfigDict(from_attributes=True)


class UserPublic(UserOut):
    """What anyone logged in or not may see about a user: no email."""

    created_at: UTCDatetime

    faction_id: int | None
    role_id: int | None

    mc_username: str | None = None
    bio: str | None = None
    # The Discord profile picture, served by the site (None: initials instead).
    # Only filled on a player's own page and /users/me.
    avatar_url: str | None = None


class UserFull(UserPublic):
    """The account holder's own view (/users/me)."""

    email: str | None
    # False for an account created with Discord, until a password is set
    has_password: bool = True
    # False while the user's faction waits for (or lost) the staff's approval
    faction_approved: bool = True
    global_roles: list[str] = Field(
        default_factory=list, validation_alias="global_role_names"
    )
    # What those roles allow (core/permissions.Capability values): the
    # frontend shows the staff's tools by capability, never by role
    capabilities: list[str] = Field(
        default_factory=list, validation_alias="capability_names"
    )
