"""How a queued message looks on Discord: an embed built from its payload
(app/crud/discord.py writes the payloads).

Nothing a player wrote can ping anybody: the client posts with mentions
switched off (client.py), and the text is only ever shown, never run.
"""

import urllib.parse
from datetime import datetime, timezone
from typing import Any, Optional

import discord

FOOTER = "A.I.D.E · Cube Crusader"

# The site's colours (frontend/src/assets/css/themes)
GREEN = 0x3FB950
ORANGE = 0xF0883E
YELLOW = 0xD29922
RED = 0xF85149
BLUE = 0x58A6FF
PURPLE = 0xA371F7
GREY = 0x8B949E

STATUS_COLORS = {
    "NORMAL": GREEN,
    "DISRUPTED": ORANGE,
    "WORKS": YELLOW,
    "CLOSED": RED,
}

# Discord's limits on an embed
TITLE_MAX = 256
TEXT_MAX = 4096
FIELD_VALUE_MAX = 1024


def _cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _plain(text: str) -> str:
    """Text shown as it is inside a Markdown link: no formatting, no link of
    its own (a faction named "[x](https://...)")."""
    text = discord.utils.escape_markdown(text)
    # escape_markdown leaves "]", "(" and ")" (and "[" only sometimes)
    for char in "[]()":
        text = text.replace("\\" + char, char).replace(char, "\\" + char)
    return text


def _hex_color(value: Optional[str]) -> Optional[int]:
    if not value or len(value) != 7 or not value.startswith("#"):
        return None
    try:
        return int(value[1:], 16)
    except ValueError:
        return None


def _timestamp(value: Optional[str]) -> Optional[str]:
    """An ISO date of the site (UTC) as a Discord date, shown in the reader's
    own time zone."""
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return f"<t:{int(moment.timestamp())}:f>"


def _color(payload: dict[str, Any]) -> int:
    kind = payload.get("type")
    faction = payload.get("faction") or {}
    if kind in ("line_notice", "line_notice_closed"):
        return STATUS_COLORS.get(payload.get("status", ""), GREY)
    if kind == "offer":
        return BLUE if payload.get("offer_type") == "SELL" else PURPLE
    if kind in ("test", "event_cancelled"):
        return GREY
    if kind == "event_reminder":
        return ORANGE
    if kind == "staff_alert":
        return RED
    return _hex_color(faction.get("color")) or GREEN


def build_embed(
    payload: dict[str, Any], site_url: str, emblem_token: Optional[str] = None
) -> discord.Embed:
    title = str(payload.get("title") or "A.I.D.E")
    if payload.get("type") == "line_notice_closed":
        title = f"✅ {title} : retour à la normale"
    embed = discord.Embed(
        title=_cut(title, TITLE_MAX),
        description=_cut(str(payload.get("text") or ""), TEXT_MAX) or None,
        url=site_url + str(payload.get("path") or "/"),
        color=_color(payload),
    )

    # Signed: who wrote it on the site
    author = payload.get("author")
    if author and author.get("username"):
        embed.set_author(
            name=str(author["username"]),
            url=f"{site_url}/user/{int(author['user_id'])}",
        )
        if str(author.get("discord_id", "")).isdigit():
            embed.add_field(
                name="Par", value=f"<@{int(author['discord_id'])}>", inline=True
            )

    faction = payload.get("faction")
    if faction and faction.get("name"):
        embed.add_field(
            name="Faction",
            value=f"[{_plain(str(faction['name']))}]"
            f"({site_url}/faction/{int(faction['faction_id'])})",
            inline=True,
        )
        if emblem_token:
            embed.set_thumbnail(
                url=f"{site_url}/factions/emblem/{int(faction['faction_id'])}"
                f"?v={emblem_token}"
            )

    for field in payload.get("fields") or []:
        name, value = str(field.get("name", "")), str(field.get("value", ""))
        if name and value:
            embed.add_field(
                name=_cut(name, TITLE_MAX),
                value=_cut(value, FIELD_VALUE_MAX),
                inline=True,
            )

    for key, label in (
        ("starts_at", "Début"),
        ("ends_at", "Fin"),
        ("expires_at", "Expire"),
    ):
        when = _timestamp(payload.get(key))
        if when:
            embed.add_field(name=label, value=when, inline=True)

    place = payload.get("map")
    if place and all(str(place.get(k, "")).lstrip("-").isdigit() for k in "xz"):
        query = urllib.parse.urlencode(
            {
                "dim": place.get("dim") or "overworld",
                "x": int(place["x"]),
                "z": int(place["z"]),
                "zoom": 4,
                "nom": str(payload.get("title") or "")[:60],
            }
        )
        embed.add_field(
            name="Carte", value=f"[Voir sur la carte]({site_url}/actual?{query})"
        )

    footer = FOOTER
    if payload.get("via") == "discord":
        footer += " · publié depuis Discord"
    if payload.get("type") == "notification":
        footer += " · /notification pour choisir vos MP"
    embed.set_footer(text=footer)
    return embed
