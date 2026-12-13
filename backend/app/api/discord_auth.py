"""Linking an account to Discord, and logging in with it.

The flow (OAuth2 "authorization code", scope "identify", plus
"guilds.members.read" when logging in may create an account, see
core/discord_oauth.py):

1. The site sends the browser to Discord with a random `state`, also kept
   in a signed cookie (HttpOnly, Secure, SameSite=Lax, 10 minutes, for
   /auth/discord only). Linking starts from the settings, logged in, with
   the account's password; logging in starts from the login page.
2. Discord sends the browser back to /auth/discord/callback with a code and
   the state. The state must match the cookie (no request forged by another
   site), the cookie is deleted (used once), the code is traded for the
   Discord account's id.
3. Linking: the link is saved. Logging in: the browser gets a one-time code
   (one minute, hashed in the database) in the fragment of the address,
   which the login page trades for a session (/auth/discord/exchange).

Creating an account: a Discord account linked to no site account, and that
is a member of the Cube Crusader server (asked with the bot's token), gets
a second signed cookie (15 minutes) and the page where the player picks a
name (/inscription/discord, then POST /auth/discord/signup). The account has
no password. Its first password is confirmed through Discord too
(/auth/discord/password): a stolen session alone can't give the account a
password and keep it.

Never a link made automatically (no matching of names): a Discord account
opens only the site account that linked it. Accounts holding a server-wide
role (admin, train admin...) can link Discord for the bot but log in with
their password only. Nothing works unless the site is served over HTTPS.
"""

import hashlib
import secrets
from datetime import timedelta
from typing import Literal, Optional

import jwt
from fastapi import (APIRouter, Cookie, Depends, HTTPException, Query, Request,
                     Response, status)
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core import create_user_token, discord_oauth, get_current_user, settings
from ..core.logger import setup_logger
from ..core.ratelimit import LoginLimiter
from ..core.security import ALGORITHM, hash_password, verify_password
from ..crud import discord_avatar, discord_ghost
from ..crud.notification import notify
from ..crud.user import username_taken
from ..database import DiscordAccount, DiscordAuthCode, User, get_db
from ..database.clock import utcnow
from ..schemas import Auth
from ..schemas.user import (PASSWORD_MAX_BYTES, PASSWORD_MIN_LENGTH,
                            USERNAME_MAX_LENGTH)
from .auth import default_faction, login_limiter, register_limiter

router = APIRouter(prefix="/auth/discord", tags=["Auth"])

logger = setup_logger("aide.discord_auth")

COOKIE = "aide_discord_oauth"
COOKIE_PATH = "/auth/discord"
STATE_LIFETIME = timedelta(minutes=10)
CODE_LIFETIME = timedelta(minutes=1)
_PURPOSE = "discord_oauth"

SIGNUP_COOKIE = "aide_discord_signup"
SIGNUP_LIFETIME = timedelta(minutes=15)
_SIGNUP_PURPOSE = "discord_signup"

# Every return from Discord counts: 30 per address in 10 minutes
callback_limiter = LoginLimiter(max_failures=30, window=600)
# Wrong one-time codes: 10 per address in 5 minutes
exchange_limiter = LoginLimiter(max_failures=10, window=300)

Mode = Literal["login", "link", "password"]
_MODES = ("login", "link", "password")


class PasswordBody(BaseModel):
    password: str = Field(..., min_length=1, max_length=200)


class ExchangeBody(BaseModel):
    code: str = Field(..., min_length=20, max_length=100)


class DiscordLinkOut(BaseModel):
    enabled: bool
    linked: bool
    discord_username: Optional[str] = None
    linked_at: Optional[str] = None
    # False for an account created with Discord, until a password is set
    has_password: bool = True


class AuthorizeOut(BaseModel):
    url: str


class SignupOut(BaseModel):
    discord_username: str
    # The Discord name, when it is free as a site name
    suggested_username: str


class SignupBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=USERNAME_MAX_LENGTH)

    @field_validator("username")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Username can't be blank")
        return value


class NewPasswordBody(BaseModel):
    new_password: str = Field(..., min_length=PASSWORD_MIN_LENGTH)

    @field_validator("new_password")
    @classmethod
    def _fits_bcrypt(cls, value: str) -> str:
        if len(value.encode("utf-8")) > PASSWORD_MAX_BYTES:
            raise ValueError(
                f"Password is too long (at most {PASSWORD_MAX_BYTES} bytes)"
            )
        return value


def _host(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _check_enabled() -> None:
    if not settings.discord_login_enabled():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Logging in with Discord is not available on this site",
        )


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode("ascii")).hexdigest()


def _is_staff(user: User) -> bool:
    return bool(user.global_roles)


