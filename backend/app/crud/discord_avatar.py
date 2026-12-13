"""The Discord profile picture of linked accounts, served by the site.

Discord gives the hash of the picture at each login or link (scope identify,
core/discord_oauth.py), and the bot when the player uses a command. The site
downloads the image once per hash, from the server, and serves it itself:
browsers never ask Discord (no visitor address sent there, no change to the
CSP). A player may refuse it ("Ne pas utiliser ma photo Discord").

Files: AVATARS_DIR/<user id>_<hash>.png, a cache that can be emptied at any
time. Nothing is kept once the account is unlinked or the picture refused.
"""

import logging
import os
import re
import secrets
import time
import urllib.request
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from ..core import settings
from ..core.discord_oauth import USER_AGENT
from ..database import DiscordAccount, UserPreferences

logger = logging.getLogger(__name__)

# Discord's hashes: 32 hex digits, "a_" first for an animated picture
_HASH = re.compile(r"^(a_)?[0-9a-f]{32}$")
CDN_URL = "https://cdn.discordapp.com/avatars/{discord_id}/{hash}.png?size={size}"
SIZE = 128
TIMEOUT = 5  # seconds
# A 128 px PNG weighs a few dozen KB
MAX_BYTES = 512 * 1024
_PNG = b"\x89PNG\r\n\x1a\n"
# After a failed download, the same picture is not asked again before this
RETRY_AFTER = 600  # seconds
_failures: dict[tuple[int, str], float] = {}


def valid_hash(value: object) -> Optional[str]:
    """The hash if it has Discord's shape, else None."""
    return value if isinstance(value, str) and _HASH.match(value) else None


def _path(user_id: int, avatar: str) -> Path:
    # Both parts checked: an int and a hash of hex digits
    return settings.AVATARS_DIR / f"{int(user_id)}_{avatar}.png"


def forget(user_id: int) -> None:
    """Delete the cached pictures of this account."""
    folder = settings.AVATARS_DIR
    if not folder.is_dir():
        return
    for path in folder.glob(f"{int(user_id)}_*.png"):
        try:
            path.unlink()
        except OSError as exc:
            logger.warning("Could not delete %s: %s", path.name, exc)


def update(account: DiscordAccount, avatar: object) -> bool:
    """Record the picture Discord gave for this account; True if it
    changed. The old image goes from the cache (the caller commits)."""
    avatar = valid_hash(avatar)
    if account.discord_avatar == avatar:
        return False
    account.discord_avatar = avatar
    forget(account.user_id)
    return True


def hidden(db: Session, user_id: int) -> bool:
    prefs = db.get(UserPreferences, user_id)
    return bool(prefs and prefs.hide_discord_avatar)


def current(db: Session, user_id: int) -> Optional[DiscordAccount]:
    """The linked account whose picture may be shown, or None."""
    account = db.get(DiscordAccount, user_id)
    if account is None or valid_hash(account.discord_avatar) is None:
        return None
    if hidden(db, user_id):
        return None
    return account


def avatar_url(db: Session, user_id: int) -> Optional[str]:
    """Where the site serves this account's picture; None without one.

    The hash is in the address, so that a new picture is a new address and
    browsers may keep the image for a long time."""
    account = current(db, user_id)
    if account is None:
        return None
    return f"/users/{user_id}/avatar?v={account.discord_avatar[-12:]}"


def _looks_like_png(data: bytes) -> bool:
    if len(data) < 24 or not data.startswith(_PNG) or data[12:16] != b"IHDR":
        return False
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    return 0 < width <= 4096 and 0 < height <= 4096


def download(discord_id: str, avatar: str) -> bytes:
    """The picture from Discord's CDN (raises OSError or ValueError)."""
    url = CDN_URL.format(discord_id=int(discord_id), hash=avatar, size=SIZE)
    request = urllib.request.Request(url, method="GET")
    request.add_header("User-Agent", USER_AGENT)
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES or not _looks_like_png(data):
        raise ValueError("Not a PNG image")
    return data


def cached_file(db: Session, user_id: int) -> Optional[Path]:
    """The account's picture on disk, downloaded first if needed; None when
    there is none to show, or Discord does not give it now."""
    account = current(db, user_id)
    if account is None:
        return None
    avatar = account.discord_avatar
    path = _path(user_id, avatar)
    if path.is_file():
        return path
    key = (user_id, avatar)
    failed_at = _failures.get(key)
    if failed_at is not None and time.monotonic() - failed_at < RETRY_AFTER:
        return None
    try:
        data = download(account.discord_id, avatar)
    except (OSError, ValueError) as exc:
        # Discord down, or the picture changed since: shown again later
        # Nothing from the request in the log line (an id taken from the
        # address): the stored account id and the kind of failure only
        logger.warning(
            "Discord avatar of user %d not downloaded: %s",
            account.user_id,
            type(exc).__name__,
        )
        _failures[key] = time.monotonic()
        return None
    _failures.pop(key, None)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Written aside then renamed: a reader never sees half an image
    temporary = path.with_name(f".{secrets.token_hex(8)}.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)
    # The pictures this account had before
    for old in path.parent.glob(f"{int(user_id)}_*.png"):
        if old != path:
            old.unlink(missing_ok=True)
    return path
