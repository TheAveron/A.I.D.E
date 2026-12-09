"""Linking an account to Discord, and logging in with it.

The flow (OAuth2 "authorization code", scope "identify"):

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
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core import create_user_token, discord_oauth, get_current_user, settings
from ..core.logger import setup_logger
from ..core.ratelimit import LoginLimiter
from ..core.security import ALGORITHM, verify_password
from ..crud.notification import notify
from ..database import DiscordAccount, DiscordAuthCode, User, get_db
from ..database.clock import utcnow
from ..schemas import Auth
from .auth import login_limiter

router = APIRouter(prefix="/auth/discord", tags=["Auth"])

logger = setup_logger("aide.discord_auth")

COOKIE = "aide_discord_oauth"
COOKIE_PATH = "/auth/discord"
STATE_LIFETIME = timedelta(minutes=10)
CODE_LIFETIME = timedelta(minutes=1)
_PURPOSE = "discord_oauth"

# Every return from Discord counts: 30 per address in 10 minutes
callback_limiter = LoginLimiter(max_failures=30, window=600)
# Wrong one-time codes: 10 per address in 5 minutes
exchange_limiter = LoginLimiter(max_failures=10, window=300)

Mode = Literal["login", "link"]


class PasswordBody(BaseModel):
    password: str = Field(..., min_length=1, max_length=200)


class ExchangeBody(BaseModel):
    code: str = Field(..., min_length=20, max_length=100)


class DiscordLinkOut(BaseModel):
    enabled: bool
    linked: bool
    discord_username: Optional[str] = None
    linked_at: Optional[str] = None


class AuthorizeOut(BaseModel):
    url: str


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
    if not user.hashed_password or not verify_password(password, user.hashed_password):
        login_limiter.record_failure(key)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Incorrect password"
        )
    login_limiter.reset(key)


def _start(response: Response, mode: Mode, user_id: Optional[int] = None) -> str:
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
    response.set_cookie(
        COOKIE,
        jwt.encode(claims, settings.SECRET_KEY, algorithm=ALGORITHM),
        max_age=int(STATE_LIFETIME.total_seconds()),
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.SITE_URL.startswith("https://"),
        samesite="lax",
    )
    return discord_oauth.authorize_url(state)


def _read_cookie(value: Optional[str], state: Optional[str]) -> Optional[dict]:
    """The cookie's claims, if it is ours, alive, and matches `state`."""
    if not value or not state:
        return None
    try:
        claims = jwt.decode(value, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None
    if claims.get("purpose") != _PURPOSE or claims.get("mode") not in ("login", "link"):
        return None
    if not secrets.compare_digest(str(claims.get("state", "")), state):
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
    )


@router.get("/enabled")
def is_enabled() -> dict:
    """For the login page: show the Discord button or not."""
    return {"enabled": settings.discord_login_enabled()}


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
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
    page = "/parametres" if mode == "link" else "/login"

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
            )
        )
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
        return _back(page, "inconnu")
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
