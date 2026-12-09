"""Talking to Discord for "log in with Discord" (OAuth2, authorization code).

Scope "identify" only: the id and the name of the account, no e-mail, no
list of servers. The client secret stays on the server; Discord's access
token is used once, to read who the user is, and never stored.
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from . import settings

AUTHORIZE_URL = "https://discord.com/oauth2/authorize"
TOKEN_URL = "https://discord.com/api/v10/oauth2/token"
ME_URL = "https://discord.com/api/v10/users/@me"
MEMBER_URL = "https://discord.com/api/v10/guilds/{guild}/members/{user}"
SCOPE = "identify"
TIMEOUT = 10  # seconds

# Discord refuses requests without a User-Agent of this form
USER_AGENT = "DiscordBot (https://github.com/TheAveron/A.I.D.E, 1.0)"


class DiscordError(Exception):
    """Discord refused the code, or could not be reached."""


@dataclass(frozen=True)
class DiscordUser:
    discord_id: str
    username: str


def redirect_uri() -> str:
    """Where Discord sends the user back: registered as is on the portal."""
    return f"{settings.SITE_URL}/auth/discord/callback"


def authorize_url(state: str) -> str:
    query = urllib.parse.urlencode(
        {
            "client_id": settings.DISCORD_CLIENT_ID,
            "response_type": "code",
            "redirect_uri": redirect_uri(),
            "scope": SCOPE,
            "state": state,
            # Ask every time: no silent link of the account open in the
            # browser, the user sees which Discord account they give
            "prompt": "consent",
        }
    )
    return f"{AUTHORIZE_URL}?{query}"


def _request(request: urllib.request.Request, raw_errors: bool = False) -> dict:
    """Discord's JSON answer. With `raw_errors`, an HTTP error status is
    raised as is, for the caller to read its code."""
    request.add_header("User-Agent", USER_AGENT)
    request.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError:
        if raw_errors:
            raise
        raise DiscordError("HTTPError") from None
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        # The body of an error may echo the code: not in the message
        raise DiscordError(type(exc).__name__) from None


def exchange_code(code: str) -> str:
    """Discord's access token for this code (usable once, for a minute)."""
    body = urllib.parse.urlencode(
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri(),
            "client_id": settings.DISCORD_CLIENT_ID,
            "client_secret": settings.DISCORD_CLIENT_SECRET,
        }
    ).encode("ascii")
    request = urllib.request.Request(TOKEN_URL, data=body, method="POST")
    request.add_header("Content-Type", "application/x-www-form-urlencoded")
    answer = _request(request)
    token = answer.get("access_token")
    if not isinstance(token, str) or SCOPE not in str(answer.get("scope", "")):
        raise DiscordError("No access token")
    return token


def fetch_user(access_token: str) -> DiscordUser:
    request = urllib.request.Request(ME_URL, method="GET")
    request.add_header("Authorization", f"Bearer {access_token}")
    answer = _request(request)
    discord_id = str(answer.get("id", ""))
    if not discord_id.isdigit():
        raise DiscordError("No account id")
    # The display name when there is one, else the unique name
    name = answer.get("global_name") or answer.get("username") or discord_id
    return DiscordUser(discord_id=discord_id, username=str(name)[:100])


def is_guild_member(discord_id: str) -> bool:
    """Whether this Discord account is a member of the Cube Crusader server.

    Asked with the bot's token (the bot is on the server), so the player
    grants nothing more than "identify". Reading one member needs no
    privileged intent.
    """
    if not discord_id.isdigit():
        return False
    url = MEMBER_URL.format(guild=settings.DISCORD_GUILD_ID, user=discord_id)
    request = urllib.request.Request(url, method="GET")
    request.add_header("Authorization", f"Bot {settings.DISCORD_BOT_TOKEN}")
    try:
        _request(request, raw_errors=True)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:  # "Unknown Member"
            return False
        raise DiscordError(f"HTTP {exc.code}") from None
    return True


def identify(code: str) -> DiscordUser:
    """The Discord account that just authorised the site."""
    return fetch_user(exchange_code(code))
