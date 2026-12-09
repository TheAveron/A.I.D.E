"""Link previews (Open Graph tags) of the pages shared on Discord.

The site is a single page app: every page is the same index.html, so a link
pasted on Discord showed the generic title of the site. Players share
positions of the current map there ("/actual?dim=nether&x=120&z=-340"): the
backend writes what the link points to into the <head> of index.html, which
Discord reads (it runs no JavaScript).

Only the map has a preview for now. Everything written comes from the query
string, so it is checked (whole numbers, known dimension) or escaped (the
name, plain text, cut to NAME_MAX characters).
"""

import html
import re
from collections.abc import Mapping

# The map page of the current server
MAP_PAGE = "/actual"

SITE_NAME = "A.I.D.E · Cube Crusader"
MAP_TITLE = "Carte Age of Steam"

# Same values as the dimensions of frontend/src/app/utils/maps.ts
DIMENSION_LABELS = {"overworld": "Overworld", "nether": "Nether", "end": "End"}

# Same limit as the frontend (utils/maplink.ts)
NAME_MAX = 60

# Far beyond the world border (30 million blocks): anything else is not a
# position
_COORD_MAX = 30_000_000
_INTEGER = re.compile(r"^-?\d{1,9}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")

# Crawlers that build link previews: they don't always ask for HTML, but must
# get the page (and its tags) instead of a 404
_PREVIEW_BOTS = (
    "discordbot",
    "twitterbot",
    "facebookexternalhit",
    "slackbot",
    "telegrambot",
    "whatsapp",
)


def has_preview(path: str) -> bool:
    return "/" + path.strip("/") == MAP_PAGE


def is_preview_bot(user_agent: str) -> bool:
    agent = user_agent.lower()
    return any(bot in agent for bot in _PREVIEW_BOTS)


def _coordinate(value: str | None) -> int | None:
    if value is None or not _INTEGER.match(value.strip()):
        return None
    number = int(value.strip())
    return number if abs(number) <= _COORD_MAX else None


def clean_name(value: str | None) -> str:
    """The name given to a position: one line of plain text, NAME_MAX long."""
    if not value:
        return ""
    text = " ".join(_CONTROL.sub(" ", value).split())
    return text[:NAME_MAX].strip()


def map_preview(params: Mapping[str, str]) -> tuple[str, str]:
    """Title and description of a link to the map."""
    x = _coordinate(params.get("x"))
    z = _coordinate(params.get("z"))
    if x is None or z is None:
        return MAP_TITLE, "La carte du serveur Minecraft Cube Crusader."
    dimension = DIMENSION_LABELS.get(
        (params.get("dim") or "overworld").lower(), "Overworld"
    )
    position = f"X {x}, Z {z} ({dimension})"
    name = clean_name(params.get("nom"))
    if name:
        return f"{name} · {MAP_TITLE}", f"Position partagée : {position}"
    return f"Position {position}", f"Position partagée sur la {MAP_TITLE.lower()}."


def preview_tags(path: str, params: Mapping[str, str]) -> str:
    """The <meta> tags of a page, or "" for a page without a preview."""
    if not has_preview(path):
        return ""
    title, description = map_preview(params)
    values = {
        "og:type": "website",
        "og:site_name": SITE_NAME,
        "og:title": title,
        "og:description": description,
    }
    tags = [
        f'<meta property="{key}" content="{html.escape(value, quote=True)}" />'
        for key, value in values.items()
    ]
    # The colour of the embed's side bar on Discord: the green of the site
    tags.append('<meta name="theme-color" content="#5cff80" />')
    return "".join(tags)


def with_tags(page: str, tags: str) -> str:
    """index.html with the tags at the end of its <head>."""
    if not tags:
        return page
    head_end = page.find("</head>")
    if head_end == -1:
        return page
    return page[:head_end] + tags + page[head_end:]