def _check_password(request: Request, user: User, password: str) -> None:
    """The account's password again: a stolen session alone can't link or
    unlink. Wrong guesses are limited like logins."""
    key = f"password|{user.user_id}"
    wait = login_limiter.retry_after(key)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts, try again later",
            headers={"Retry-After": str(wait)},
        )
    if user.hashed_password is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This account has no password: set one first",
        )
    if not verify_password(password, user.hashed_password):
        login_limiter.record_failure(key)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Incorrect password"
        )
    login_limiter.reset(key)


def _start(
    response: Response,
    mode: Mode,
    user_id: Optional[int] = None,
    password_hash: Optional[str] = None,
) -> str:
    """Set the state cookie and give Discord's address."""
    state = secrets.token_urlsafe(32)
    claims = {
        "purpose": _PURPOSE,
        "state": state,
        "mode": mode,
        "exp": utcnow() + STATE_LIFETIME,
    }
    if user_id is not None:
        claims["uid"] = user_id
    if password_hash is not None:
        # The new password, hashed (bcrypt), set once Discord confirms
        claims["ph"] = password_hash
    response.set_cookie(
        COOKIE,
        jwt.encode(claims, settings.SECRET_KEY, algorithm=ALGORITHM),
        max_age=int(STATE_LIFETIME.total_seconds()),
        path=COOKIE_PATH,
        httponly=True,
        secure=_secure(),
        samesite="lax",
    )
    # Logging in may end in creating an account: ask Discord, then, for the
    # scope that tells whether the player is on the server
    member_check = mode == "login" and settings.discord_signup_enabled()
    return discord_oauth.authorize_url(state, member_check)


