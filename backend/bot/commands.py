"""The bot's side of the slash commands: what it answers on its own (map
links, the ids of its buttons), and the shapes of what the site answers.

Everything that needs the site's data goes through the site's internal API
(POST /internal/bot/commands/<name>, see app/discord_commands.py), with the
Discord id of whoever ran the command: the site acts with the rights of the
account linked to it. The bot has no access to the database.
"""

import re
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Optional

# Same as the map's own links (frontend/src/app/utils/maplink.ts)
MAP_PATH = "/actual"
DIMENSIONS = ("overworld", "nether", "end")
COORD_MAX = 30_000_000
NAME_MAX = 60

SITE_DOWN = "❌ Le site ne répond pas pour l'instant : réessayez dans quelques minutes."
SITE_REFUSED = "❌ Le site a refusé la demande."


@dataclass
class Reply:
    """What the bot answers. `public`: seen by the whole channel, else only
    by the person who ran the command."""

    text: str
    public: bool = False
    title: Optional[str] = None
    url: Optional[str] = None
    color: Optional[str] = None  # "#rrggbb"
    thumbnail: Optional[str] = None
    fields: list[tuple[str, str]] = field(default_factory=list)
    # Link buttons under the message: (label, url)
    buttons: list[tuple[str, str]] = field(default_factory=list)

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "Reply":
        return cls(
            text=str(data.get("text") or ""),
            public=bool(data.get("public")),
            title=data.get("title"),
            url=data.get("url"),
            color=data.get("color"),
            thumbnail=data.get("thumbnail"),
            fields=[(str(n), str(v)) for n, v in data.get("fields") or []],
            buttons=[
                (str(label), str(url))
                for label, url in data.get("buttons") or []
                if str(url).startswith(("https://", "http://"))
            ],
        )


@dataclass
class Decision:
    """A join request answered with its buttons."""

    reply: Reply
    # What the message of the request shows once it is settled (its buttons
    # go); None: the request is still pending
    outcome: Optional[str] = None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "Decision":
        return cls(Reply.from_api(data["reply"]), data.get("outcome"))


@dataclass
class OfferDraft:
    """/offre, as typed: sent to the site to check, then to publish."""

    offer_type: str  # "SELL" | "BUY"
    item: str
    quantity: int
    price: float
    currency: str
    for_faction: bool = False
    days: Optional[int] = None


@dataclass
class OfferCheck:
    reply: Reply
    # The site would publish it as it is (else `reply` says why not)
    ok: bool = False

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "OfferCheck":
        return cls(Reply.from_api(data["reply"]), data.get("offer") is not None)


@dataclass
class AcceptOptions:
    """For whom the person may accept an offer."""

    reply: Reply
    for_me: bool = False
    for_faction: bool = False
    remaining: int = 0

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "AcceptOptions":
        return cls(
            Reply.from_api(data["reply"]),
            bool(data.get("for_me")),
            bool(data.get("for_faction")),
            int(data.get("remaining") or 0),
        )


def map_link(
    site_url: str,
    x: int,
    z: int,
    dimension: str = "overworld",
    name: Optional[str] = None,
) -> Reply:
    """A link to a position of the map, for the whole channel."""
    if abs(x) > COORD_MAX or abs(z) > COORD_MAX:
        return Reply("❌ Coordonnées hors du monde.")
    if dimension not in DIMENSIONS:
        return Reply("❌ Dimension inconnue.")
    params: dict[str, str] = {"x": str(x), "z": str(z)}
    if dimension != "overworld":
        params = {"dim": dimension, **params}
    clean = " ".join((name or "").split())[:NAME_MAX].strip()
    if clean:
        params["nom"] = clean
    url = f"{site_url}{MAP_PATH}?{urllib.parse.urlencode(params)}"
    # The link alone: Discord shows the site's preview under it
    return Reply(url, public=True)


# Coordinates in a message: "x: 120 z: -340", "120 64 -340", "120, -340"
_LABELLED = re.compile(
    r"\bx\s*[:=]?\s*(-?\d{1,8})\b.*?\bz\s*[:=]?\s*(-?\d{1,8})\b",
    re.IGNORECASE | re.DOTALL,
)
_NUMBERS = re.compile(
    r"(?<![\w.])(-?\d{1,8})[\s,;/]+(-?\d{1,8})(?:[\s,;/]+(-?\d{1,8}))?(?![\w.])"
)


def coordinates_in(text: str) -> Optional[tuple[int, int, str]]:
    """(x, z, dimension) of the first position written in `text`, if any.
    Three numbers are x y z, two are x z."""
    found = _LABELLED.search(text)
    if found:
        x, z = int(found.group(1)), int(found.group(2))
    else:
        found = _NUMBERS.search(text)
        if not found:
            return None
        if found.group(3) is not None:
            x, z = int(found.group(1)), int(found.group(3))
        else:
            x, z = int(found.group(1)), int(found.group(2))
    lowered = text.lower()
    dimension = (
        "nether"
        if "nether" in lowered
        else "end" if re.search(r"\bend\b", lowered) else "overworld"
    )
    return x, z, dimension


def map_link_in_message(site_url: str, text: str) -> Reply:
    """ "Ouvrir sur la carte" on a message: the position it gives."""
    position = coordinates_in(text or "")
    if position is None:
        return Reply(
            "❌ Aucune coordonnée trouvée dans ce message "
            "(exemples : « 120 64 -340 », « x: 120 z: -340 »)."
        )
    x, z, dimension = position
    return map_link(site_url, x, z, dimension)


def parse_join_button(custom_id: str) -> Optional[tuple[int, bool]]:
    """aide:join:<request id>:accept|refuse"""
    parts = custom_id.split(":")
    if (
        len(parts) != 4
        or parts[:2] != ["aide", "join"]
        or not parts[2].isdigit()
        or parts[3] not in ("accept", "refuse")
    ):
        return None
    return int(parts[2]), parts[3] == "accept"


def parse_offer_button(custom_id: str) -> Optional[int]:
    """aide:offer:<offer id>"""
    parts = custom_id.split(":")
    if len(parts) != 3 or parts[:2] != ["aide", "offer"] or not parts[2].isdigit():
        return None
    return int(parts[2])