def _read_cookie(value: Optional[str], state: Optional[str]) -> Optional[dict]:
    """The cookie's claims, if it is ours, alive, and matches `state`."""
    if not value or not state:
        return None
    try:
        claims = jwt.decode(value, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None
    if claims.get("purpose") != _PURPOSE or claims.get("mode") not in _MODES:
        return None
    if not secrets.compare_digest(str(claims.get("state", "")), state):
        return None
    return claims


def _secure() -> bool:
    return settings.SITE_URL.startswith("https://")


def _read_signup(value: Optional[str]) -> Optional[dict]:
    """The signup cookie's claims, if it is ours and alive."""
    if not value:
        return None
    try:
        claims = jwt.decode(value, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None
    if claims.get("purpose") != _SIGNUP_PURPOSE:
        return None
    if not str(claims.get("did", "")).isdigit() or not claims.get("name"):
        return None
    return claims


def _back(path: str, result: str) -> RedirectResponse:
    response = RedirectResponse(f"{path}?discord={result}", status_code=303)
    response.delete_cookie(COOKIE, path=COOKIE_PATH)
    return response


@router.get("/status", response_model=DiscordLinkOut)
def link_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Whether the site offers Discord, and the account linked to this one."""
    link = db.get(DiscordAccount, current_user.user_id)
    return DiscordLinkOut(
        enabled=settings.discord_login_enabled(),
        linked=link is not None,
        discord_username=link.discord_username if link else None,
        linked_at=link.linked_at.isoformat() + "Z" if link else None,
        has_password=current_user.has_password,
    )


@router.get("/enabled")
def is_enabled() -> dict:
    """For the login and registration pages: show the Discord buttons or not."""
    return {
        "enabled": settings.discord_login_enabled(),
        "signup": settings.discord_signup_enabled(),
    }


@router.get("/login")
def start_login():
    """The "log in with Discord" button: off to Discord."""
    _check_enabled()
    response = RedirectResponse("/", status_code=303)
    response.headers["location"] = _start(response, "login")
    return response


@router.post("/link", response_model=AuthorizeOut)
def start_link(
    body: PasswordBody,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Link this account: the password, then Discord's address to go to."""
    _check_enabled()
    _check_password(request, current_user, body.password)
    if db.get(DiscordAccount, current_user.user_id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A Discord account is already linked: unlink it first",
        )
    return AuthorizeOut(url=_start(response, "link", current_user.user_id))


@router.post("/unlink", status_code=status.HTTP_204_NO_CONTENT)
def unlink(
    body: PasswordBody,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    link = db.get(DiscordAccount, current_user.user_id)
    if link is None:
        raise HTTPException(status_code=404, detail="No Discord account linked")
    _check_password(request, current_user, body.password)
    name = link.discord_username
    db.delete(link)
    notify(
        db,
        current_user.user_id,
        "discord_account",
        f"Le compte Discord « {name} » n'est plus lié à votre compte.",
        "/parametres",
    )
    db.commit()
    discord_avatar.forget(current_user.user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/password", response_model=AuthorizeOut)
def start_password(
    body: NewPasswordBody,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """First password of an account created with Discord: Discord confirms.

    The password is hashed now and travels, hashed, in the signed cookie; it
    is set when the same Discord account comes back.
    """
    _check_enabled()
    if current_user.hashed_password is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This account already has a password: change it instead",
        )
    if db.get(DiscordAccount, current_user.user_id) is None:
        raise HTTPException(status_code=404, detail="No Discord account linked")
    return AuthorizeOut(
        url=_start(
            response,
            "password",
            current_user.user_id,
            password_hash=hash_password(body.new_password),
        )
    )


@router.get("/signup", response_model=SignupOut)
def signup_info(
    db: Session = Depends(get_db),
    cookie: Optional[str] = Cookie(None, alias=SIGNUP_COOKIE),
):
    """For the page where a new player picks a name."""
    claims = _read_signup(cookie)
    if claims is None or not settings.discord_signup_enabled():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Start again with the Discord button",
        )
    name = str(claims["name"]).strip()[:USERNAME_MAX_LENGTH]
    return SignupOut(
        discord_username=claims["name"],
        suggested_username="" if not name or username_taken(db, name) else name,
    )


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(
    body: SignupBody,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    cookie: Optional[str] = Cookie(None, alias=SIGNUP_COOKIE),
) -> Auth:
    """Create an account, without a password, for a Discord server member."""
    claims = _read_signup(cookie)
    if claims is None or not settings.discord_signup_enabled():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Start again with the Discord button",
        )
    host = _host(request)
    wait = register_limiter.retry_after(host)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many accounts created from this address, try again later",
            headers={"Retry-After": str(wait)},
        )
    discord_id = str(claims["did"])
    if (
        db.query(DiscordAccount.user_id)
        .filter(DiscordAccount.discord_id == discord_id)
        .first()
    ):
        response.delete_cookie(SIGNUP_COOKIE, path=COOKIE_PATH)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This Discord account is already linked to an account",
        )
    name_in_use = HTTPException(
        status_code=status.HTTP_409_CONFLICT, detail="Username already taken"
    )
    if username_taken(db, body.username):
        raise name_in_use

    faction_id, role_id = default_faction(db)
    user = User(
        username=body.username,
        hashed_password=None,
        faction_id=faction_id,
        role_id=role_id,
    )
    db.add(user)
    try:
        db.flush()
        db.add(
            DiscordAccount(
                user_id=user.user_id,
                discord_id=discord_id,
                discord_username=str(claims["name"])[:100],
                discord_avatar=discord_avatar.valid_hash(claims.get("av")),
                last_login_at=utcnow(),
            )
        )
        # What they published from Discord before having an account
        discord_ghost.adopt(db, user, discord_id)
        db.commit()
    except IntegrityError:
        # The name, or the Discord account, taken meanwhile
        db.rollback()
        raise name_in_use
    register_limiter.record_failure(host)
    logger.info("Account %s created with Discord", user.user_id)
    response.delete_cookie(SIGNUP_COOKIE, path=COOKIE_PATH)
    return Auth(
        access_token=create_user_token(user),
        token_type="bearer",
        user_id=user.user_id,
        username=user.username,
    )


@router.get("/callback")
def callback(
    request: Request,
    code: Optional[str] = Query(None, max_length=200),
    state: Optional[str] = Query(None, max_length=200),
    error: Optional[str] = Query(None, max_length=100),
    cookie: Optional[str] = Cookie(None, alias=COOKIE),
    db: Session = Depends(get_db),
):
    """Back from Discord: link the account, or log in."""
    claims = _read_cookie(cookie, state)
    mode = claims["mode"] if claims else "login"
    page = "/login" if mode == "login" else "/parametres"

    host = _host(request)
    if callback_limiter.retry_after(host):
        return _back(page, "trop-de-tentatives")
    callback_limiter.record_failure(host)

    if not settings.discord_login_enabled():
        return _back(page, "indisponible")
    if claims is None:
        # No cookie, an old one, or a state that is not ours
        return _back(page, "expire")
    if error or not code:
        return _back(page, "refuse")

    try:
        account = discord_oauth.identify(code)
    except discord_oauth.DiscordError as exc:
        logger.warning("Discord login failed: %s", exc)
        return _back(page, "erreur")

    existing = (
        db.query(DiscordAccount)
        .filter(DiscordAccount.discord_id == account.discord_id)
        .first()
    )

    if mode == "password":
        user = db.get(User, claims.get("uid"))
        if user is None or not claims.get("ph"):
            return _back(page, "expire")
        if existing is None or existing.user_id != user.user_id:
            # Another Discord account than the one linked: no password
            return _back(page, "autre-compte")
        if user.hashed_password is None:
            user.hashed_password = str(claims["ph"])
            notify(
                db,
                user.user_id,
                "discord_account",
                "Un mot de passe a été défini pour votre compte.",
                "/parametres",
            )
            db.commit()
        return _back(page, "mot-de-passe")

    if mode == "link":
        user = db.get(User, claims.get("uid"))
        if user is None:
            return _back(page, "expire")
        if existing is not None:
            same = existing.user_id == user.user_id
            return _back(page, "lie" if same else "deja-lie")
        if db.get(DiscordAccount, user.user_id) is not None:
            return _back(page, "deja-lie")
        db.add(
            DiscordAccount(
                user_id=user.user_id,
                discord_id=account.discord_id,
                discord_username=account.username,
                discord_avatar=discord_avatar.valid_hash(account.avatar),
            )
        )
        discord_ghost.adopt(db, user, account.discord_id)
        notify(
            db,
            user.user_id,
            "discord_account",
            f"Le compte Discord « {account.username} » est lié à votre compte. "
            "Si ce n'est pas vous, déliez-le et changez votre mot de passe.",
            "/parametres",
        )
        try:
            db.commit()
        except IntegrityError:  # the same Discord account, linked meanwhile
            db.rollback()
            return _back(page, "deja-lie")
        return _back(page, "lie")

    # Logging in
    if existing is None:
        return _offer_signup(account)
    user = db.get(User, existing.user_id)
    if user is None:
        return _back(page, "inconnu")
    if _is_staff(user):
        return _back(page, "equipe")
    if existing.last_login_at is None:
        notify(
            db,
            user.user_id,
            "discord_account",
            f"Première connexion à votre compte avec Discord ({account.username}). "
            "Si ce n'est pas vous, déliez Discord et changez votre mot de passe.",
            "/parametres",
        )
    existing.last_login_at = utcnow()
    existing.discord_username = account.username
    discord_avatar.update(existing, account.avatar)
    one_time = secrets.token_urlsafe(32)
    db.add(
        DiscordAuthCode(
            code_hash=_hash(one_time),
            user_id=user.user_id,
            expires_at=utcnow() + CODE_LIFETIME,
        )
    )
    db.commit()
    # In the fragment: not sent to any server, not in a Referer
    response = RedirectResponse(f"/connexion/discord#code={one_time}", status_code=303)
    response.delete_cookie(COOKIE, path=COOKIE_PATH)
    return response


def _offer_signup(account: discord_oauth.DiscordUser) -> RedirectResponse:
    """An unknown Discord account: the page to create an account, for a
    member of the server only."""
    if not settings.discord_signup_enabled():
        return _back("/login", "inconnu")
    try:
        member = discord_oauth.is_guild_member(account)
    except discord_oauth.DiscordError as exc:
        logger.warning("Discord membership check failed: %s", exc)
        return _back("/login", "erreur")
    if not member:
        return _back("/login", "non-membre")
    response = RedirectResponse("/inscription/discord", status_code=303)
    response.delete_cookie(COOKIE, path=COOKIE_PATH)
    response.set_cookie(
        SIGNUP_COOKIE,
        jwt.encode(
            {
                "purpose": _SIGNUP_PURPOSE,
                "did": account.discord_id,
                "name": account.username,
                "av": account.avatar,
                "exp": utcnow() + SIGNUP_LIFETIME,
            },
            settings.SECRET_KEY,
            algorithm=ALGORITHM,
        ),
        max_age=int(SIGNUP_LIFETIME.total_seconds()),
        path=COOKIE_PATH,
        httponly=True,
        secure=_secure(),
        samesite="lax",
    )
    return response


@router.post("/exchange", status_code=status.HTTP_202_ACCEPTED)
def exchange(
    body: ExchangeBody, request: Request, db: Session = Depends(get_db)
) -> Auth:
    """Trade the one-time code of a Discord login for a session."""
    _check_enabled()
    host = _host(request)
    wait = exchange_limiter.retry_after(host)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts, try again later",
            headers={"Retry-After": str(wait)},
        )
    row = db.get(DiscordAuthCode, _hash(body.code))
    # Expired codes go too, whoever's they are
    db.query(DiscordAuthCode).filter(DiscordAuthCode.expires_at < utcnow()).delete(
        synchronize_session=False
    )
    user = None
    if row is not None and row.expires_at >= utcnow():
        user = db.get(User, row.user_id)
        db.delete(row)  # once
    db.commit()
    if user is None or _is_staff(user):
        exchange_limiter.record_failure(host)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This login link is no longer valid",
        )
    return Auth(
        access_token=create_user_token(user),
        token_type="bearer",
        user_id=user.user_id,
        username=user.username,
    )
